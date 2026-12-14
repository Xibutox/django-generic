"""A list unfolding into its related records, edited where they stand.

A supplier, the equipment bought from it, the maintenance visits of
each piece: three tables, three pages - or one view, where each
supplier has an arrow to its equipment and each piece of equipment an
arrow to its visits. Declared on the resource of the top level, by the
relations to walk down::

    auto(Supplier, related=("equipment",),
         outline=("equipment", "maintenances"))

    @register(Customer)
    class CustomerResource(ModelResource):
        outline = Outline(
            Level("tickets", columns=("reference", "title", "status")),
            "time_entries",
            title=_("Tickets and time"),
        )

Each name is a relation of the level above - a reverse foreign key's
related name, or a many-to-many - exactly as ``related`` takes it. The
list page gets an *Outline* button in its table's toolbar: the rows
make way for the outline, which follows the table's filters, search and
order for its first level.

Each level is drawn with its own resource's columns - its own table's,
the same renderers - and the cells its resource lets this reader edit
(``editable_fields``) are their controls, written as a grid writes them
(``PATCH .../<pk>/cells/``, the level resource's ``save_editable``).
For a cell that does not apply to a particular record, its row serializer
may include ``_outline_hidden``, a list of column names. Those cells are
empty in both reading and editing; the server must still enforce writes.
When an inline write creates a sibling, its cell response may include
``_outline_created`` with the sibling's primary key. The outline reloads
that section, waiting until other edits are safe to replace and loading
through the new record if it is beyond the current page.
Nothing is loaded before it is unfolded: one request a level, a page
at a time, from ``GET api/<app>/<model>/outline/``.

A level may unfold into several relations, side by side, each drawn
in the order declared with its own heading, columns, pages and *Add*::

    outline = Outline(
        Level("architectures", children=(
            "milestones",
            Level("platforms", children=("milestones",)),
        )),
    )

Below the top, a level whose records are kept in an order of their own
- an integer field its ordering starts with, ``position`` say - has
them dragged into another order (``POST .../outline/move/``), and in
edit mode a record opens in a dialog for the fields its row does not
show - in or out of edit mode with ``Level(open_in_dialog=True)``.

The browser names a level by its number and a record by its key; the
endpoint resolves both through the declaration and the resources' own
querysets, so a reader never sees a record a resource would not list,
nor a level whose model they may not view.
"""

from __future__ import annotations

import dataclasses
from typing import Any, Sequence
from urllib.parse import urlencode

from django.core.exceptions import FieldDoesNotExist, ImproperlyConfigured
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import models, transaction
from django.db.models import Count, Max, OuterRef, Subquery
from django.db.models.functions import Coalesce
from django.utils.encoding import force_str
from django.utils.translation import gettext
from rest_framework.exceptions import (
    NotFound,
    PermissionDenied,
    ValidationError,
)

from generic.api.tags import PALETTE, clean_color

#: The most levels below the top an outline walks.
MAX_LEVELS = 5

#: The most records one request may ask for.
MAX_LIMIT = 200

#: The most records of a level one request may unfold at once
#: (``parents``): each gets its first page.
MAX_PARENTS = 25

#: Long texts a level shows besides its visible columns, when it names
#: none.
MAX_TEXT_COLUMNS = 2

#: The most relations one outline unfolds into, every level counted.
MAX_RELATIONS = 20

#: The annotation carrying how many records of the next level a record
#: has; a level unfolding into several relations gets one per relation,
#: ``_outline_children_<n>``.
CHILDREN = "_outline_children"

#: Where the parent's key goes in a level's *Add* address.
PARENT_TOKEN = "{parent}"


@dataclasses.dataclass(frozen=True)
class Level:
    """One level below the top: the relation reaching it."""

    #: The relation of the level above, by the name it is reached by:
    #: a reverse foreign key's related name, a many-to-many.
    name: str
    #: The columns shown, by their names in the level resource's
    #: ``list_display``; the first one beside the arrow. Default: the
    #: resource's visible columns, without the one pointing back up.
    columns: Sequence[str] | None = None
    #: The heading of the level. Default: the model's plural name.
    title: Any = None
    #: Whether this level's cells are edited in place, where the
    #: resource allows it.
    editable: bool = True
    #: The integer field keeping the records in their order among their
    #: parent's, dragged to change it. Default: the field the level's
    #: ordering starts with (its key back up aside), when it is an
    #: ascending integer field. ``False``: never dragged.
    position: Any = None
    #: The colour marking its rows, a CSS colour. Default: one of the
    #: palette's, a colour a model of the outline. ``False``: none.
    color: Any = None
    #: The relations each record of the level unfolds into, side by
    #: side in this order: names, or ``Level``. Default: the next level
    #: of the outline's chain, if any.
    children: Sequence[Any] = ()
    #: Whether a record's link opens its form in a dialog over the
    #: outline, edit mode or not - its section read again once saved.
    #: Default: only while editing.
    open_in_dialog: bool = False

    def __post_init__(self) -> None:
        children = self.children

        if isinstance(children, (str, Level)):
            children = (children,)

        object.__setattr__(
            self,
            "children",
            tuple(
                child if isinstance(child, Level) else Level(name=child)
                for child in (children or ())
            ),
        )


class Outline:
    """Declare the levels a list unfolds into.

    ``Outline("equipment", "maintenances")``: each level a relation
    name, or a ``Level`` to say more about it - each one below the
    level before. A level unfolding into several relations names them
    in its ``children``; ``Outline(children=(...))`` does the same for
    the top.
    """

    def __init__(
        self,
        *levels: Any,
        children: Sequence[Any] = (),
        title: Any = None,
        columns: Sequence[str] | None = None,
        page_size: int = 25,
        editable: bool = True,
        max_columns: int = 6,
        icon: str = "account_tree",
        color: Any = None,
        colors: bool = True,
        open_in_dialog: bool = False,
    ) -> None:
        #: The levels below the top, in order: a chain, each one below
        #: the one before.
        self.levels = tuple(
            level if isinstance(level, Level) else Level(name=level)
            for level in levels
        )
        #: The relations the top unfolds into side by side, in place of
        #: a chain.
        self.children = Level(name="", children=children).children
        #: The button's tip and the outline's label. Default:
        #: "Outline".
        self.title = title
        #: The top level's columns, as ``Level.columns``.
        self.columns = (
            columns
            if columns is None or isinstance(columns, str)
            else tuple(columns)
        )
        #: Records per request when a level unfolds; "Show more" asks
        #: for the next ones.
        self.page_size = page_size
        #: Nothing edited at any level when False.
        self.editable = editable
        #: Columns a level shows at most, when none are declared.
        self.max_columns = max_columns
        self.icon = icon
        #: The top level's colour, as ``Level.color``.
        self.color = color
        #: Rows coloured by their model when True: the records of one
        #: model told from another's at a glance.
        self.colors = colors
        #: The top level's records open in a dialog, as
        #: ``Level.open_in_dialog``.
        self.open_in_dialog = open_in_dialog

    def __repr__(self) -> str:
        if self.children:
            names = ", ".join(repr(level.name) for level in self.children)

            return f"Outline(children=({names}))"

        names = ", ".join(repr(level.name) for level in self.levels)

        return f"Outline({names})"


def tree_of(outline: Outline, where: str) -> tuple[Level, ...]:
    """The relations the top unfolds into, each carrying its own: the
    chain of ``Outline(a, b, c)`` is ``a`` holding ``b`` holding ``c``."""
    if outline.levels and outline.children:
        raise ImproperlyConfigured(
            f"{where} names levels and children: either a chain, "
            f"Outline('a', 'b'), or the top's relations side by side, "
            f"Outline(children=('a', 'b'))."
        )

    if outline.children:
        return tuple(outline.children)

    below: tuple[Level, ...] = ()

    for level in reversed(outline.levels):
        if below and level.children:
            raise ImproperlyConfigured(
                f"{where}: '{level.name}' has children and a level after "
                f"it. Name every relation below it in its children, or "
                f"give children to the last level only."
            )

        if below:
            level = dataclasses.replace(level, children=below)

        below = (level,)

    return below


def as_outline(value: Any, owner: str) -> Outline | None:
    """What a resource's ``outline`` says, as an ``Outline``."""
    if value in (None, False, (), ""):
        return None

    if isinstance(value, Outline):
        return value

    if isinstance(value, (str, Level)):
        return Outline(value)

    if isinstance(value, (list, tuple)):
        return Outline(*value)

    raise ImproperlyConfigured(
        f"{owner}.outline is {value!r}: relation names, or "
        f"Outline(...), are expected."
    )


def relation_of(model: Any, name: Any, where: str) -> tuple[Any, str]:
    """The model ``name`` reaches from ``model``, and the name leading
    back from it - what its rows are filtered on."""
    if not isinstance(name, str) or not name:
        raise ImproperlyConfigured(
            f"{where} holds {name!r}: a relation's name is expected."
        )

    try:
        field = model._meta.get_field(name)
    except FieldDoesNotExist:
        choices = sorted(
            field.name
            for field in model._meta.get_fields()
            if field.is_relation and (field.one_to_many or field.many_to_many)
        )
        raise ImproperlyConfigured(
            f"{where} names '{name}', which is not a relation of "
            f"{model.__name__}. It takes the name a relation is reached "
            f"by from {model.__name__}: {', '.join(choices) or 'none'}."
        ) from None

    if not (field.is_relation and (field.one_to_many or field.many_to_many)):
        raise ImproperlyConfigured(
            f"{where} names '{name}', which holds one record, not rows: "
            f"an outline unfolds a record into several."
        )

    if field.auto_created:
        # A reverse relation: the field on the other side points here.
        back = field.field.name
    else:
        # A many-to-many declared on this model.
        back = field.related_query_name()

    return field.related_model, back


@dataclasses.dataclass
class OutlineLevel:
    """One level, resolved: its model and the way back to its parent."""

    index: int
    #: The relation reaching it; "" for the top.
    name: str
    model: Any
    #: The lookup from this level's records to their parent's key.
    back: str
    declared: Level | None
    #: The level above, by its number; None for the top.
    parent: int | None = None
    #: The levels its records unfold into, by their numbers, in order.
    children: list[int] = dataclasses.field(default_factory=list)
    #: How far below the top: 0 for the top.
    depth: int = 0

    def is_foreign_key(self) -> bool:
        """Whether each record has one parent, by a field of its own:
        it can then be added with its parent filled in."""
        try:
            field = self.model._meta.get_field(self.back)
        except FieldDoesNotExist:
            return False

        return bool(field.many_to_one and not field.auto_created)


def check(resource: Any) -> Any:
    """Resolve the declaration against the models, at registration.

    The resources of the levels may be registered after this one: they
    are found when the outline is first drawn.
    """
    where = f"{type(resource).__name__}.outline"
    resolved = resolve(
        resource.model, getattr(resource, "outline", None), where
    )

    if resolved is None:
        return None

    outline, levels = resolved

    return BoundOutline(
        outline=outline, resource=resource, levels=levels, where=where
    )


def resolve(
    model: Any, value: Any, where: str, top_back: str = ""
) -> tuple[Outline, list[OutlineLevel]] | None:
    """The outline ``value`` declares from ``model``, its levels
    resolved; None when it declares none.

    ``top_back`` is the field of the top level's records pointing at a
    record they all belong to (a related table's): its column is left
    out, saying the same thing on every row.
    """
    outline = as_outline(value, where.rpartition(".")[0] or where)

    if outline is None:
        return None

    tree = tree_of(outline, where)

    if not tree:
        raise ImproperlyConfigured(
            f"{where} names no level: give it the relations to unfold, "
            f"Outline('equipment', 'maintenances')."
        )

    if not 1 <= outline.page_size <= MAX_LIMIT:
        raise ImproperlyConfigured(
            f"{where}: page_size must be between 1 and {MAX_LIMIT}."
        )

    if outline.max_columns < 1:
        raise ImproperlyConfigured(f"{where}: max_columns must be 1 or more.")

    levels = [
        OutlineLevel(
            index=0, name="", model=model, back=top_back, declared=None
        )
    ]

    def walk(above: OutlineLevel, children: Sequence[Level]) -> None:
        seen = set()

        for declared in children:
            if declared.name in seen:
                raise ImproperlyConfigured(
                    f"{where} unfolds {above.model.__name__} into "
                    f"'{declared.name}' twice."
                )

            seen.add(declared.name)

            if above.depth + 1 > MAX_LEVELS:
                raise ImproperlyConfigured(
                    f"{where} goes more than {MAX_LEVELS} levels below the "
                    f"top, at '{declared.name}'; {MAX_LEVELS} at most."
                )

            if len(levels) > MAX_RELATIONS:
                raise ImproperlyConfigured(
                    f"{where} unfolds into more than {MAX_RELATIONS} "
                    f"relations; {MAX_RELATIONS} at most."
                )

            related, back = relation_of(above.model, declared.name, where)
            level = OutlineLevel(
                index=len(levels),
                name=declared.name,
                model=related,
                back=back,
                declared=declared,
                parent=above.index,
                depth=above.depth + 1,
            )
            levels.append(level)
            above.children.append(level.index)
            walk(level, declared.children)

    walk(levels[0], tree)

    for level in levels:
        columns = (
            outline.columns
            if level.declared is None
            else level.declared.columns
        )

        if columns is not None and (
            isinstance(columns, str)
            or not all(isinstance(name, str) for name in columns)
        ):
            raise ImproperlyConfigured(
                f"{where}: the columns of '{level.name or 'the top'}' are "
                f"column names, in a tuple."
            )

    for level in levels:
        color = (
            outline.color if level.declared is None else level.declared.color
        )

        if color in (None, False) or clean_color(color):
            continue

        raise ImproperlyConfigured(
            f"{where}: the colour of '{level.name or 'the top'}' is "
            f"{color!r}, which is not a CSS colour ('#2563eb', 'teal')."
        )

    for level in levels[1:]:
        position = level.declared.position if level.declared else None

        if position in (None, False):
            continue

        if not level.is_foreign_key():
            raise ImproperlyConfigured(
                f"{where}: '{level.name}' is not reached by a foreign key: "
                f"its records have no order of their own among a parent's."
            )

        if not is_position_field(level.model, position):
            raise ImproperlyConfigured(
                f"{where}: the position of '{level.name}' is {position!r}, "
                f"which is not an integer field of {level.model.__name__}."
            )

    return outline, levels


def is_text_field(model: Any, name: Any) -> bool:
    try:
        field = model._meta.get_field(name)
    except (FieldDoesNotExist, TypeError):
        return False

    return isinstance(field, models.TextField)


def is_position_field(model: Any, name: Any) -> bool:
    """Whether ``name`` is a field a record's place can be written in."""
    if not isinstance(name, str) or "__" in name:
        return False

    try:
        field = model._meta.get_field(name)
    except FieldDoesNotExist:
        return False

    return bool(
        isinstance(field, models.IntegerField)
        and field.concrete
        and field.editable
        and not field.primary_key
        and not isinstance(field, models.AutoField)
    )


def tail(
    outline: Outline, levels: list[OutlineLevel], name: str | None = None
) -> Outline | None:
    """The outline below one of the top's relations (``name``, default
    the first), drawn from that relation's level: what a record's table
    of those rows unfolds into. None when the top does not unfold into
    it, or nothing is left to unfold below it."""
    first = next(
        (
            levels[index].declared
            for index in levels[0].children
            if name is None or levels[index].name == name
        ),
        None,
    )

    if first is None or not first.children:
        return None

    return Outline(
        children=first.children,
        title=outline.title,
        columns=first.columns,
        page_size=outline.page_size,
        editable=outline.editable and first.editable,
        max_columns=outline.max_columns,
        icon=outline.icon,
        color=first.color,
        colors=outline.colors,
    )


def read_number(value: Any, name: str, default: int) -> int:
    if value in (None, ""):
        return default

    try:
        number = int(value)
    except (TypeError, ValueError):
        number = -1

    if number < 0:
        raise ValidationError({name: [gettext("A whole number is expected.")]})

    return number


@dataclasses.dataclass
class BoundOutline:
    """An outline resolved against the resource of its top level."""

    outline: Outline
    resource: Any
    levels: list[OutlineLevel]
    #: The declaration, as errors name it.
    where: str = ""

    @property
    def site(self) -> Any:
        return self.resource.site

    def get_title(self) -> str:
        if self.outline.title:
            return force_str(self.outline.title)

        return gettext("Outline")

    def resource_of(self, level: OutlineLevel) -> Any:
        if level.index == 0:
            return self.resource

        resource = self.site.get_resource(level.model)

        if resource is None:
            raise ImproperlyConfigured(
                f"{self.where} unfolds into "
                f"{level.model.__name__} ('{level.name}'), which is not "
                f"registered: register it, show_in_navigation=False if "
                f"it is only reached from here."
            )

        return resource

    def get_levels(self, request: Any) -> list[OutlineLevel]:
        """The levels this reader may see: down to the first whose
        records they may not view."""
        shown: list[OutlineLevel] = []
        numbers: set[int] = set()

        for level in self.levels:
            if level.parent is not None and level.parent not in numbers:
                continue

            if not self.resource_of(level).has_view_permission(request):
                if level.index == 0:
                    break

                continue

            shown.append(level)
            numbers.add(level.index)

        return shown

    def children_shown(
        self, level: OutlineLevel, levels: list[OutlineLevel]
    ) -> list[OutlineLevel]:
        """The levels below ``level`` among ``levels``, in order."""
        by_index = {shown.index: shown for shown in levels}

        return [by_index[i] for i in level.children if i in by_index]

    def level_of(self, levels: list[OutlineLevel], value: Any) -> Any:
        """The level a parameter names, among those shown."""
        number = read_number(value, "level", 0)

        for level in levels:
            if level.index == number:
                return level

        raise NotFound(gettext("There is no such level."))

    def is_visible(self, request: Any) -> bool:
        """Something to unfold: the top and at least one level."""
        return len(self.get_levels(request)) > 1

    def is_editable(self, level: OutlineLevel) -> bool:
        """What the declaration says about writing the level."""
        return self.outline.editable and (
            level.declared is None or level.declared.editable
        )

    def opens_in_dialog(self, level: OutlineLevel) -> bool:
        """Whether the level's records open in a dialog outside edit
        mode too: what the declaration says."""
        if level.declared is None:
            return bool(self.outline.open_in_dialog)

        return bool(level.declared.open_in_dialog)

    # -- the order of a level -----------------------------------------

    def position_of(self, level: OutlineLevel) -> str | None:
        """The field keeping the level's records in order, if any."""
        if level.index == 0 or not level.is_foreign_key():
            return None

        declared = level.declared.position if level.declared else None

        if declared is False:
            return None

        if isinstance(declared, str):
            return declared

        resource = self.resource_of(level)
        back = level.back.split("__")[0]
        ordering = [
            name
            for name in (resource.ordering or level.model._meta.ordering or ())
            if isinstance(name, str) and name not in (back, f"{back}_id")
        ]

        if ordering and is_position_field(level.model, ordering[0]):
            return ordering[0]

        return None

    def may_move(self, request: Any, level: OutlineLevel) -> bool:
        """Whether this reader may drag the level's records."""
        position = self.position_of(level)

        if position is None or not self.is_editable(level):
            return False

        resource = self.resource_of(level)

        return bool(
            resource.has_change_permission(request)
            and position not in resource.get_readonly_fields(request)
            and resource.may_write_column(request, position)
        )

    # -- columns ------------------------------------------------------

    def declared_columns(self, level: OutlineLevel) -> Sequence[str] | None:
        if level.declared is None:
            return self.outline.columns

        return level.declared.columns

    def get_columns(
        self, request: Any, level: OutlineLevel
    ) -> list[dict[str, Any]]:
        """The level's columns, as its own table describes them."""
        resource = self.resource_of(level)
        table = resource.get_table_config(request, editable=False)
        known = {
            column.get("data"): column
            for column in table["columns"]
            if column.get("data")
        }
        declared = self.declared_columns(level)

        if declared is not None:
            missing = [name for name in declared if name not in known]
            hidden = set(resource.get_hidden_fields(request) or ())
            unknown = [name for name in missing if name not in hidden]

            if unknown:
                raise ImproperlyConfigured(
                    f"{self.where} shows "
                    f"'{unknown[0]}' of {level.model.__name__}, which is "
                    f"not a column of its list."
                )

            names = [name for name in declared if name in known]
        else:
            back = level.back.split("__")[0]
            names = [
                name
                for name, column in known.items()
                if column.get("visible", True) is not False and name != back
            ][: self.outline.max_columns]
            # A long text the list starts without - a comment's body -
            # is what an outline of such records is read for.
            names += [
                name
                for name, column in known.items()
                if column.get("visible", True) is False
                and is_text_field(level.model, name)
            ][:MAX_TEXT_COLUMNS]

        return [dict(known[name]) for name in names]

    def get_editing(
        self,
        request: Any,
        level: OutlineLevel,
        columns: Sequence[dict[str, Any]],
    ) -> dict[str, Any]:
        """What this reader may write in the level: its cells' schemas,
        the form its records open in, whether they are dragged."""
        resource = self.resource_of(level)
        editing: dict[str, Any] = {}
        changes = resource.has_change_permission(request)

        # Its records' form over the outline, in edit mode or - the
        # level opting in - always (Level.open_in_dialog).
        if changes and self.opens_in_dialog(level):
            editing["changeUrl"] = resource.get_change_url_template()
            editing["openInDialog"] = True

        if not self.is_editable(level):
            return editing

        if changes:
            editing["changeUrl"] = resource.get_change_url_template()

        if self.may_move(request, level):
            editing["movable"] = True

        options = resource.get_editable_options(request)
        shown = {column.get("data") for column in columns}
        described = {
            name: schema
            for name, schema in (options.get("editable") or {}).items()
            if name in shown
        }

        if described:
            editing["editable"] = described
            editing["editableUrl"] = options["editableUrl"]

            if options.get("editableQuestions"):
                editing["editableQuestions"] = True

        return editing

    def get_add_url(
        self, request: Any, level: OutlineLevel, back: str | None = None
    ) -> str:
        """A new record of the level, its parent filled in, back to
        ``back`` once saved (default: the list); ``{parent}`` stands for
        the parent's key."""
        from generic.sites.related import NEXT_PARAM

        if level.index == 0 or not level.is_foreign_key():
            return ""

        resource = self.resource_of(level)

        if not resource.has_add_permission(request):
            return ""

        url = resource.get_add_url()

        if not url:
            return ""

        query = {level.back: "__parent__"}

        if back is None:
            back = self.resource.get_list_url()

        if back:
            query[NEXT_PARAM] = back

        return f"{url}?{urlencode(query)}".replace("__parent__", PARENT_TOKEN)

    def get_title_of(self, level: OutlineLevel) -> str:
        if level.declared is not None and level.declared.title:
            return force_str(level.declared.title)

        return self.resource_of(level).get_label_plural()

    def get_colors(self) -> list[str | None]:
        """The colour of each level's rows, top first: the one declared,
        else the palette's next one for a model not seen above - a
        model reached twice keeps its colour. None for no colour."""
        if not self.outline.colors:
            return [None] * len(self.levels)

        given: dict[Any, str] = {}
        colors: list[str | None] = []

        for level in self.levels:
            declared = (
                self.outline.color
                if level.declared is None
                else level.declared.color
            )

            if declared is False:
                colors.append(None)
            elif declared is not None:
                colors.append(clean_color(declared))
            else:
                if level.model not in given:
                    given[level.model] = PALETTE[len(given) % len(PALETTE)]

                colors.append(given[level.model])

        return colors

    # -- the browser's configuration ----------------------------------

    def get_url(self) -> str:
        return self.resource._reverse(self.resource.api_url_name("outline"))

    def get_move_url(self) -> str:
        return self.resource._reverse(
            self.resource.api_url_name("outline-move")
        )

    def get_config(
        self, request: Any, back: str | None = None
    ) -> dict[str, Any] | None:
        """What the list page needs to draw the outline, or None when
        there is nothing for this reader to unfold. ``back``: where an
        *Add* returns, default the list."""
        levels = self.get_levels(request)

        if len(levels) < 2:
            return None

        described = []
        topics = []
        colors = self.get_colors()

        for level in levels:
            resource = self.resource_of(level)
            columns = self.get_columns(request, level)
            entry = {
                # The level's number, the one the endpoint is asked
                # with; the level above and those below, by theirs.
                "index": level.index,
                "parent": level.parent,
                "children": [
                    child.index for child in self.children_shown(level, levels)
                ],
                "name": level.name,
                "resource": resource.label_lower,
                "title": self.get_title_of(level),
                "label": resource.get_label(),
                "columns": columns,
                "addUrl": self.get_add_url(request, level, back),
                # The add form over the outline, its parent read again
                # once saved (ModelResource.add_in_dialog).
                "addInDialog": resource.adds_in_dialog(),
                "rowKey": "_pk",
                "color": colors[level.index],
            }
            entry.update(self.get_editing(request, level, columns))
            described.append(entry)

            if resource.realtime and resource.topic_name not in topics:
                topics.append(resource.topic_name)

        return {
            "url": self.get_url(),
            "moveUrl": self.get_move_url(),
            "title": self.get_title(),
            "icon": self.outline.icon,
            "pageSize": self.outline.page_size,
            "levels": described,
            "topics": topics,
        }

    # -- the endpoint -------------------------------------------------

    def count_of(self, request: Any, level: OutlineLevel) -> Any:
        """How many records of ``level`` each record above has, as an
        annotation of the level above."""
        resource = self.resource_of(level)
        counted = (
            resource.get_queryset(request)
            .filter(**{level.back: OuterRef("pk")})
            .order_by()
            .values(level.back)
            .annotate(total=Count("pk", distinct=True))
            .values("total")[:1]
        )

        return Coalesce(Subquery(counted), 0)

    def get_ordering(self, request: Any, level: OutlineLevel) -> list[str]:
        position = self.position_of(level)

        if position is not None:
            return [position, "pk"]

        resource = self.resource_of(level)
        ordering = resource.get_ordering(request) or (
            level.model._meta.ordering
        )

        return [*(ordering or ()), "pk"]

    def find_parent(
        self, request: Any, level: OutlineLevel, value: Any
    ) -> Any:
        """The record of ``level`` a parameter names, if the reader may
        see it."""
        if value in (None, ""):
            raise ValidationError(
                {"parent": [gettext("Name the record to unfold.")]}
            )

        resource = self.resource_of(level)

        try:
            return resource.get_queryset(request).get(pk=value)
        except (
            level.model.DoesNotExist,
            ValueError,
            TypeError,
            DjangoValidationError,
        ):
            raise NotFound(gettext("There is no such record.")) from None

    def answer(
        self,
        request: Any,
        params: Any,
        top: Any,
        context: dict[str, Any],
    ) -> dict[str, Any]:
        """One page of one level: the top's rows (``top``, the table's
        rows, filtered and ordered), or a record's children.

        ``level`` is the level's number (0: the top); ``parent`` the key
        of the record unfolded, from the level above; ``offset``,
        ``limit``. ``parents`` in place of ``parent``: several records
        unfolded at once (``answer_many``).
        """
        from generic.sites.summary import record_url

        levels = self.get_levels(request)
        level = self.level_of(levels, params.get("level"))
        number = level.index
        offset = read_number(params.get("offset"), "offset", 0)
        limit = read_number(
            params.get("limit"), "limit", self.outline.page_size
        )
        limit = max(1, min(limit, MAX_LIMIT))
        resource = self.resource_of(level)

        if number > 0 and params.get("parents") not in (None, ""):
            return self.answer_many(
                request, levels, level, params.get("parents"), limit, context
            )

        if number == 0:
            rows = self.with_counts(request, top, level, levels)
        else:
            parent = self.find_parent(
                request, self.levels[level.parent], params.get("parent")
            )
            rows = self.children_of(request, levels, level, parent)

        total = rows.count()

        return {
            "level": number,
            "total": total,
            "offset": offset,
            "limit": limit,
            "items": self.items_of(
                request,
                resource,
                rows[offset : offset + limit],
                context,
                record_url,
                len(self.children_shown(level, levels)),
            ),
        }

    def with_counts(
        self,
        request: Any,
        rows: Any,
        level: OutlineLevel,
        levels: list[OutlineLevel],
    ) -> Any:
        """``rows``, records of ``level``, each with how many records it
        holds of each level below: one annotation a relation."""
        below = self.children_shown(level, levels)

        if len(below) == 1:
            return rows.annotate(
                **{CHILDREN: self.count_of(request, below[0])}
            )

        return rows.annotate(
            **{
                f"{CHILDREN}_{place}": self.count_of(request, child)
                for place, child in enumerate(below)
            }
        )

    def children_of(
        self,
        request: Any,
        levels: list[OutlineLevel],
        level: OutlineLevel,
        parent: Any,
    ) -> Any:
        """The records of ``level`` below ``parent``, in their order,
        each with how many it holds of the levels below."""
        rows = (
            self.resource_of(level)
            .get_list_queryset(request)
            .filter(**{level.back: parent.pk})
            .order_by(*self.get_ordering(request, level))
        )

        return self.with_counts(request, rows, level, levels)

    def items_of(
        self,
        request: Any,
        resource: Any,
        rows: Any,
        context: dict[str, Any],
        record_url: Any,
        relations: int = 1,
    ) -> list[dict[str, Any]]:
        """Each record's key, page, row and how many records it holds
        below - ``counts`` too, one a relation in order, when it unfolds
        into several (``relations``)."""
        page = list(rows)
        serializer = resource.get_rows_serializer_class(request)(
            page, many=True, context=context
        )
        items = []

        for obj, data in zip(page, serializer.data):
            item = {
                "id": force_str(obj.pk),
                "url": record_url(self.site, request, obj),
                "children": getattr(obj, CHILDREN, 0) or 0,
                "row": data,
            }

            if relations > 1:
                counts = [
                    getattr(obj, f"{CHILDREN}_{place}", 0) or 0
                    for place in range(relations)
                ]
                item["children"] = sum(counts)
                item["counts"] = counts

            items.append(item)

        return items

    def answer_many(
        self,
        request: Any,
        levels: list[OutlineLevel],
        level: OutlineLevel,
        value: Any,
        limit: int,
        context: dict[str, Any],
    ) -> dict[str, Any]:
        """The first page below each of several records of the level
        above (``parents``, their keys separated by commas, at most
        ``MAX_PARENTS``): a level unfolded at once, in one request.

        A key this reader may not see, or that names nothing, is left
        out of the answer rather than refused: the others still come.
        """
        from generic.sites.summary import record_url

        keys = [key.strip() for key in str(value).split(",") if key.strip()]

        if len(keys) > MAX_PARENTS:
            raise ValidationError(
                {
                    "parents": [
                        gettext("At most %(count)d records at once.")
                        % {"count": MAX_PARENTS}
                    ]
                }
            )

        above = self.levels[level.parent or 0]
        found = {}

        for key in dict.fromkeys(keys):
            try:
                found[key] = self.find_parent(request, above, key)
            except NotFound:
                continue

        resource = self.resource_of(level)
        relations = len(self.children_shown(level, levels))
        groups = []

        for key, parent in found.items():
            rows = self.children_of(request, levels, level, parent)
            groups.append(
                {
                    "parent": key,
                    "total": rows.count(),
                    "offset": 0,
                    "items": self.items_of(
                        request,
                        resource,
                        rows[:limit],
                        context,
                        record_url,
                        relations,
                    ),
                }
            )

        return {"level": level.index, "limit": limit, "groups": groups}

    def move(self, request: Any, data: Any) -> dict[str, Any]:
        """Put one record of a level before another of the same parent
        (``before``), after one (``after``), or last (neither):
        ``{level, parent, id, before | after}``.

        The parent's records this reader may see keep the positions
        they had between them, given out again in the new order; only
        the ones whose place changed are written, each one saved -
        history and live updates follow - and each one asked for.
        """
        levels = self.get_levels(request)
        level = self.level_of(levels, data.get("level"))
        number = level.index

        if number == 0:
            raise NotFound(gettext("There is no such level."))

        if not self.may_move(request, level):
            raise PermissionDenied(
                gettext("These records are not put in order here.")
            )

        position = self.position_of(level) or ""
        resource = self.resource_of(level)
        parent = self.find_parent(
            request, self.levels[level.parent or 0], data.get("parent")
        )
        siblings = list(
            resource.get_queryset(request)
            .filter(**{level.back: parent.pk})
            .order_by(*self.get_ordering(request, level))
        )
        keys = [force_str(obj.pk) for obj in siblings]
        moved = force_str(data.get("id", ""))

        if moved not in keys:
            raise NotFound(gettext("There is no such record."))

        record = siblings.pop(keys.index(moved))
        keys.remove(moved)
        place = len(siblings)

        for name, shift in (("before", 0), ("after", 1)):
            other = data.get(name)

            if other in (None, ""):
                continue

            other = force_str(other)

            if other not in keys:
                raise ValidationError(
                    {name: [gettext("Name another record of this level.")]}
                )

            place = keys.index(other) + shift
            break

        siblings.insert(place, record)

        places = sorted(getattr(obj, position) or 0 for obj in siblings)

        # Every record somewhere else: the order is given anew.
        if len(set(places)) < len(places):
            places = list(range(1, len(siblings) + 1))

        changed = [
            (obj, place)
            for obj, place in zip(siblings, places)
            if getattr(obj, position) != place
        ]

        for obj, _place in changed:
            if not (
                resource.has_change_permission(request, obj)
                and resource.may_write_column(request, position, obj)
            ):
                raise PermissionDenied

        if changed:
            with transaction.atomic():
                # Out of the way first: a position may be unique among a
                # parent's records, and two of them would meet midway.
                top = (
                    level.model._default_manager.aggregate(
                        highest=Max(position)
                    )["highest"]
                    or 0
                )
                for offset, (obj, _place) in enumerate(changed, start=1):
                    level.model._default_manager.filter(pk=obj.pk).update(
                        **{position: top + offset}
                    )

                for obj, place in changed:
                    setattr(obj, position, place)
                    obj.save(update_fields=[position])

        return {
            "level": number,
            "moved": len(changed),
            "order": [force_str(obj.pk) for obj in siblings],
        }

    def models(self) -> list[Any]:
        """The models below the top, in order."""
        return [level.model for level in self.levels[1:]]


__all__ = ["Level", "Outline", "as_outline", "check", "resolve", "tail"]
