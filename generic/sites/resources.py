"""The resource: everything the framework needs to know about a model.

The counterpart of a ``ModelAdmin``. Most attributes have the admin's
name and meaning, so a developer who knows one knows the other; what
differs is that every screen it produces reads and writes through the
REST API rather than a Django form.
"""

from __future__ import annotations

import dataclasses
import functools
from types import SimpleNamespace
from typing import Any, Callable, Mapping, Sequence

from django.contrib.admin.utils import NestedObjects
from django.contrib.auth import get_permission_codename
from django.core.exceptions import ImproperlyConfigured
from django.db import router, transaction
from django.db.models import QuerySet
from django.urls import NoReverseMatch, reverse
from django.utils.encoding import force_str
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _
from django.utils.translation import ngettext

from generic.api.filters import apply_search, split_search_terms
from generic.conf import generic_settings
from generic.search.ranking import rank
from generic.sites.decorators import action
from generic.sites.deferred import DeferredMessagesMixin
from generic.sites.forwards import Forward
from generic.sites.forwards import form_overrides as forward_overrides
from generic.sites.pages import PagesMixin
from generic.sites.serializers import (
    ROW_KEY,
    build_form_serializer,
    build_table_serializer,
    default_form_fields,
    flatten_fieldsets,
    restricted,
    with_row_key,
    without_fields,
)
from generic.views.datatable import filter_row_option, saved_view_options

#: The bulk actions of a trash's table.
TRASH_ACTIONS = ("restore_from_trash", "delete_selected")

#: *Delete selected*, said of a trash: outside it, then inside it.
TRASH_DELETE = {
    False: (
        _("Move to the trash"),
        _(
            "Move the selected %(verbose_name_plural)s to the trash? They "
            "can be restored from there."
        ),
    ),
    True: (
        _("Delete for good"),
        _(
            "Delete the selected %(verbose_name_plural)s for good? This "
            "cannot be undone."
        ),
    ),
}

#: The list page's query parameter asking for its grid, where it
#: offers an *Edit* button (``list_editable = "toggle"``).
EDIT_PARAM = "edit"

#: Placeholder reversed into URLs, then swapped for a client template
#: token. Must survive the ``<path:pk>`` converter.
PK_PLACEHOLDER = "__pk__"


@dataclasses.dataclass(frozen=True)
class ResourceAction:
    """A bulk action, resolved for one request."""

    name: str
    function: Callable[[Any, QuerySet], Any]
    description: str
    icon: str = ""
    confirm: str = ""
    variant: str = "default"
    #: What it does, in a sentence: the tip of its button.
    help: str = ""
    #: Whether what it wrote may be undone: False for what must not
    #: come back - an anonymization (generic.privacy).
    undo: bool = True

    def as_client(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "label": self.description,
            "icon": self.icon,
            "confirm": self.confirm,
            "variant": self.variant,
            "help": self.help,
        }


class ModelResource(PagesMixin, DeferredMessagesMixin):
    """How one model appears in the application.

    ::

        @register(Ticket)
        class TicketResource(ModelResource):
            icon = "confirmation_number"
            list_display = ("reference", "title", "team", "status")
            search_fields = ("reference", "title")
            fieldsets = (
                (None, {"fields": ("reference", ("title", "team"))}),
                ("Planning", {"fields": ("due_on",),
                              "classes": ("collapse",)}),
            )
            inlines = (CommentInline,)
    """

    # -- identity and navigation ----------------------------------------

    #: Material Symbols name, shown in the sidebar and the palette.
    icon: str = "table_rows"
    label: Any = None
    label_plural: Any = None
    #: Sidebar group. Defaults to the app's verbose name.
    group: Any = None
    #: Position inside the group.
    order: int = 0
    show_in_navigation: bool = True
    description: Any = ""

    # -- listing --------------------------------------------------------

    #: Columns: field names, ``related__paths``, resource methods,
    #: model attributes, or ``"__str__"``.
    list_display: Sequence[Any] = ("__str__",)
    #: Columns linking to the change page. Defaults to the first.
    list_display_links: Sequence[Any] | None = None
    #: Columns of ``list_display`` the table starts without: the column
    #: selector still offers them, and a saved view may show them.
    list_display_hidden: Sequence[Any] = ()
    #: Where columns of ``list_display`` place their content, header
    #: included: ``{"logo": "center", "price": "right"}``. ``left``,
    #: ``center`` or ``right``; the others keep the table's own.
    list_display_align: Mapping[Any, str] = {}
    list_select_related: Sequence[str] = ()
    list_prefetch_related: Sequence[str] = ()
    list_per_page: int | None = None
    #: What the global search box, the autocomplete and the command
    #: palette match against.
    search_fields: Sequence[str] = ()
    #: Order the command palette's and the autocompletes' results by
    #: how closely they match, best first (PostgreSQL with
    #: ``generic.search``; elsewhere the usual order). Tables keep the
    #: order their reader chose.
    search_rank: bool = False
    ordering: Sequence[str] | None = None
    #: A hand-written table serializer, replacing the generated one.
    table_serializer: Any = None
    #: Client options merged over the defaults.
    table_options: dict[str, Any] = {}
    #: Fields drawn as coloured tags, in the table and on the summary
    #: page: ``{"tags": TagStyle(background="background")}``.
    tag_fields: dict[str, Any] = {}
    #: Named table layouts offered to every user:
    #: ``{"Planning": {"columns": [...], "order": [["due_on", "asc"]],
    #: "filters": {...}}}``.
    presets: dict[str, dict[str, Any]] = {}
    #: Columns that *may* be edited in a table, by name. Each must be
    #: in ``list_display``. A name may walk single-valued relations -
    #: ``"customer__name"`` - and then it is the related model's change
    #: permission that decides. What finally happens is
    #: ``save_editable``.
    #:
    #: This is the capability, not the decision: no table offers it
    #: until one asks. A related table asks with
    #: ``RelatedTable(editable=True)``, a page of its own by calling
    #: ``get_table_config(request, editable=True)``, and this
    #: resource's own list page with ``list_editable`` below.
    editable_fields: Sequence[str] = ()
    #: Whether this resource's **list page** offers that editing.
    #: False, because a list is usually read on the way to somewhere
    #: else, and a page built for correcting rows is a different page.
    #: True makes the list a grid for good; ``"toggle"`` keeps it a
    #: list and puts an *Edit* button in its toolbar, turning it into
    #: the grid and back (``?edit=1``) - what ``AutoResource`` does
    #: once it has worked out ``editable_fields``.
    list_editable: bool | str = False
    #: An edit icon on every row of the list, before its menu, leading
    #: straight to the record's change form - one click where the row
    #: menu takes two, and where a double-click opens the summary
    #: page. Shown only to readers who may change the records. False -
    #: the default - leaves *Edit* in the row menu alone.
    list_edit_link: bool = False
    #: Grids over sets of this resource's rows chosen by the project:
    #: ``Grid("triage", scope=..., columns=..., editable=...)``, each
    #: shown by a ``GridView``. See ``generic.sites.grids``.
    grids: Sequence[Any] = ()
    #: Bulk actions: method names, or functions taking
    #: ``(resource, request, queryset)``.
    actions: Sequence[Any] = ("delete_selected",)
    #: Fields a selection of rows may be given one value of at once:
    #: the selection bar's *Edit the selected ...* opens a dialog asking
    #: which of them to change and to what, reviews the change, then
    #: writes each record through its form serializer and
    #: ``save_bulk_edit``. A many-to-many field may also be added to or
    #: removed from. Empty - the default - offers nothing. See
    #: ``generic.sites.bulk_edit``.
    bulk_edit_fields: Sequence[str] = ()
    #: Fields the selection bar's *Compare the selected ...* sets side
    #: by side, two to six records at once, the values that differ
    #: marked. ``True``: the summary page's sections and fields. Empty -
    #: the default - offers nothing. See ``generic.sites.compare``.
    compare_fields: Sequence[str] | bool = ()
    #: A record copied into a new one: ``True`` or ``Duplicate(exclude=,
    #: related=, values=, permission=)``. A record's page and its row
    #: menu offer *Duplicate*, the add form opened with its values and
    #: a box per many-to-many field, inline and declared relation to
    #: copy with it. False - the default - offers nothing. See
    #: ``generic.sites.duplicates``.
    duplicate: Any = False
    #: A record that locks: ``Lock("is_locked")`` or ``Lock("status",
    #: values=, fields=, exclude=, related=, delete=, permission=,
    #: message=)``. While its field says so, the fields it freezes - and
    #: the records of its ``related`` relations - are refused by every
    #: write, and it is not deleted. None - the default - never locks.
    #: See ``generic.sites.locks``.
    lock: Any = None
    #: Labels to print, each with a QR code leading to its record:
    #: ``True`` (the list's first columns) or ``Labels(fields=...,
    #: size=...)``. The selection bar gains *Print labels*, a record's
    #: page a *Label* button. See ``generic.sites.labels``.
    labels: Any = None
    #: State fields (django-fsm-2 ``FSMField``) whose ``@transition``
    #: methods become buttons on a record's page. The fields become read
    #: only in forms and grids. See ``generic.sites.transitions``.
    transitions: Sequence[str] = ()
    #: Whether each transition is also a bulk action of the list.
    transition_actions: bool = True
    show_export: bool = True
    #: Records loaded from a spreadsheet: ``Import(fields=..., key=...)``
    #: gives the list page an *Import* button and its page. None - the
    #: default - offers nothing and refuses the endpoint. See
    #: ``generic.sites.imports``.
    imports: Any = None
    #: The row of search fields under the column headers: ``"open"``
    #: from the start, ``"toggle"`` behind a toolbar button, ``False``
    #: not offered. Each user's own choice is remembered with the table.
    filter_row: str | bool = "open"
    #: Count the unfiltered rows on every draw. Switch off on very large
    #: tables.
    show_full_result_count: bool = True

    # -- forms ------------------------------------------------------------

    fields: Sequence[Any] | None = None
    exclude: Sequence[str] = ()
    fieldsets: Any = None
    readonly_fields: Sequence[str] = ()
    #: Fields only some readers see or change, by permission:
    #: ``{"cost": "example.view_ticket_cost"}`` shows ``cost`` only to
    #: whoever holds that permission - everywhere: the list, its
    #: filters, search and exports, the form, the summary page, the
    #: history - and ``{"cost": ("example.view_ticket_cost",
    #: "example.change_ticket_cost")}`` also lets only the second's
    #: holders change it; ``(None, "...")`` shows it to all. The
    #: permissions are the model's own (``Meta.permissions``).
    field_permissions: dict[str, Any] = {}
    #: Presentation per field: width, placeholder, label...
    form_overrides: dict[str, dict[str, Any]] = {}
    #: Relations whose options follow another field of the form:
    #: ``Forward("contact", on="customer", lookup="customer")``
    #: (generic.sites.forwards, docs/forms.md).
    forwards: tuple[Forward, ...] = ()
    #: Serializer options per field, as DRF's ``extra_kwargs``:
    #: ``{"password": {"write_only": True, "required": False}}``. This
    #: is the behaviour of the field - what may be written, what is
    #: sent back - where ``form_overrides`` is only how it is drawn.
    #: A field that must never be read back belongs here, because the
    #: record's own endpoint returns everything else.
    form_field_kwargs: dict[str, dict[str, Any]] = {}
    #: Questions the form asks that are not fields of the model - a
    #: change note, a confirmation - as DRF fields:
    #: ``{"note": serializers.CharField(required=False)}``. Each is
    #: write only, placed by ``fieldsets`` like any field, never saved
    #: on the record, and handed to ``save_model`` as
    #: ``serializer.extra_values``.
    form_extra_fields: dict[str, Any] = {}
    #: A hand-written form serializer, replacing the generated one.
    form_serializer: Any = None
    inlines: Sequence[type] = ()
    view_on_site: bool = True
    #: Its *Add* buttons - the list's, a related table's or an outline
    #: level's adding one of these - open the form in a dialog over the
    #: page, which is read again once it is saved, rather than going to
    #: it. None follows ``GENERIC["ADD_IN_DIALOG"]`` (off).
    add_in_dialog: bool | None = None

    # -- the summary page ---------------------------------------------------

    #: Where a record opens from the table, the palette and a watch:
    #: its summary page ("detail") or its form ("change").
    object_page: str = "detail"
    #: Sections of the summary page, fieldsets style. Defaults to the
    #: form's fieldsets, read-only values included.
    detail_fieldsets: Any = None
    #: Figures shown as tiles above the sections: fields, resource
    #: methods or model attributes, labelled with @display.
    detail_stats: Sequence[str] = ()
    #: Tables of related records below the sections: RelatedTable(...).
    related_tables: Sequence[Any] = ()
    #: Records holding records of this model, unfolded as a tree: a tab
    #: on the summary page and a page of the whole tree. ``Tree(...)``,
    #: see ``generic.sites.trees``.
    trees: Sequence[Any] = ()
    #: The list unfolding into related records, edited where they
    #: stand: an *Outline* button in the list's toolbar. Relation names
    #: walked down from this model - ``("equipment", "maintenances")``
    #: - or ``Outline(...)``; see ``generic.sites.outlines``.
    outline: Any = None
    #: The summary page's tabs to put first, in this order, by name: a
    #: related table's name, ``tree-<name>`` and ``tree-<name>-up``.
    #: The others follow as declared, related tables before trees.
    tab_order: Sequence[str] = ()

    # -- charts ------------------------------------------------------------

    #: Charts of this resource's records: Chart(...). Each is served at
    #: api/<app>/<model>/charts/<name>/ with the table's filters.
    charts: Sequence[Any] = ()
    #: Charts drawn above the list, following its filters, by name.
    list_charts: Sequence[str] = ()
    #: The list's charts start folded to their titles, so that the table
    #: is what the page opens on; a reader who unfolds one keeps it open
    #: in their browser. False draws them open.
    list_charts_folded: bool = True
    #: Charts on the summary page: "<related table>.<chart of its
    #: resource>", narrowed to the record.
    detail_charts: Sequence[str] = ()
    #: A chart above the list that its reader draws - the form, the
    #: field it groups by, what it measures - behind a *Chart* button,
    #: closed until opened: True (the fields worked out from the
    #: model), the field paths it may group by, or ChartBuilder(...).
    #: ``AutoResource`` has it on (generic.sites.chart_builder).
    chart_builder: Any = False

    # -- the dashboard and the calendar ------------------------------------

    #: Key figures on the dashboard: Kpi(...), a number over the rows the
    #: list shows under a filter, opening that list (generic.sites.
    #: dashboard).
    kpis: Sequence[Any] = ()
    #: Records drawn as cards on the dashboard: Cards(...), a few rows
    #: under a filter and an order.
    cards: Sequence[Any] = ()
    #: Records on a calendar, by a date field: Calendar(...), a page each
    #: (generic.sites.calendars).
    calendars: Sequence[Any] = ()
    #: Records on a board, a column per value of a field: Board(...), a
    #: page each (generic.sites.boards).
    boards: Sequence[Any] = ()

    # -- live updates ------------------------------------------------------

    #: Publish every change so open tables refresh themselves.
    realtime: bool = True

    #: Whether this list may be sent by e-mail on a schedule - offered
    #: to holders of ``generic.add_scheduledmailing`` (generic.mailings).
    mailing: bool = True

    #: Offer users the choice of being told when a record changes, or
    #: when any record of this model does. False for models whose
    #: changes are nobody's news - a log, a run, a schedule's counter.
    watchable: bool = True

    # -- history -----------------------------------------------------------

    #: Keep a version of every record on every change, read back by the
    #: History tab of its page. False for models written constantly by
    #: the application itself, whose history is noise.
    history: bool = True
    #: Fields left out of the recorded version, by name. A field nobody
    #: should read twice - a token, a secret - belongs here: the tab
    #: shows what was recorded, whatever the form shows.
    history_exclude: Sequence[str] = ()
    #: A delete, a bulk action or a bulk edit answers with an *Undo*
    #: button, for ``GENERIC["UNDO_SECONDS"]``: every record it touched
    #: put back as its history had it (generic.history.undo). Needs the
    #: history; False offers none.
    undo: bool = True

    # -- custom fields ---------------------------------------------------

    #: Fields people add to the model while the application runs
    #: (generic.customfields): ``True`` or ``CustomFields(section=,
    #: types=, max_fields=, permission=)``. Whoever holds
    #: ``<app>.customize_<model>`` adds them from the list's *Customize
    #: fields*; each is a form control, a summary line, a table column,
    #: an API key and a part of the record's history.
    custom_fields: Any = False

    # -- trash and access log --------------------------------------------

    #: Delete moves a record to the resource's trash - its *Trash* page,
    #: where it is restored or deleted for good - instead of deleting
    #: it (generic.trash). Needs a ``deleted_at`` field on the model:
    #: ``generic.trash.Trashable`` holds it, with ``deleted_by``.
    trash: bool = False
    #: Record who opens a record's page and who downloads its files
    #: (generic.access): the *Access log* screen, and a button on the
    #: record's page for whoever may read it.
    access_log: bool = False

    # -- personal data (generic.privacy) -----------------------------------

    #: What the model holds about people (GDPR): a
    #: ``generic.privacy.PersonalData`` naming the personal fields and
    #: what each becomes when anonymized, how to find a person's rows
    #: and how long they are kept. ``manage.py personal_data`` exports,
    #: anonymizes and applies the retention; the list offers the bulk
    #: action *Anonymize* to whoever may delete. None: nothing declared.
    personal_data: Any = None

    # -- teams (generic.teams) ---------------------------------------------

    #: The path from this model to the team a record belongs to -
    #: ``"team"``, ``"folder__team"``, ``"teams"`` - or None. Set, every
    #: screen and endpoint shows a reader only their teams' records
    #: (``get_queryset``), watches tell only them, and forms of other
    #: models offer and accept only those (``scope_relations``). Needs
    #: ``generic.teams`` installed.
    team_field: str | None = None
    #: Whether forms of other models pointing at this one offer and
    #: accept only the records ``get_queryset(request)`` gives their
    #: reader. None: when ``team_field`` is set. True for a resource
    #: restricting its rows another way.
    scope_relations: bool | None = None

    #: The DRF viewset class the endpoint is built from.
    viewset_class: Any = None

    def __init__(self, model: Any, site: Any) -> None:
        self.model = model
        self.site = site
        self.opts = model._meta
        self._table_serializer_class: Any = None
        self._form_serializer_class: Any = None
        self._inline_instances: list[Any] | None = None
        self._editable_columns: dict[str, Any] | None = None
        self._transitions: dict[str, Any] | None = None
        self._bulk_edit_fields: dict[str, Any] | None = None

        if self.trash:
            from generic.trash import DELETED_AT, has_field

            if not has_field(model, DELETED_AT):
                raise ImproperlyConfigured(
                    f"{type(self).__name__}.trash needs a '{DELETED_AT}' "
                    f"field on {model._meta.label}: inherit "
                    f"generic.trash.Trashable."
                )

        if self.personal_data is not None:
            from generic.privacy import PersonalData

            owner = f"{type(self).__name__}.personal_data"

            if not isinstance(self.personal_data, PersonalData):
                raise ImproperlyConfigured(
                    f"{owner} must be a generic.privacy.PersonalData."
                )

            self.personal_data.check(model, owner)

    def __repr__(self) -> str:
        return f"<{type(self).__name__} for {self.opts.label}>"

    # -- identity -----------------------------------------------------------

    @property
    def app_label(self) -> str:
        return self.opts.app_label

    @property
    def model_name(self) -> str:
        return self.opts.model_name

    @property
    def label_lower(self) -> str:
        return self.opts.label_lower

    @property
    def url_prefix(self) -> str:
        return f"{self.app_label}_{self.model_name}"

    @property
    def topic_name(self) -> str:
        """Event topic announcing changes to this model's rows."""
        return f"resource.{self.label_lower}"

    @property
    def state_key(self) -> str:
        """Identifies this table's saved layouts and state."""
        return f"{self.site.name}.{self.label_lower}"

    def get_label(self) -> str:
        return force_str(self.label or self.opts.verbose_name).capitalize()

    def get_label_plural(self) -> str:
        return force_str(
            self.label_plural or self.opts.verbose_name_plural
        ).capitalize()

    def get_group(self) -> str:
        if self.group is not None:
            return force_str(self.group)

        return force_str(self.opts.app_config.verbose_name)

    def get_icon(self) -> str:
        return self.icon

    # -- URLs -------------------------------------------------------------

    def url_name(self, page: str) -> str:
        return f"{self.site.name}:{self.url_prefix}_{page}"

    def api_url_name(self, action: str = "list") -> str:
        return f"{self.site.name}:api_{self.url_prefix}-{action}"

    @staticmethod
    def _reverse(name: str, **kwargs: Any) -> str:
        try:
            return reverse(name, kwargs=kwargs or None)
        except NoReverseMatch:
            return ""

    def _template(self, name: str, token: str) -> str:
        url = self._reverse(name, pk=PK_PLACEHOLDER)

        return url.replace(PK_PLACEHOLDER, token) if url else ""

    def get_list_url(self) -> str:
        return self._reverse(self.url_name("list"))

    def get_add_url(self) -> str:
        return self._reverse(self.url_name("add"))

    def adds_in_dialog(self) -> bool:
        """Whether its *Add* buttons open the form in a dialog."""
        if self.add_in_dialog is None:
            return bool(generic_settings.ADD_IN_DIALOG)

        return bool(self.add_in_dialog)

    def get_change_url(self, pk: Any) -> str:
        return self._reverse(self.url_name("change"), pk=pk)

    def get_delete_url(self, pk: Any) -> str:
        return self._reverse(self.url_name("delete"), pk=pk)

    def get_change_url_template(self, token: str = "{id}") -> str:
        return self._template(self.url_name("change"), token)

    def get_delete_url_template(self, token: str = "{id}") -> str:
        return self._template(self.url_name("delete"), token)

    def get_detail_url(self, pk: Any) -> str:
        return self._reverse(self.url_name("detail"), pk=pk)

    def get_detail_url_template(self, token: str = "{id}") -> str:
        return self._template(self.url_name("detail"), token)

    def get_object_url(self, pk: Any) -> str:
        """The page a record opens on: its summary, or its form."""
        if self.object_page == "detail":
            return self.get_detail_url(pk) or self.get_change_url(pk)

        return self.get_change_url(pk)

    def get_object_url_template(self, token: str = "{id}") -> str:
        if self.object_page == "detail":
            return self.get_detail_url_template(token) or (
                self.get_change_url_template(token)
            )

        return self.get_change_url_template(token)

    def get_row_url_template(self) -> str:
        """The row's own page, with its key left for the client to fill."""
        return self.get_object_url_template("{" + ROW_KEY + "}")

    def get_summary_api_url(self, pk: Any) -> str:
        return self._reverse(self.api_url_name("summary"), pk=pk)

    def get_history_api_url(self, pk: Any) -> str:
        return self._reverse(self.api_url_name("history"), pk=pk)

    def get_file_url(self, pk: Any, field_name: str) -> str:
        """Where one of a record's files is downloaded, permission-checked
        (``<pk>/files/<field>/``); never the storage's own URL."""
        return self._reverse(
            self.api_url_name("file"), pk=pk, field=field_name
        )

    def get_cells_url_template(self) -> str:
        """Where a row's edited cells are written.

        Tokenised on the row's own key, like the row actions, so the
        browser fills it from the row it is editing.
        """
        return self._template(
            self.api_url_name("cells"),
            "{" + ROW_KEY + "}",
        )

    def get_rows_url(self) -> str:
        """Where a row added in a grid is sent."""
        return self._reverse(self.api_url_name("rows"))

    def get_chart_url(self, name: str) -> str:
        try:
            return reverse(self.api_url_name("chart"), kwargs={"chart": name})
        except NoReverseMatch:
            return ""

    def get_api_url(self) -> str:
        return self._reverse(self.api_url_name("list"))

    def get_undo_api_url(self) -> str:
        """Where an *Undo* is sent (``POST undo/``, the offer's token)."""
        return self._reverse(self.api_url_name("undo"))

    def get_object_api_url(self, pk: Any) -> str:
        return self._reverse(self.api_url_name("detail"), pk=pk)

    def get_object_api_url_template(self, token: str = "{id}") -> str:
        return self._template(self.api_url_name("detail"), token)

    def get_deletion_preview_url_template(self, token: str = "{id}") -> str:
        return self._template(self.api_url_name("deletion-preview"), token)

    def get_autocomplete_url(self) -> str:
        return self._reverse(self.api_url_name("autocomplete"))

    def get_form_schema_url(self) -> str:
        return self._reverse(self.api_url_name("form-schema"))

    def get_actions_url(self) -> str:
        return self._reverse(self.api_url_name("actions"))

    def get_chart_builder_url(self) -> str:
        return self._reverse(self.api_url_name("chart-builder"))

    def get_bulk_edit_url(self) -> str:
        return self._reverse(self.api_url_name("bulk-edit"))

    def get_duplicate_url(self, pk: Any) -> str:
        return self._reverse(self.url_name("duplicate"), pk=pk)

    def get_duplicate_url_template(self, token: str = "{id}") -> str:
        return self._template(self.url_name("duplicate"), token)

    def get_compare_url(self) -> str:
        return self._reverse(self.api_url_name("compare"))

    def get_mailing_url(self, request: Any) -> str:
        """The add form of a mailing of this list, or ``""``."""
        from generic.mailings.models import ScheduledMailing

        if not self.mailing or not generic_settings.SHOW_MAILINGS:
            return ""

        user = getattr(request, "user", None)

        if user is None or not user.has_perm("generic.add_scheduledmailing"):
            return ""

        resource = self.site.get_resource(ScheduledMailing)

        return resource.get_add_url() if resource is not None else ""

    def get_transitions_url(self, pk: Any) -> str:
        """Where a record's transitions are listed; ``<name>/`` runs one."""
        if not self.get_transitions():
            return ""

        return self._reverse(self.api_url_name("transitions"), pk=pk)

    def get_import_url(self) -> str:
        return self._reverse(self.url_name("import"))

    def get_import_api_urls(self) -> dict[str, str]:
        return {
            "run": self._reverse(self.api_url_name("import-rows")),
            "schema": self._reverse(self.api_url_name("import-schema")),
            "template": self._reverse(self.api_url_name("import-template")),
        }

    def get_view_on_site_url(self, obj: Any) -> str:
        if not self.view_on_site or not hasattr(obj, "get_absolute_url"):
            return ""

        try:
            return obj.get_absolute_url()
        except NoReverseMatch:
            return ""

    # -- permissions --------------------------------------------------------
    #
    # The model permissions, exactly as the admin checks them. Override
    # any of these for object-level rules.

    def get_permission_codename(self, action: str) -> str:
        codename = get_permission_codename(action, self.opts)

        return f"{self.app_label}.{codename}"

    def _has(self, request: Any, action: str) -> bool:
        user = getattr(request, "user", None)

        if user is None or not user.is_active:
            return False

        return bool(user.has_perm(self.get_permission_codename(action)))

    def has_view_permission(self, request: Any, obj: Any = None) -> bool:
        # Being allowed to change implies being allowed to look.
        return self._has(request, "view") or self._has(request, "change")

    def has_add_permission(self, request: Any) -> bool:
        return self._has(request, "add")

    def has_change_permission(self, request: Any, obj: Any = None) -> bool:
        return self._has(request, "change")

    def has_delete_permission(self, request: Any, obj: Any = None) -> bool:
        return self._has(request, "delete")

    def has_module_permission(self, request: Any) -> bool:
        """Whether the resource appears in the navigation at all."""
        return self.has_view_permission(request) or (
            self.has_add_permission(request)
        )

    def has_action_permission(self, request: Any, permission: str) -> bool:
        checks = {
            "view": self.has_view_permission,
            "add": self.has_add_permission,
            "change": self.has_change_permission,
            "delete": self.has_delete_permission,
        }

        if permission in checks:
            return bool(checks[permission](request))

        user = getattr(request, "user", None)

        return bool(user and user.has_perm(permission))

    def get_permissions(self, request: Any, obj: Any = None) -> dict:
        return {
            "view": self.has_view_permission(request, obj),
            "add": self.has_add_permission(request),
            "change": self.has_change_permission(request, obj),
            "delete": self.may_delete(request, obj),
        }

    # -- locks --------------------------------------------------------------

    def get_lock(self) -> Any:
        """``lock`` resolved and checked once per process
        (``generic.sites.locks.BoundLock``), or None."""
        if "_lock" not in self.__dict__:
            from generic.sites.locks import resolve

            self.__dict__["_lock"] = resolve(self)

        return self.__dict__["_lock"]

    def get_record_lock(self, request: Any, obj: Any) -> Any:
        """The locks holding ``obj`` for this reader, now
        (``generic.sites.locks.LockState``, false when none): its own
        ``lock``, and a parent's whose ``related`` names its relation."""
        from generic.sites.locks import state

        return state(self, request, obj)

    def is_locked(self, request: Any, obj: Any) -> bool:
        """Whether a lock holds ``obj`` back from this reader."""
        return bool(self.get_record_lock(request, obj))

    def may_delete(self, request: Any, obj: Any = None) -> bool:
        """``has_delete_permission``, and not a record its lock keeps.
        What every delete asks."""
        if not self.has_delete_permission(request, obj):
            return False

        if obj is None:
            return True

        from generic.sites.locks import refused_delete

        return not refused_delete(self, request, obj)

    def refused_deletions(self, request: Any, queryset: QuerySet) -> int:
        """How many records of ``queryset`` ``has_delete_permission(
        request, obj)`` refuses: what a bulk delete or restore checks
        record by record, as the record's own Delete does."""
        return sum(
            1
            for instance in queryset
            if not self.has_delete_permission(request, instance)
        )

    def unlocked(
        self, request: Any, queryset: QuerySet, delete: bool = False
    ) -> QuerySet:
        """``queryset`` without the records a lock holds for this reader
        (with ``delete``: the ones it keeps from being deleted). For a
        bulk action of the project's own writing with ``update()``."""
        from generic.sites.locks import unlocked

        return unlocked(self, request, queryset, delete=delete)

    def topic_permission(
        self,
        user: Any,
        topic: str,
        parameters: dict[str, str],
    ) -> bool:
        """Who may follow this model's change stream."""
        if not (user and getattr(user, "is_authenticated", False)):
            return False

        return self.has_view_permission(SimpleNamespace(user=user))

    # -- querysets ----------------------------------------------------------

    def get_ordering(self, request: Any) -> Sequence[str]:
        return tuple(self.ordering or ())

    def get_queryset(self, request: Any) -> QuerySet:
        queryset = self.model._default_manager.get_queryset()
        ordering = self.get_ordering(request)

        if ordering:
            queryset = queryset.order_by(*ordering)

        if self.team_field:
            queryset = self.scope_to_teams(request, queryset)

        if self.trash:
            queryset = self.filter_trash(request, queryset)

        return queryset

    def filter_trash(self, request: Any, queryset: QuerySet) -> QuerySet:
        """The live rows - or, for the trash's table and actions, the
        rows in the trash, to whoever may delete (``trash``)."""
        from generic.trash import DELETED_AT, in_trash

        if not in_trash(request):
            return queryset.filter(**{f"{DELETED_AT}__isnull": True})

        if not self.has_delete_permission(request):
            return queryset.none()

        return queryset.filter(**{f"{DELETED_AT}__isnull": False})

    def scope_to_teams(self, request: Any, queryset: QuerySet) -> QuerySet:
        """``queryset`` narrowed to the reader's teams (``team_field``)."""
        from generic.teams.scoping import scope_to_teams

        return scope_to_teams(
            queryset,
            getattr(request, "user", None),
            self.team_field or "",
        )

    def get_relation_queryset(self, request: Any) -> QuerySet | None:
        """What a form of another model may point at, or None for all.

        Read by every form field relating to this model - the choices
        it offers and the values it accepts - when ``scope_relations``
        says so.
        """
        scoped = self.scope_relations

        if scoped is None:
            scoped = bool(self.team_field)

        if not scoped or request is None:
            return None

        return self.get_queryset(request)

    def get_initial(self, request: Any) -> dict[str, Any]:
        """Values an add form opens with, before the query string's.

        By default, the reader's team when the record's team is a field
        of its own and the reader works in exactly one.
        """
        field = self.team_field

        if not field or field == "pk" or "__" in field:
            return {}

        from generic.teams.scoping import teams_of

        teams = list(
            teams_of(getattr(request, "user", None)).values_list(
                "pk", flat=True
            )[:2]
        )

        return {field: str(teams[0])} if len(teams) == 1 else {}

    def get_list_queryset(self, request: Any) -> QuerySet:
        """What the table pages through: related rows loaded up front."""
        queryset = self.get_queryset(request)
        serializer = self.get_rows_serializer_class(request)

        select = {
            *getattr(serializer, "generic_select_related", ()),
            *self.list_select_related,
        }
        prefetch = {
            *getattr(serializer, "generic_prefetch_related", ()),
            *self.list_prefetch_related,
        }

        if select:
            queryset = queryset.select_related(*sorted(select))

        if prefetch:
            queryset = queryset.prefetch_related(*sorted(prefetch))

        # Each custom field is a column of the row: the cell, its filter
        # and its order read the same annotation.
        custom = getattr(serializer, "generic_custom_fields", ())

        if custom:
            from generic.customfields.values import annotate

            queryset = annotate(queryset, custom)

        # Paging an unordered queryset can show a row twice and another
        # never.
        if not queryset.ordered:
            queryset = queryset.order_by("-pk")

        return queryset

    def get_autocomplete_queryset(self, request: Any) -> QuerySet:
        queryset = self.get_queryset(request)

        if not queryset.ordered:
            queryset = queryset.order_by("pk")

        return queryset

    def get_search_fields(self, request: Any = None) -> tuple[str, ...]:
        return tuple(self.search_fields)

    def get_search_results(
        self,
        request: Any,
        term: str,
        limit: int,
    ) -> list[Any]:
        queryset = apply_search(
            self.get_autocomplete_queryset(request),
            self.visible_paths(request, self.get_search_fields(request)),
            term,
        )

        return list(self.rank_search_results(request, queryset, term)[:limit])

    def rank_search_results(
        self,
        request: Any,
        queryset: QuerySet,
        term: str,
    ) -> QuerySet:
        """Best match first, when ``search_rank`` asks for it."""
        if not self.search_rank:
            return queryset

        words = " ".join(
            text for text, negated in split_search_terms(term) if not negated
        )

        return rank(queryset, self.get_search_fields(request), words)

    def get_object_label(self, obj: Any) -> str:
        return force_str(obj)

    # -- pages of its own (generic.sites.pages) ------------------------

    def get_page_object(self, request: Any, value: Any) -> Any:
        """The record a page's address names, through ``get_queryset``:
        a reader never reaches a record the resource would not list."""
        from django.core.exceptions import ValidationError
        from django.http import Http404

        try:
            return self.get_queryset(request).get(pk=value)
        except (self.model.DoesNotExist, ValueError, ValidationError):
            raise Http404 from None

    def get_page_object_key(self, obj: Any) -> Any:
        return getattr(obj, "pk", obj)

    def get_page_declarations(self) -> list[Any]:
        """The pages declared, the page of each tree, calendar and board, and
        the *Trash* when ``trash`` keeps one - each unless a page
        declared takes its name."""
        declared = list(super().get_page_declarations())
        names = {getattr(page, "name", None) for page in declared}

        if self.trees:
            from generic.sites.trees import tree_page

            for bound in self.get_trees():
                if bound.definition.page and bound.name not in names:
                    declared.append(tree_page(bound))

                flat = bound.get_flat()

                if flat is not None and flat.page_name not in names:
                    from generic.sites.tree_rows import flat_page

                    declared.append(flat_page(bound))

        if self.calendars:
            from generic.sites.calendars import calendar_page

            for bound in self.get_calendars():
                if bound.name not in names:
                    declared.append(calendar_page(bound))

        if self.boards:
            from generic.sites.boards import board_page

            for bound in self.get_boards():
                if bound.name not in names:
                    declared.append(board_page(bound))

        if self.compare_fields:
            from generic.sites.compare import PAGE_NAME, compare_page

            if PAGE_NAME not in names:
                declared.append(compare_page())

        if self.labels:
            from generic.sites import labels

            definition = self.get_labels()

            if labels.SHEET_PAGE not in names:
                declared.append(labels.sheet_page(definition))

            if labels.RECORD_PAGE not in names:
                declared.append(labels.record_page(definition))

        if self.trash and "trash" not in names:
            from generic.sites.pages import trash_page

            declared.append(trash_page())

        return declared

    def get_record_links(self, request: Any, obj: Any) -> list[Any]:
        """Pages built around one record, offered on its summary.

        A project that makes a page of its own for a record - a page
        for correcting its rows, a report of it - returns a
        ``ToolbarItem`` for each, and they appear first in the record's
        toolbar::

            def get_record_links(self, request, obj):
                return [ToolbarItem(
                    url=reverse("app:ticket-work", args=[obj.pk]),
                    label=gettext("Work on the hours"),
                    icon="edit_note",
                )]

        Return nothing for a reader who could not open the page: a
        button that leads to a refusal is worse than no button.
        """
        return []

    def may_watch(self, user: Any, obj: Any = None) -> bool:
        """Whether this user may be told about ``obj``.

        Asked for every message a watch would send, after the model's
        view permission has already passed. Override it where rows are
        restricted per user: a signal has no request, so
        ``get_queryset`` cannot be replayed here, and a watch must
        never become a way to learn that a record exists.

        A resource with a ``team_field`` tells only the record's teams.
        """
        if self.team_field and obj is not None:
            from generic.teams.scoping import in_teams_of

            return in_teams_of(user, obj, self.team_field)

        return True

    def get_object_description(self, obj: Any) -> str:
        return ""

    # -- table ----------------------------------------------------------------

    def get_list_display(self) -> tuple[Any, ...]:
        return tuple(self.list_display) or ("__str__",)

    def get_tag_style(self, name: str) -> Any:
        """How the field ``name`` is drawn as tags, or ``None``."""
        return self.tag_fields.get(name)

    def get_trash_columns(self) -> tuple[Any, ...]:
        """The trash's table: the list's columns, then when each record
        was deleted and by whom."""
        from generic.trash import DELETED_AT, DELETED_BY, has_field

        extra = [
            name
            for name in (DELETED_AT, DELETED_BY)
            if has_field(self.model, name)
        ]

        return (
            *(
                entry
                for entry in self.get_list_display()
                if entry not in extra
            ),
            *extra,
        )

    def get_trash_serializer_class(self) -> Any:
        cached = self.__dict__.get("_trash_serializer_class")

        if cached is None:
            cached = build_table_serializer(
                self, self.get_trash_columns(), links=False
            )
            self.__dict__["_trash_serializer_class"] = cached

        return cached

    def get_rows_serializer_class(self, request: Any) -> Any:
        """The table's serializer for ``request``: the list's, or the
        trash's."""
        from generic.trash import in_trash

        if self.trash and in_trash(request):
            serializer = self.get_trash_serializer_class()
        else:
            serializer = self.with_custom_columns(
                request, self.get_table_serializer_class()
            )

        return restricted(serializer, self.get_hidden_fields(request))

    def get_custom_fields(self, request: Any = None) -> list[Any]:
        """The custom fields this reader may see (generic.customfields),
        in their order; none when the model is not open to them."""
        from generic.customfields.definitions import visible

        return visible(self, request)

    def with_custom_columns(self, request: Any, serializer: Any) -> Any:
        """``serializer`` with a column per custom field."""
        from generic.customfields.serializers import with_columns

        return with_columns(serializer, self, self.get_custom_fields(request))

    def get_table_serializer_class(self) -> Any:
        if self._table_serializer_class is None:
            if self.table_serializer is not None:
                self._table_serializer_class = with_row_key(
                    self.table_serializer
                )
            else:
                self._table_serializer_class = build_table_serializer(self)

        return self._table_serializer_class

    def get_page_size(self, request: Any) -> int:
        preferences = _preferences_for(request)

        if preferences is not None and preferences.table_page_size:
            return int(preferences.table_page_size)

        return self.list_per_page or generic_settings.TABLE_PAGE_SIZE

    def get_presets(self, request: Any) -> dict[str, dict[str, Any]]:
        return {
            force_str(name): dict(preset)
            for name, preset in self.presets.items()
        }

    def get_row_actions(self, request: Any) -> list[dict[str, Any]]:
        from generic.trash import in_trash

        # A record in the trash has no page to open: its bulk actions
        # restore it or delete it for good.
        if self.trash and in_trash(request):
            return []

        actions = []
        row = "{" + ROW_KEY + "}"
        can_change = self.has_change_permission(request)
        detail = (
            self.get_detail_url_template(row)
            if self.object_page == "detail"
            else ""
        )

        # The first action with a URL is also what a double-click opens.
        if detail:
            actions.append(
                {
                    "name": "open",
                    "label": gettext("Open"),
                    "icon": "article",
                    "url": detail,
                }
            )

        url = self.get_change_url_template(row)

        # With a summary page, a read-only form adds nothing to "Open".
        if url and (can_change or not detail):
            change: dict[str, Any] = {
                "name": "change",
                "label": gettext("Edit") if can_change else gettext("View"),
                "icon": "edit" if can_change else "visibility",
                "url": url,
            }

            # Drawn as an icon of its own on each row too.
            if can_change and self.list_edit_link:
                change["inline"] = True

            actions.append(change)

        # The record's pages of the project's own, where asked for.
        actions.extend(self.get_page_row_actions(request, row))

        if self.can_duplicate(request):
            actions.append(
                {
                    "name": "duplicate",
                    "label": gettext("Duplicate"),
                    "icon": "content_copy",
                    "url": self.get_duplicate_url_template(row),
                }
            )

        if self.has_delete_permission(request):
            token = "{" + ROW_KEY + "}"
            actions.append(
                {
                    "name": "delete",
                    "label": (
                        gettext("Move to the trash")
                        if self.trash
                        else gettext("Delete")
                    ),
                    "icon": "delete",
                    "variant": "danger",
                    "apiUrl": self.get_object_api_url_template(token),
                    "previewUrl": self.get_deletion_preview_url_template(
                        token
                    ),
                }
            )

        return actions

    def get_table_options(self, request: Any) -> dict[str, Any]:
        options: dict[str, Any] = {
            "pageLength": self.get_page_size(request),
            "lengthMenu": [10, 15, 25, 50, 100],
            "stateKey": self.state_key,
            "columnSelector": True,
            "filters": True,
            "filterRow": filter_row_option(self),
            "excel": self.show_export,
            "csv": self.show_export,
            "copy": True,
            "print": True,
            "rowKey": ROW_KEY,
            "rowActions": self.get_row_actions(request),
            "bulkActions": [
                entry.as_client()
                for entry in self.get_actions(request).values()
            ],
            "bulkActionsUrl": self.get_actions_url(),
            # "Edit the selected ...", first in the selection bar's menu.
            "bulkEdit": self.get_bulk_edit_options(request),
            # "Compare the selected ...": two to six rows side by side.
            "compare": self.get_compare_options(request),
            # The Views menu: presets, saved views, the state left.
            **saved_view_options(request, self.get_presets(request)),
            # Where "Send by e-mail on a schedule" leads, for who may.
            "mailingUrl": self.get_mailing_url(request),
            "realtimeTopic": self.topic_name if self.realtime else "",
            "label": self.get_label(),
            "labelPlural": self.get_label_plural(),
            "exportName": self.model_name,
            # The address carries the filters: a filtered list can be
            # bookmarked and shared.
            "syncUrl": True,
        }

        options.update(self.table_options)

        return options

    def get_editable_options(self, request: Any) -> dict[str, Any]:
        """What a table needs to let this reader edit its cells.

        Empty unless the resource declares editable fields and this
        reader may write at least one of them: a cell nobody describes
        is drawn as text. The endpoint checks again, so this is the
        interface rather than the rule.
        """
        if not self.editable_fields:
            return {}

        from generic.sites.editable import schemas

        described = schemas(self, request)

        if not described:
            return {}

        options: dict[str, Any] = {
            "editable": described,
            "editableUrl": self.get_cells_url_template(),
        }

        # Only then: a table that never asks saves a request per cell.
        if self.asks_cell_questions():
            options["editableQuestions"] = True

        return options

    def get_table_config(
        self,
        request: Any,
        editable: bool | None = None,
        serializer: Any = None,
    ) -> dict[str, Any]:
        """This resource's table, for whoever is drawing one.

        ``editable`` is the table's decision, not the resource's: a
        list page reads, a page built for correcting rows writes, and
        the same resource serves both. ``None`` leaves it to
        ``list_editable``, which is what the resource's own list page
        passes. ``serializer`` draws other columns than the list's.
        """
        serializer = restricted(
            serializer
            or self.with_custom_columns(
                request, self.get_table_serializer_class()
            ),
            self.get_hidden_fields(request),
        )
        declared = getattr(serializer, "_declared_fields", {})
        tag_links = getattr(serializer, "generic_tag_links", {})
        columns = [
            dict(column) for column in serializer.get_datatable_columns()
        ]

        for column in columns:
            name = column.get("data")
            key = f"_fk_{name}"

            # Each tag of a relation links to its own record's page.
            if name in tag_links and not column.get("tagUrl"):
                url = self.get_related_url_template(
                    request, tag_links[name], "{id}"
                )

                if url:
                    column["tagUrl"] = url

                continue

            # A foreign key cell links to the related record's page,
            # when this user may open it.
            if key not in declared or column.get("linkUrl"):
                continue

            url = self.get_related_url_template(request, name, "{" + key + "}")

            if url:
                column.update(type="link", linkUrl=url)

        options = self.get_table_options(request)
        config = {
            "url": self.get_api_url(),
            "columns": columns,
            "options": options,
        }

        if editable is None:
            # "toggle": a list, until its reader asks for the grid.
            editable = self.list_editable is True

        if not editable:
            return config

        from generic.sites.editable import (
            add_options,
            as_grid,
            default_context,
        )

        # A table asked to be editable is a grid: nothing in it leads
        # elsewhere, whether or not this reader may write a cell.
        options.update(self.get_editable_options(request))
        # Over the resource's own rows, a new row writes its own
        # columns. A related table or a declared grid replaces this
        # with what its context allows.
        added = add_options(self, request, default_context(self))

        if added:
            options["gridAdd"] = added

        return as_grid(config)

    def get_trash_table_config(self, request: Any) -> dict[str, Any]:
        """The trash's table: the records in it, with *Restore* and
        *Delete for good*, nothing to open (``trash``)."""
        from generic.trash import TRASH_PARAM

        config = self.get_table_config(
            request,
            editable=False,
            serializer=self.get_trash_serializer_class(),
        )
        options = dict(config["options"])
        options.update(
            stateKey=f"{options.get('stateKey', '')}.trash",
            syncUrl=False,
            presets={},
            rowActions=[],
            mailingUrl="",
            extraParams={TRASH_PARAM: "1"},
            bulkActionsUrl=f"{self.get_actions_url()}?{TRASH_PARAM}=1",
            # What is in the trash is restored, not edited.
            bulkEdit={},
            compare={},
        )

        options["bulkActions"] = [
            entry.as_client()
            for entry in self.get_actions(request, trashing=True).values()
        ]

        return {**config, "options": options}

    def get_related_url_template(
        self,
        request: Any,
        path: str,
        token: str,
    ) -> str:
        """The page of the record at the end of ``path``, as a template."""
        from django.contrib.admin.utils import get_fields_from_path

        try:
            field = get_fields_from_path(self.model, path)[-1]
        except Exception:
            return ""

        if not field.is_relation:
            return ""

        related = self.site.get_resource(field.related_model)

        if related is None or not related.has_view_permission(request):
            return ""

        return related.get_object_url_template(token)

    # -- summary page ---------------------------------------------------------

    def get_detail_fieldsets(self, request: Any = None) -> Any:
        """The sections of the summary page, fieldsets style."""
        if self.detail_fieldsets:
            return self.detail_fieldsets

        fieldsets = self.get_fieldsets(request)

        extra = set(self.form_extra_fields)

        if fieldsets:
            # A question of the form is not a value of the record.
            return without_fields(fieldsets, extra) if extra else fieldsets

        names = [
            name for name in self.get_fields(request) if name not in extra
        ]
        names += [
            name
            for name in self.get_readonly_fields(request)
            if name not in names
        ]

        return ((None, {"fields": names}),)

    def get_detail_stats(self, request: Any = None) -> tuple[str, ...]:
        return tuple(self.detail_stats)

    def get_file_fields(self, request: Any = None) -> frozenset:
        """The file fields this reader may download from a record.

        Those the screens show them - in the form, on the summary page,
        in the list - and no other: the download endpoint answers 404
        for the rest. Override to narrow it further.
        """
        from generic.sites.files import exposed_file_fields

        return exposed_file_fields(self, request)

    def may_download(self, request: Any, obj: Any, field: str) -> bool:
        """Whether this reader may download ``obj``'s file ``field``.

        Asked once the record is found and the field is one the reader
        is shown: override it for a rule of the record's - a draft only
        its authors download. A refusal is a 404, and the file's link
        is left out of the record's page and its table.
        """
        return True

    def get_download_name(self, request: Any, obj: Any, field: str) -> str:
        """The name a file of ``obj`` is downloaded under.

        Empty: the stored name, which the storage may have changed to
        keep two files apart. Override to give back the name it was
        sent with, kept on the record.
        """
        return ""

    def get_related_tables(self, request: Any = None) -> list[Any]:
        """The related tables, resolved once against this resource."""
        bound = self.__dict__.get("_bound_related_tables")

        if bound is None:
            from generic.sites.related import bind_related_table

            bound = [
                bind_related_table(definition, self)
                for definition in self.related_tables
            ]
            self.__dict__["_bound_related_tables"] = bound

        return list(bound)

    def get_bound_related_table(self, name: str) -> Any:
        for bound in self.get_related_tables():
            if bound.name == name:
                return bound

        return None

    def get_trees(self) -> list[Any]:
        """The declared trees, resolved once against this resource."""
        bound = self.__dict__.get("_bound_trees")

        if bound is None:
            from generic.sites.trees import bind_tree

            bound = [bind_tree(definition, self) for definition in self.trees]
            names = [tree.name for tree in bound]

            if len(set(names)) != len(names):
                raise ImproperlyConfigured(
                    f"{type(self).__name__}.trees declares the same name "
                    f"twice."
                )

            self.__dict__["_bound_trees"] = bound

        return list(bound)

    def get_tree(self, name: str) -> Any:
        for bound in self.get_trees():
            if bound.name == name:
                return bound

        return None

    def get_outline(self) -> Any:
        """The declared outline, resolved once against the models; None
        without one."""
        if "_bound_outline" not in self.__dict__:
            from generic.sites.outlines import check

            self.__dict__["_bound_outline"] = check(self)

        return self.__dict__["_bound_outline"]

    def get_outline_config(self, request: Any) -> dict[str, Any] | None:
        """What the list page needs to offer its outline, or None when
        this reader has nothing to unfold."""
        bound = self.get_outline()

        if bound is None:
            return None

        return bound.get_config(request)

    # -- the list page's editing ----------------------------------------

    def offers_edit_toggle(self, request: Any) -> bool:
        """Whether the list page offers its *Edit* button: declared
        ``list_editable = "toggle"``, and a cell this reader may write
        or a row they may add."""
        if self.list_editable != "toggle" or not self.editable_fields:
            return False

        return bool(self.get_editable_options(request))

    def get_list_table_config(self, request: Any) -> dict[str, Any]:
        """The list page's table: a list, or the grid when the page is
        asked for it (``?edit=1``) and offers its *Edit* button."""
        toggle = self.offers_edit_toggle(request)
        editing = toggle and request.GET.get(EDIT_PARAM) == "1"
        config = self.get_table_config(
            request, editable=True if editing else None
        )

        if toggle:
            config["options"]["editToggle"] = {
                "active": editing,
                "param": EDIT_PARAM,
            }

        outline = self.get_outline_config(request)

        if outline is not None:
            config["options"]["outline"] = outline

        return config

    def get_kpis(self) -> list[Any]:
        """The declared key figures, checked once."""
        checked = self.__dict__.get("_checked_kpis")

        if checked is None:
            from generic.sites.dashboard import Kpi, check_declarations

            checked = check_declarations(self, "kpis", Kpi)
            self.__dict__["_checked_kpis"] = checked

        return list(checked)

    def get_kpi(self, name: str) -> Any:
        for kpi in self.get_kpis():
            if kpi.name == name:
                return kpi

        return None

    def get_cards(self) -> list[Any]:
        """The declared cards, checked once."""
        checked = self.__dict__.get("_checked_cards")

        if checked is None:
            from generic.sites.dashboard import Cards, check_declarations

            checked = check_declarations(self, "cards", Cards)
            self.__dict__["_checked_cards"] = checked

        return list(checked)

    def get_card_list(self, name: str) -> Any:
        for cards in self.get_cards():
            if cards.name == name:
                return cards

        return None

    def get_calendars(self) -> list[Any]:
        """The declared calendars, resolved once against this resource."""
        bound = self.__dict__.get("_bound_calendars")

        if bound is None:
            from generic.sites.calendars import bind_calendar

            bound = [bind_calendar(item, self) for item in self.calendars]
            names = [calendar.name for calendar in bound]

            if len(set(names)) != len(names):
                raise ImproperlyConfigured(
                    f"{type(self).__name__}.calendars declares the same "
                    f"name twice."
                )

            self.__dict__["_bound_calendars"] = bound

        return list(bound)

    def get_calendar(self, name: str) -> Any:
        for bound in self.get_calendars():
            if bound.name == name:
                return bound

        return None

    def get_boards(self) -> list[Any]:
        """The declared boards, resolved once against this resource."""
        bound = self.__dict__.get("_bound_boards")

        if bound is None:
            from generic.sites.boards import bind_board

            bound = [bind_board(item, self) for item in self.boards]
            names = [board.name for board in bound]
            calendars = {calendar.name for calendar in self.get_calendars()}

            if len(set(names)) != len(names) or calendars & set(names):
                raise ImproperlyConfigured(
                    f"{type(self).__name__}.boards declares the same name "
                    f"twice, or a calendar's."
                )

            self.__dict__["_bound_boards"] = bound

        return list(bound)

    def get_board(self, name: str) -> Any:
        for bound in self.get_boards():
            if bound.name == name:
                return bound

        return None

    def get_grids(self) -> list[Any]:
        """The declared grids, resolved once against this resource."""
        bound = self.__dict__.get("_bound_grids")

        if bound is None:
            from generic.sites.grids import bind_grid

            bound = [bind_grid(definition, self) for definition in self.grids]
            self.__dict__["_bound_grids"] = bound

        return list(bound)

    def get_bound_grid(self, name: str) -> Any:
        for bound in self.get_grids():
            if bound.name == name:
                return bound

        return None

    # -- charts -----------------------------------------------------------

    def get_charts(self, request: Any = None) -> list[Any]:
        return list(self.charts)

    def get_chart(self, name: str) -> Any:
        for chart in self.get_charts():
            if chart.name == name:
                return chart

        return None

    def get_chart_config(
        self,
        request: Any,
        name: str,
        **overrides: Any,
    ) -> dict[str, Any] | None:
        """What a page needs to draw one chart, or None when hidden."""
        chart = self.get_chart(name)

        if chart is None:
            raise ImproperlyConfigured(
                f"{type(self).__name__} has no chart named '{name}'."
            )

        if not chart.is_visible(request, self):
            return None

        return chart.get_config(self, request, **overrides)

    def get_list_chart_configs(self, request: Any) -> list[dict[str, Any]]:
        """The charts above the list; they follow its filters."""
        configs = [
            self.get_chart_config(request, name, table="#datatable")
            for name in self.list_charts
        ]

        return [
            {**config, "folded": self.list_charts_folded}
            for config in configs
            if config
        ]

    def get_detail_chart_configs(
        self,
        request: Any,
        obj: Any,
    ) -> list[dict[str, Any]]:
        """The charts of a summary page, narrowed to ``obj``."""
        configs = []

        for reference in self.detail_charts:
            table_name, _, chart_name = reference.partition(".")
            bound = self.get_bound_related_table(table_name)

            if bound is None or not chart_name:
                raise ImproperlyConfigured(
                    f"{type(self).__name__}.detail_charts names "
                    f"'{reference}': give '<related table>.<chart>'."
                )

            config = bound.get_chart_config(request, obj, chart_name)

            if config:
                configs.append(config)

        return configs

    def get_chart_builder(self) -> Any:
        """The chart its reader draws above the list, resolved and
        checked (``generic.sites.chart_builder``), or None.

        Built once per process: a field it cannot chart raises
        ``ImproperlyConfigured`` when the resource is registered.
        """
        if "_chart_builder" not in self.__dict__:
            from generic.sites.chart_builder import bind

            self.__dict__["_chart_builder"] = bind(self)

        return self.__dict__["_chart_builder"]

    def get_chart_builder_for(self, request: Any) -> Any:
        """The chart builder as this reader may use it: nothing grouped
        or summed through a field they may not see."""
        builder = self.get_chart_builder()

        if builder is None:
            return None

        return builder.without(self.get_hidden_fields(request))

    def get_chart_builder_config(self, request: Any) -> dict[str, Any] | None:
        """What the list page needs to draw the chart builder's panel,
        or None for who may not read the rows."""
        builder = self.get_chart_builder_for(request)

        if builder is None or not self.has_view_permission(request):
            return None

        return {
            "name": "chart-builder",
            "title": gettext("Chart"),
            "url": self.get_chart_builder_url(),
            "height": "20rem",
            "period": "",
            "periods": [],
            "model": self.label_lower,
            "topic": self.topic_name if self.realtime else "",
            "extraParams": {},
            "table": "#datatable",
            "builder": {
                **builder.describe(),
                # Where the panel remembers what it showed, per table.
                "storageKey": f"generic.chart-builder.{self.state_key}",
            },
        }

    # -- forms ------------------------------------------------------------

    def get_fieldsets(self, request: Any = None) -> Any:
        if self.fieldsets:
            return self.fieldsets

        # Admin style: a tuple inside ``fields`` shares one row, which
        # only a fieldset can say.
        if self.fields is not None and any(
            isinstance(entry, (list, tuple)) for entry in self.fields
        ):
            return ((None, {"fields": tuple(self.fields)}),)

        return self.fieldsets

    def get_fields(self, request: Any = None) -> list[str]:
        fieldsets = self.get_fieldsets(request)

        if fieldsets:
            return flatten_fieldsets(fieldsets)

        if self.fields is not None:
            return list(self.fields)

        return default_form_fields(self.model, exclude=self.exclude)

    def get_field_permissions(self) -> dict[str, tuple[Any, Any]]:
        """``field_permissions`` as ``{name: (view, change)}``."""
        normalized = {}

        for name, rule in self.field_permissions.items():
            if isinstance(rule, str) or rule is None:
                rule = (rule, None)
            elif isinstance(rule, dict):
                rule = (rule.get("view"), rule.get("change"))

            view, change = tuple(rule) + (None,) * (2 - len(tuple(rule)))
            normalized[name] = (view, change)

        return normalized

    def get_hidden_fields(self, request: Any) -> frozenset[str]:
        """The fields this reader may not see (``field_permissions``).

        Without a request - a task, a command - every guarded field is
        hidden: nothing is shown to nobody in particular.
        """
        from generic.customfields.definitions import hidden_names

        user = getattr(request, "user", None)

        return frozenset(
            name
            for name, (view, _change) in self.get_field_permissions().items()
            if view and not (user is not None and user.has_perm(view))
        ) | hidden_names(self, request)

    def get_locked_fields(self, request: Any) -> frozenset[str]:
        """The fields this reader may see but not change - and the
        hidden ones, which they cannot change either."""
        from generic.customfields.definitions import locked_names

        user = getattr(request, "user", None)
        locked = {
            name
            for name, (_view, change) in self.get_field_permissions().items()
            if change and not (user is not None and user.has_perm(change))
        }

        return (
            frozenset(locked)
            | locked_names(self, request)
            | self.get_hidden_fields(request)
        )

    def visible_paths(
        self, request: Any, paths: Sequence[str]
    ) -> tuple[str, ...]:
        """``paths`` (ORM paths: search fields) without the hidden fields'.

        A search through a field the reader may not see would tell them
        its value, one guess at a time.
        """
        hidden = self.get_hidden_fields(request)

        if not hidden:
            return tuple(paths)

        return tuple(
            path
            for path in paths
            if path.lstrip("^=@$").split("__")[0] not in hidden
        )

    def get_readonly_fields(self, request: Any = None) -> tuple[str, ...]:
        from generic.sites.transitions import state_fields

        declared = tuple(self.readonly_fields)
        fields = set(self.get_fields(request))

        # A state moves through its transitions, never through a form.
        return declared + tuple(
            name
            for name in state_fields(self)
            if name not in declared and name in fields
        )

    def get_form_serializer_for(self, request: Any) -> Any:
        """The form's serializer for this reader: without the fields they
        may not see, and the ones they may not change read only
        (``field_permissions``). What every endpoint writes and reads a
        record through; override ``get_form_serializer_class``."""
        from generic.customfields.definitions import declaration
        from generic.customfields.serializers import with_form_fields

        serializer = self.get_form_serializer_class()
        declared = declaration(self)

        if declared is not None:
            serializer = with_form_fields(
                serializer,
                self,
                self.get_custom_fields(request),
                declared.section,
            )

        from generic.sites.locks import guarded

        return guarded(
            restricted(
                serializer,
                self.get_hidden_fields(request),
                self.get_locked_fields(request),
            ),
            self,
        )

    def get_form_serializer_class(self) -> Any:
        if self.form_serializer is not None:
            return self.form_serializer

        if self._form_serializer_class is None:
            self._form_serializer_class = build_form_serializer(
                self.model,
                fields=self.get_fields(),
                readonly_fields=self.get_readonly_fields(),
                fieldsets=self.get_fieldsets(),
                overrides=forward_overrides(self, self.form_overrides),
                extra_kwargs=self.form_field_kwargs,
                extra_fields=self.form_extra_fields,
                source=self,
            )

        return self._form_serializer_class

    def get_inline_instances(self) -> list[Any]:
        if self._inline_instances is None:
            self._inline_instances = [
                inline_class(self.model, self.site)
                for inline_class in self.inlines
            ]

        return self._inline_instances

    def get_inline_definitions(
        self,
        request: Any,
        obj: Any = None,
    ) -> tuple[Any, ...]:
        return tuple(
            inline.get_definition(request, obj)
            for inline in self.get_inline_instances()
            if inline.is_visible(request, obj)
        )

    # -- actions ------------------------------------------------------------

    def _describe(self, text: Any) -> str:
        text = force_str(text)

        if "%(" not in text:
            return text

        return text % {
            "verbose_name": self.opts.verbose_name,
            "verbose_name_plural": self.opts.verbose_name_plural,
        }

    def has_record_action(self, request: Any, obj: Any, name: str) -> bool:
        """Whether the record's page offers the action ``name`` for
        ``obj``, now.

        The list offers every action, whatever is selected; a record's
        page knows the record. Override to leave out what does not
        apply to it - approving what is approved, releasing what nobody
        holds - so the page shows what can be done, not everything
        that exists. The action itself still decides when it runs.
        """
        return True

    def get_actions(
        self,
        request: Any,
        trashing: bool | None = None,
    ) -> dict[str, ResourceAction]:
        """The bulk actions this user may run, by name - in the trash's
        table, with ``trashing``: by default, when ``request`` is the
        trash's."""
        from generic.trash import in_trash

        actions: dict[str, ResourceAction] = {}

        # The trash's table offers its own two, whatever the list's are.
        if trashing is None:
            trashing = in_trash(request)

        trashing = self.trash and trashing
        declared = TRASH_ACTIONS if trashing else self.actions

        for entry in declared:
            if isinstance(entry, str):
                function = getattr(self, entry, None)

                if function is None:
                    raise ImproperlyConfigured(
                        f"{type(self).__name__}.actions names '{entry}', "
                        f"which is not a method of the resource."
                    )

                name = entry
                call = function
            else:
                function = entry
                name = entry.__name__
                call = functools.partial(entry, self)

            permissions = getattr(function, "allowed_permissions", ("change",))

            if not all(
                self.has_action_permission(request, permission)
                for permission in permissions
            ):
                continue

            description = getattr(function, "short_description", None)
            confirm = getattr(function, "confirmation", None)
            tip = getattr(function, "help_text", None)

            if self.trash and name == "delete_selected":
                description, confirm = TRASH_DELETE[trashing]

            actions[name] = ResourceAction(
                name=name,
                function=call,
                description=self._describe(
                    description or name.replace("_", " ").capitalize()
                ),
                icon=getattr(function, "icon", "") or "",
                confirm=self._describe(confirm) if confirm else "",
                variant=getattr(function, "variant", "default") or "default",
                help=self._describe(tip) if tip else "",
            )

        if self.transition_actions and not trashing:
            actions.update(self.get_transition_actions(request))

        if self.labels and not trashing:
            actions.update(self.get_label_actions(request))

        if not trashing:
            actions.update(self.get_personal_data_actions(request))

        return actions

    def get_personal_data_actions(
        self, request: Any
    ) -> dict[str, ResourceAction]:
        """*Anonymize*, for whoever may delete, when ``personal_data``
        is declared with its ``action``."""
        declared = self.personal_data

        if (
            declared is None
            or not declared.action
            or not self.has_action_permission(request, "delete")
        ):
            return {}

        from generic import privacy

        return {
            privacy.ACTION_NAME: ResourceAction(
                name=privacy.ACTION_NAME,
                function=privacy.anonymize_action(self),
                description=gettext("Anonymize"),
                icon="person_off",
                confirm=self._describe(
                    gettext(
                        "Anonymize the selected %(verbose_name_plural)s? "
                        "Their personal data is erased, from their "
                        "history too. This cannot be undone."
                    )
                ),
                variant="danger",
                help=self._describe(
                    gettext(
                        "Erase the personal data of the selected "
                        "%(verbose_name_plural)s (GDPR), keeping the "
                        "records themselves."
                    )
                ),
                undo=False,
            )
        }

    # -- labels -------------------------------------------------------------

    def get_labels(self) -> Any:
        """The labels declared, checked once per process
        (``generic.sites.labels.check``); None without."""
        if "_labels" not in self.__dict__:
            from generic.sites.labels import check

            self.__dict__["_labels"] = check(self)

        return self.__dict__["_labels"]

    def get_label_actions(self, request: Any) -> dict[str, ResourceAction]:
        """*Print labels*, for a reader who may open the sheet."""
        from generic.sites import labels

        page = self.get_page(labels.SHEET_PAGE)

        if page is None or not self.has_page_permission(request, page):
            return {}

        return {
            labels.ACTION_NAME: ResourceAction(
                name=labels.ACTION_NAME,
                function=labels.print_action(self),
                description=gettext("Print labels"),
                icon="qr_code_2",
                help=self._describe(
                    gettext(
                        "A sheet of labels of the selected "
                        "%(verbose_name_plural)s, each with a QR code "
                        "leading to its page."
                    )
                ),
            )
        }

    # -- transitions ----------------------------------------------------------

    def get_transitions(self) -> dict[str, Any]:
        """The model's transitions this resource offers, by name.

        Read once per process, and checked: a bad declaration raises
        ``ImproperlyConfigured`` when the resource is registered.
        """
        if self._transitions is None:
            from generic.sites.transitions import read_transitions

            self._transitions = read_transitions(self)

        return self._transitions

    def get_available_transitions(self, request: Any, obj: Any) -> list[Any]:
        """The transitions ``request``'s user may take on ``obj`` now."""
        from generic.sites.transitions import available

        return available(self, request, obj)

    def get_transition_actions(self, request: Any) -> dict[str, Any]:
        """One bulk action per transition asking for nothing."""
        from generic.sites.transitions import (
            action_name,
            bulk_action,
            may_offer,
        )

        actions = {}

        for info in self.get_transitions().values():
            if info.fields or not may_offer(self, request, info):
                continue

            actions[action_name(info)] = ResourceAction(
                name=action_name(info),
                function=bulk_action(self, info),
                description=force_str(info.label),
                icon=info.icon,
                confirm=force_str(info.confirm) if info.confirm else "",
                variant=info.variant,
            )

        return actions

    @action(
        description=_("Delete selected %(verbose_name_plural)s"),
        permissions=("delete",),
        confirm=_(
            "Delete the selected %(verbose_name_plural)s? This cannot be "
            "undone."
        ),
        icon="delete",
        variant="danger",
    )
    def delete_selected(self, request: Any, queryset: QuerySet) -> dict:
        """The admin's built-in action, with the same safety net.

        Nothing is deleted when any row is protected by a relation, and
        the answer names what stands in the way. With a trash, the rows
        go to it - and from it, for good.
        """
        from generic.sites.locks import delete_refusal
        from generic.trash import in_trash

        # What the record's own Delete refuses, the selection refuses
        # too: the rules of has_delete_permission(request, obj) hold
        # whether one record is deleted or fifty.
        refused = self.refused_deletions(request, queryset)

        if refused:
            return {"level": "error", "message": permission_refusal(refused)}

        # A locked record stays, and so does the rest of the selection:
        # the answer says how many stood in the way.
        held = (
            queryset.count()
            - self.unlocked(request, queryset, delete=True).count()
        )

        if held:
            return {"level": "error", "message": delete_refusal(held)}

        collector = NestedObjects(using=router.db_for_write(self.model))
        collector.collect(list(queryset))

        if collector.protected:
            names = sorted({force_str(item) for item in collector.protected})

            return {
                "level": "error",
                "message": gettext(
                    "Nothing was deleted: other records depend on the "
                    "selection (%(names)s)."
                )
                % {"names": ", ".join(names[:5])},
            }

        count = 0

        with transaction.atomic():
            for instance in queryset:
                self.delete_model(request, instance)
                count += 1

        if self.trash and not in_trash(request):
            return {
                "level": "success",
                "message": ngettext(
                    "%(count)s %(name)s moved to the trash.",
                    "%(count)s %(name_plural)s moved to the trash.",
                    count,
                )
                % {
                    "count": count,
                    "name": self.opts.verbose_name,
                    "name_plural": self.opts.verbose_name_plural,
                },
            }

        return {
            "level": "success",
            "message": ngettext(
                "%(count)s %(name)s deleted.",
                "%(count)s %(name_plural)s deleted.",
                count,
            )
            % {
                "count": count,
                "name": self.opts.verbose_name,
                "name_plural": self.opts.verbose_name_plural,
            },
        }

    # -- bulk edit ----------------------------------------------------------

    def get_bulk_edit_fields(self) -> dict[str, Any]:
        """The fields a selection may be given one value of, resolved
        and checked (``generic.sites.bulk_edit.BulkField``), by name.

        Built once per process: a typo in the declaration raises
        ``ImproperlyConfigured`` when the resource is registered.
        """
        if self._bulk_edit_fields is None:
            from generic.sites.bulk_edit import check

            self._bulk_edit_fields = check(self)

        return self._bulk_edit_fields

    def can_bulk_edit(self, request: Any) -> bool:
        """Whether this reader is offered the bulk edit at all. Each
        record is asked again (``has_change_permission(request, obj)``,
        ``can_edit_column``) when it is written."""
        return bool(
            self.get_bulk_edit_fields()
        ) and self.has_change_permission(request)

    def get_bulk_edit_options(self, request: Any) -> dict[str, Any]:
        """The selection bar's entry, or nothing for who may not."""
        if not self.can_bulk_edit(request):
            return {}

        return {
            "url": self.get_bulk_edit_url(),
            "label": self._describe(
                gettext("Edit the selected %(verbose_name_plural)s")
            ),
        }

    # -- comparing records --------------------------------------------------

    def get_compare_sections(self) -> list[tuple[str, list[str]]]:
        """The sections compared, ``(title, names)``, resolved and
        checked once per process (``generic.sites.compare.check``)."""
        sections = self.__dict__.get("_compare_sections")

        if sections is None:
            from generic.sites.compare import check

            sections = check(self)
            self.__dict__["_compare_sections"] = sections

        return list(sections)

    def can_compare(self, request: Any) -> bool:
        """Whether this reader is offered *Compare the selected ...*."""
        if not self.get_compare_sections():
            return False

        from generic.sites.compare import PAGE_NAME

        page = self.get_page(PAGE_NAME)

        return page is not None and self.has_page_permission(request, page)

    def get_compare_options(self, request: Any) -> dict[str, Any]:
        """The selection bar's entry, or nothing for who may not."""
        if not self.can_compare(request):
            return {}

        from generic.sites.compare import MAX_COMPARED, PAGE_NAME

        return {
            "url": self.get_page_url(PAGE_NAME),
            "label": self._describe(
                gettext("Compare the selected %(verbose_name_plural)s")
            ),
            "max": MAX_COMPARED,
        }

    # -- duplicating records ------------------------------------------------

    def get_duplicate(self) -> Any:
        """``duplicate`` resolved and checked once per process
        (``generic.sites.duplicates.BoundDuplicate``), or None."""
        if "_duplicate" not in self.__dict__:
            from generic.sites.duplicates import resolve

            self.__dict__["_duplicate"] = resolve(self)

        return self.__dict__["_duplicate"]

    def can_duplicate(self, request: Any, obj: Any = None) -> bool:
        """Whether this reader is offered *Duplicate* (for ``obj``):
        declared, the add permission, the view permission of the record
        and the declaration's own ``permission``."""
        bound = self.get_duplicate()

        return (
            bound is not None
            and self.has_add_permission(request)
            and self.has_view_permission(request, obj)
            and bound.allows(request, obj)
        )

    def get_duplicate_initial(self, request: Any, obj: Any) -> dict:
        """What the duplicate form of ``obj`` opens with: ``values``,
        their ``display`` labels, ``inlines`` rows and the ``copies``
        offered. Override to change a value of the copy::

            def get_duplicate_initial(self, request, obj):
                initial = super().get_duplicate_initial(request, obj)
                initial["values"]["title"] = f"{obj.title} (2)"
                return initial
        """
        return self.get_duplicate().initial(request, obj)

    def save_duplicate(
        self,
        request: Any,
        source: Any,
        target: Any,
        related: Sequence[str],
    ) -> None:
        """Copy what was ticked of ``source``'s declared relations to
        ``target``, the new record just saved, in its transaction. The
        reprogrammable step: raise a ``ValidationError`` to refuse the
        copy, which rolls the new record back too."""
        if related:
            self.get_duplicate().copy_related(request, source, target, related)

    def save_bulk_edit(self, request: Any, serializer: Any, obj: Any) -> Any:
        """Write one record of a bulk edit. The reprogrammable step.

        ``serializer`` is the form serializer, validated, holding the
        changed fields only. The default is the form's own write,
        ``save_model(request, serializer, change=True)``. Override to
        refuse on a rule of the application's (raise a
        ``ValidationError``: the record is left as it was and named) or
        to do more::

            def save_bulk_edit(self, request, serializer, obj):
                if obj.is_locked:
                    raise ValidationError(gettext("This is locked."))

                return super().save_bulk_edit(request, serializer, obj)
        """
        return self.save_model(request, serializer, change=True)

    # -- hooks --------------------------------------------------------------

    def save_model(
        self,
        request: Any,
        serializer: Any,
        change: bool,
    ) -> Any:
        """Write a validated serializer. Override to stamp the author."""
        return serializer.save()

    # -- editing in the table ---------------------------------------------

    def get_editable_columns(self) -> dict[str, Any]:
        """The editable columns, resolved against their models.

        Built once per process, like the serializers: these are
        declarations, so a typo is an error at start-up.
        """
        if self._editable_columns is None:
            from generic.sites.editable import columns_of

            self._editable_columns = columns_of(self)

        return self._editable_columns

    def can_edit_column(
        self,
        request: Any,
        column: str,
        obj: Any = None,
    ) -> bool:
        """Whether this column may be edited at all, before permissions.

        Override for a rule of the application's own - a field that
        freezes once the record is closed, a column only a supervisor
        touches. The model's change permission is checked as well, and
        separately.
        """
        return True

    def may_write_column(
        self,
        request: Any,
        column: str,
        obj: Any = None,
    ) -> bool:
        """``can_edit_column``, and not a field this reader may not
        change (``field_permissions``). What every write asks."""
        if column.split("__")[0] in self.get_locked_fields(request):
            return False

        # A locked record's frozen fields; a column of a record it points
        # at obeys that record's own lock (``editable.may_edit``).
        if "__" not in column and self.get_record_lock(request, obj).freezes(
            column
        ):
            return False

        return self.can_edit_column(request, column, obj)

    def save_editable(
        self,
        request: Any,
        obj: Any,
        changes: dict[str, Any],
    ) -> None:
        """Write the cells of one row. The reprogrammable step.

        ``changes`` is keyed by public column name, so a row may carry
        fields of several models at once. The default resolves each one
        against its record, validates it with the same serializer the
        form uses, and saves - all of it in one transaction.

        Override to raise a workflow, write somewhere else, or refuse::

            def save_editable(self, request, obj, changes):
                if "status" in changes and obj.is_locked:
                    raise ValidationError({"status": "This is closed."})

                super().save_editable(request, obj, changes)
                notify_the_desk(obj)
        """
        from generic.sites.editable import write

        write(self, request, obj, changes)

    def get_cell_questions(
        self,
        request: Any,
        obj: Any,
        changes: dict[str, Any],
    ) -> list[dict[str, Any]]:
        """What to ask the reader before these cells are written.

        ``changes`` is what ``save_editable`` will receive: the raw
        values sent, by public column name. Each question is a dict,
        ``{"name", "label", "type": "boolean", "default", "help"}``
        (``help`` optional); the table shows one toggle per question
        before it writes, and the answers reach ``save_editable`` as
        ``request.cell_answers``, ``{name: bool}``. A write that does
        not answer is refused (409), so an API client cannot skip
        them. Nothing asked by default::

            def get_cell_questions(self, request, obj, changes):
                if changes.get("status") != "closed":
                    return []

                return [{
                    "name": "notify",
                    "label": _("Tell the customer?"),
                    "type": "boolean",
                    "default": True,
                }]
        """
        return []

    def asks_cell_questions(self) -> bool:
        """Whether ``get_cell_questions`` is this resource's own: the
        table then asks the server before each write, and only then."""
        declared = type(self).get_cell_questions

        return (
            declared is not ModelResource.get_cell_questions
            or "get_cell_questions" in vars(self)
        )

    def create_editable(
        self,
        request: Any,
        values: dict[str, Any],
        fixed: dict[str, Any],
    ) -> Any:
        """Create the record of a row added in a grid, and return it.

        ``values`` are the row's cells, by column name - only columns
        the grid lets a new row write ever reach here. ``fixed`` is what
        the grid imposes, by field name: the ticket a timesheet row
        belongs to, what a declared grid's ``add_values`` returns.

        The default validates with the form serializer and saves through
        ``save_model``, as the add page does. Override to number the
        record, fill in the author, or create something else entirely::

            def create_editable(self, request, values, fixed):
                fixed = {**fixed, "author": request.user.pk}

                return super().create_editable(request, values, fixed)
        """
        from generic.sites.editable import create

        return create(self, request, values, fixed)

    def delete_model(self, request: Any, obj: Any) -> None:
        """Delete ``obj`` - into the trash, with ``trash``, unless it is
        the trash's own *Delete for good*."""
        from generic.trash import in_trash, is_trashed, move_to_trash

        if self.trash and not (in_trash(request) and is_trashed(obj)):
            move_to_trash(obj, getattr(request, "user", None))

            return

        obj.delete()

    @action(
        description=_("Restore"),
        permissions=("delete",),
        confirm=_("Put the selected %(verbose_name_plural)s back?"),
        icon="restore_from_trash",
    )
    def restore_from_trash(self, request: Any, queryset: QuerySet) -> dict:
        """The trash's: the selected records, back where they were."""
        from generic.trash import restore

        # Putting a record back is undoing its deletion: whoever may not
        # delete it may not restore it either.
        refused = self.refused_deletions(request, queryset)

        if refused:
            return {
                "level": "error",
                "message": permission_refusal(refused, restore=True),
            }

        count = 0

        with transaction.atomic():
            for instance in queryset:
                restore(instance)
                count += 1

        return {
            "level": "success",
            "message": ngettext(
                "%(count)s %(name)s restored.",
                "%(count)s %(name_plural)s restored.",
                count,
            )
            % {
                "count": count,
                "name": self.opts.verbose_name,
                "name_plural": self.opts.verbose_name_plural,
            },
        }

    # -- imports ------------------------------------------------------------

    def get_importer(self, request: Any) -> Any:
        """The import of this resource for ``request``, or None."""
        from generic.sites.imports import Importer, declaration_of

        if declaration_of(self) is None:
            return None

        return Importer(self, request)

    def can_import(self, request: Any) -> bool:
        """Whether ``request``'s user may import into this resource."""
        importer = self.get_importer(request)

        return importer is not None and importer.is_allowed()

    def clean_import_row(
        self,
        request: Any,
        values: dict[str, Any],
        row_number: int,
    ) -> dict[str, Any]:
        """One row's values, converted, before the form serializer sees
        them. Return them, changed or not; raise ``ValidationError`` to
        refuse the row with a message::

            def clean_import_row(self, request, values, row_number):
                values["reference"] = values["reference"].upper()

                return values
        """
        return values

    def save_import_row(
        self,
        request: Any,
        serializer: Any,
        instance: Any,
    ) -> Any:
        """Write one imported row. ``instance`` is None for a new one.

        The default is the form's own step, ``save_model``, so a
        resource stamping its author on save stamps imported rows too.
        """
        return self.save_model(
            request, serializer, change=instance is not None
        )

    def get_viewset_class(self) -> Any:
        from generic.sites.viewsets import ResourceViewSet

        base = self.viewset_class or ResourceViewSet

        return type(
            f"{self.model.__name__}ResourceViewSet",
            (base,),
            {"resource": self, "__module__": base.__module__},
        )


def _preferences_for(request: Any) -> Any:
    """The requesting user's saved preferences, cached on the request."""
    if request is None:
        return None

    cached = getattr(request, "_generic_preferences", None)

    if cached is not None:
        return cached

    user = getattr(request, "user", None)

    if user is None or not user.is_authenticated:
        return None

    from generic.accounts.models import UserPreferences

    preferences = UserPreferences.for_user(user)
    request._generic_preferences = preferences

    return preferences


def permission_refusal(count: int, restore: bool = False) -> str:
    """Why nothing of a selection was deleted - or restored: ``count``
    of its records are not the reader's to delete."""
    if restore:
        return ngettext(
            "Nothing was restored: you may not delete %(count)s of the "
            "selected records, so you may not restore it.",
            "Nothing was restored: you may not delete %(count)s of the "
            "selected records, so you may not restore them.",
            count,
        ) % {"count": count}

    return ngettext(
        "Nothing was deleted: you may not delete %(count)s of the "
        "selected records.",
        "Nothing was deleted: you may not delete %(count)s of the "
        "selected records.",
        count,
    ) % {"count": count}
