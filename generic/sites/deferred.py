"""Deferred messages: a page drawn at once, a message filled in after.

Some things a page should say cost time to work out - a stock check
across suppliers, a consistency check over thousands of rows, a figure
from a slow service. The page should not wait for them. A deferred
message is declared as a method; the page is drawn with a placeholder
where it goes, the browser asks for it once the page is there, and what
the method returned replaces the placeholder::

    from generic.sites import ModelResource, deferred_message
    from generic.reports import Report

    class TicketResource(ModelResource):

        # On each ticket's summary page.
        @deferred_message(_("Checking the stock..."))
        def stock(self, request, ticket):
            report = Report(title=_("Stock check"))
            ...
            return report

        # On the list page.
        @deferred_message(_("Counting..."), detail=False)
        def backlog(self, request):
            return (_("12 tickets are late."), "warning")

        # Only when asked: a button in its place, pressed to work it out.
        @deferred_message(
            _("Compare with last year's figures."),
            trigger="click",
            button=_("Compare"),
        )
        def compare(self, request, ticket):
            ...

        # Only where it applies, and only for whom.
        @deferred_message(
            _("Looking for duplicates..."),
            on=("summary", "change"),
            when=lambda request, ticket: ticket.status == "open",
            permission="change",
        )
        def duplicates(self, request, ticket):
            ...
            return None      # nothing to say: the placeholder goes

A method returns a sentence (a success), ``(sentence, level)``, a
:class:`generic.reports.Report`, a dict ``{"message", "level"}``, or
``None`` for no message at all.

``on`` names where it shows: ``summary`` (a record's summary page, the
default for a record's message), ``change`` (its form), ``list`` (the
list page, the default for a resource's message), or the name of one of
the resource's own pages (:mod:`generic.sites.pages`). Each is answered
by the resource's endpoint - ``<pk>/messages/<name>/`` and
``messages/<name>/`` - with the resource's permissions and queryset.

``background=True`` is for work longer than a request: it runs as an
operation (:mod:`generic.tasks.operations`), in a worker or a thread,
and the page is told by the ``operation.finished`` event - the same
message, once it is ready.

Views of the project's own get the same with
:class:`generic.views.deferred.DeferredMessagesMixin`; every page
extending ``generic/base.html`` draws the placeholders under its title.
"""

from __future__ import annotations

import dataclasses
import logging
import re
from typing import Any, Callable, Sequence

from django.core.exceptions import ImproperlyConfigured, PermissionDenied
from django.http import Http404
from django.utils.encoding import force_str
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _

from generic.reports import LEVELS, Report

logger = logging.getLogger(__name__)

#: A message's name is a piece of its address.
NAME_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]*$")

#: Where a record's message may show, besides a record's own page.
RECORD_PLACES = frozenset({"summary", "change"})

#: Where a resource's message may show, besides a resource's own page.
RESOURCE_PLACES = frozenset({"list"})

#: When the browser asks for a message: as soon as the page is drawn,
#: or when its button is pressed.
TRIGGERS = ("load", "click")

#: The operation a background message runs as.
TASK = "generic.deferred_message"


@dataclasses.dataclass(frozen=True)
class DeferredMessage:
    """One message a page fills in after it is drawn."""

    #: A piece of the address: lower case, digits, dashes.
    name: str
    #: What the placeholder says while the message is worked out.
    placeholder: Any = ""
    #: A record's message (``method(request, obj)``) rather than the
    #: resource's (``method(request)``). On a view: ignored.
    detail: bool = True
    #: Where it shows: ``summary``, ``change``, ``list``, or the name of
    #: one of the resource's pages. Empty: ``summary`` for a record's,
    #: ``list`` for the resource's.
    on: Sequence[str] = ()
    #: Whether it shows on this request: ``callable(request, obj)`` on a
    #: resource (``callable(request)`` for the resource's), or the name
    #: of a method taking the same; on a view, ``callable(view)`` or the
    #: name of a view method taking nothing. False: no placeholder, and
    #: nothing worked out.
    when: Any = None
    #: Needed besides the resource's view permission: ``"change"`` (or
    #: ``view``, ``add``, ``delete``), a permission string, several, or
    #: ``callable(user)``.
    permission: Any = None
    #: Work longer than a request: run as an operation, the page told by
    #: the ``operation.finished`` event.
    background: bool = False
    #: ``"load"``: asked for as soon as the page is drawn. ``"click"``:
    #: a button in its place, asked for when it is pressed - work
    #: nobody should pay for unless they want it.
    trigger: str = "load"
    #: The button's label, ``trigger="click"``: the placeholder's
    #: words otherwise.
    button: Any = ""
    #: The method answering it.
    method: str | None = None

    def get_placeholder(self) -> str:
        return force_str(self.placeholder or _("Working..."))

    def get_button(self) -> str:
        return force_str(self.button or _("Show"))

    def as_placeholder(self, url: str) -> dict[str, Any]:
        """What a page draws: ``{"name", "url", "placeholder",
        "trigger", "button"}``."""
        return {
            "name": self.name,
            "url": url,
            "placeholder": self.get_placeholder(),
            "trigger": self.trigger,
            "button": self.get_button() if self.trigger == "click" else "",
        }

    def places(self) -> tuple[str, ...]:
        if self.on:
            return tuple(self.on)

        return ("summary",) if self.detail else ("list",)


def deferred_message(
    placeholder: Any = None,
    *,
    name: str | None = None,
    detail: bool = True,
    on: Sequence[str] | str = (),
    when: Any = None,
    permission: Any = None,
    background: bool = False,
    trigger: str = "load",
    button: Any = "",
) -> Any:
    """Make a method a message its page fills in once it is drawn - or
    once its button is pressed, ``trigger="click"`` (``button`` its
    label; the placeholder says what pressing it does).

    On a resource, ``(self, request, obj)`` - ``(self, request)`` with
    ``detail=False``; on a view using
    :class:`generic.views.deferred.DeferredMessagesMixin`, ``(self)``.
    Written bare, ``@deferred_message``, the placeholder says
    *Working...*.
    """
    function = None

    if callable(placeholder) and not isinstance(placeholder, str):
        # @deferred_message without parentheses.
        function, placeholder = placeholder, None

    def decorate(func: Callable[..., Any]) -> Callable[..., Any]:
        func.generic_deferred_message = (  # type: ignore[attr-defined]
            DeferredMessage(
                name=name or func.__name__.replace("_", "-"),
                placeholder=placeholder or "",
                detail=detail,
                on=(on,) if isinstance(on, str) else tuple(on),
                when=when,
                permission=permission,
                background=background,
                trigger=trigger,
                button=button,
                method=func.__name__,
            )
        )

        return func

    return decorate if function is None else decorate(function)


def declarations_of(klass: type) -> dict[str, DeferredMessage]:
    """Every ``@deferred_message`` of a class, by name, in the order
    they are written; a subclass's replacing its parent's, and a method
    redefined without the decorator no longer one."""
    by_method: dict[str, DeferredMessage] = {}

    for owner in reversed(klass.__mro__):
        for attribute, value in vars(owner).items():
            declared = getattr(value, "generic_deferred_message", None)

            if isinstance(declared, DeferredMessage):
                by_method[attribute] = declared
            elif attribute in by_method:
                del by_method[attribute]

    return {declared.name: declared for declared in by_method.values()}


def check_names(owner: str, declarations: Sequence[DeferredMessage]) -> None:
    seen: set[str] = set()

    for declared in declarations:
        where = f"{owner}: the deferred message {declared.name!r}"

        if not NAME_PATTERN.match(declared.name):
            raise ImproperlyConfigured(
                f"{where} must be named with lower case letters, digits "
                f"and dashes."
            )

        if declared.name in seen:
            raise ImproperlyConfigured(f"{where} is declared twice.")

        if declared.trigger not in TRIGGERS:
            raise ImproperlyConfigured(
                f"{where} is triggered on {declared.trigger!r}: "
                f"{' or '.join(map(repr, TRIGGERS))}."
            )

        seen.add(declared.name)


# ---------------------------------------------------------------------
# What a method returned, as the page reads it
# ---------------------------------------------------------------------


def to_payload(result: Any) -> dict[str, Any]:
    """``{"message", "level", "report", "counts"}``, or ``{"empty":
    true}`` when there is nothing to say."""
    if result is None:
        return {"empty": True}

    if isinstance(result, Report):
        return result.as_client()

    if isinstance(result, dict):
        if result.get("empty"):
            return {"empty": True}

        report = result.get("report")

        if isinstance(report, Report):
            answer = report.as_client(result.get("message", ""))

            if result.get("level"):
                answer["level"] = check(result["level"])

            return answer

        return {
            "message": force_str(result.get("message", "")),
            "level": check(result.get("level") or "info"),
            "report": [],
            "counts": {},
        }

    if isinstance(result, tuple):
        message, level = result
    else:
        message, level = result, "success"

    return {
        "message": force_str(message),
        "level": check(level),
        "report": [],
        "counts": {},
    }


def check(level: Any) -> str:
    if level not in LEVELS:
        raise ValueError(
            f"A deferred message's level is one of {', '.join(LEVELS)}, "
            f"not {level!r}."
        )

    return str(level)


def failed() -> dict[str, Any]:
    """What the page says when the method raised: the log has the rest."""
    return {
        "message": gettext("This message could not be worked out."),
        "level": "error",
        "report": [],
        "counts": {},
    }


def compute(label: str, call: Callable[[], Any]) -> dict[str, Any]:
    try:
        return to_payload(call())
    except (Http404, PermissionDenied):
        raise
    except Exception:  # noqa: BLE001 - the page says so, the log has it
        logger.exception("The deferred message %s failed", label)

        return failed()


# ---------------------------------------------------------------------
# On the resource
# ---------------------------------------------------------------------


class DeferredMessagesMixin:
    """What a resource knows of its deferred messages. Mixed into
    ``ModelResource``."""

    def get_deferred_message_declarations(
        self,
    ) -> dict[str, DeferredMessage]:
        cached = self.__dict__.get("_deferred_message_declarations")

        if cached is None:
            cached = declarations_of(type(self))
            self.__dict__["_deferred_message_declarations"] = cached

        return cached

    def check_deferred_messages(self) -> None:
        """Refuse a declaration that could not work, at registration."""
        owner = type(self).__name__
        declarations = list(self.get_deferred_message_declarations().values())
        check_names(owner, declarations)
        pages = {
            declared.name: declared.detail
            for declared in self.get_page_declarations()  # type: ignore
        }

        for declared in declarations:
            where = f"{owner}: the deferred message {declared.name!r}"

            if not callable(getattr(self, declared.method or "", None)):
                raise ImproperlyConfigured(
                    f"{where} names the method {declared.method!r}, which "
                    f"the resource does not have."
                )

            if isinstance(declared.when, str) and not callable(
                getattr(self, declared.when, None)
            ):
                raise ImproperlyConfigured(
                    f"{where} is shown when {declared.when!r} says so: "
                    f"the resource has no such method."
                )

            own = RECORD_PLACES if declared.detail else RESOURCE_PLACES

            for place in declared.places():
                if place in own:
                    continue

                if pages.get(place) is declared.detail:
                    continue

                kind = "a record's" if declared.detail else "the resource's"
                allowed = sorted(own) + sorted(
                    name
                    for name, detail in pages.items()
                    if detail is declared.detail
                )

                raise ImproperlyConfigured(
                    f"{where} is {kind} message: it may show on "
                    f"{', '.join(allowed)}, not on {place!r}."
                )

    def get_deferred_message(self, name: str) -> DeferredMessage | None:
        return self.get_deferred_message_declarations().get(name)

    # -- who sees what ------------------------------------------------

    def has_deferred_message_permission(
        self,
        request: Any,
        declared: DeferredMessage,
        obj: Any = None,
    ) -> bool:
        """The resource's view permission (of ``obj``), then the
        message's own."""
        user = getattr(request, "user", None)

        if user is None or not user.is_authenticated:
            return False

        if not self.has_view_permission(request, obj):  # type: ignore
            return False

        required = declared.permission

        if required is None:
            return True

        if callable(required):
            return bool(required(user))

        names = [required] if isinstance(required, str) else list(required)

        return all(
            self.has_named_permission(request, name, obj)  # type: ignore
            for name in names
        )

    def deferred_message_shown(
        self,
        request: Any,
        declared: DeferredMessage,
        obj: Any = None,
    ) -> bool:
        """``when``, asked."""
        when = declared.when

        if when is None:
            return True

        if isinstance(when, str):
            when = getattr(self, when)

        arguments = (obj,) if declared.detail else ()

        return bool(when(request, *arguments))

    def get_deferred_messages(
        self,
        request: Any,
        place: str,
        obj: Any = None,
    ) -> list[DeferredMessage]:
        """The messages this reader is shown at ``place`` - ``summary``,
        ``change``, ``list`` or a page's name - of ``obj`` for a record's.

        Asked for the placeholders and again for each message asked
        for: one left out is answered as no message. Override to choose
        per request; keep ``super()``.
        """
        detail = obj is not None

        return [
            declared
            for declared in self.get_deferred_message_declarations().values()
            if declared.detail == detail
            and place in declared.places()
            and self.has_deferred_message_permission(request, declared, obj)
            and self.deferred_message_shown(request, declared, obj)
        ]

    def get_deferred_message_url(self, name: str, obj: Any = None) -> str:
        if obj is None:
            return self._reverse(  # type: ignore[attr-defined]
                self.api_url_name("message"),  # type: ignore
                message=name,
            )

        return self._reverse(  # type: ignore[attr-defined]
            self.api_url_name("record-message"),  # type: ignore
            pk=obj.pk,
            message=name,
        )

    def get_deferred_placeholders(
        self,
        request: Any,
        place: str,
        obj: Any = None,
    ) -> list[dict[str, Any]]:
        """What a page draws: ``[{"name", "url", "placeholder",
        "trigger", "button"}]``."""
        placeholders = []

        for declared in self.get_deferred_messages(request, place, obj):
            url = self.get_deferred_message_url(declared.name, obj)

            if url:
                placeholders.append(declared.as_placeholder(url))

        return placeholders

    # -- the answer ---------------------------------------------------

    def answer_deferred_message(
        self,
        request: Any,
        name: str,
        obj: Any = None,
    ) -> tuple[dict[str, Any], int]:
        """The endpoint's answer: the message and its status - ``202``
        and the operation while a background one is worked out."""
        declared = self.get_deferred_message(name)

        if declared is None or declared.detail != (obj is not None):
            raise Http404

        if not self.has_deferred_message_permission(request, declared, obj):
            raise PermissionDenied

        shown = [
            item.name
            for place in declared.places()
            for item in self.get_deferred_messages(request, place, obj)
        ]

        if name not in shown:
            return {"empty": True}, 200

        if declared.background:
            return start(request, declared)

        method = getattr(self, declared.method)  # type: ignore[arg-type]
        arguments = (obj,) if declared.detail else ()
        label = f"{type(self).__name__}.{declared.method}"

        return compute(label, lambda: method(request, *arguments)), 200


# ---------------------------------------------------------------------
# In the background
# ---------------------------------------------------------------------


def start(request: Any, declared: DeferredMessage) -> tuple[dict, int]:
    """Start the message as an operation, for the address it was asked
    at: the worker finds the resource, or the view, from it again."""
    from generic.tasks.operations import start_operation

    run = start_operation(
        TASK,
        request,
        background=True,
        path=request.path,
        query=request.GET.urlencode(),
        name=declared.name,
    )

    return run_payload(run, declared.get_placeholder())


def run_payload(run: Any, placeholder: str = "") -> tuple[dict, int]:
    """A run, as the page reads it: the message once it is done, the
    placeholder and the operation while it is not."""
    if run.is_finished:
        for result in run.results or ():
            if isinstance(result, dict) and "deferred" in result:
                return result["deferred"], 200

        return failed(), 200

    return {
        "message": placeholder,
        "level": "info",
        "pending": True,
        "operation": run.as_client(),
    }, 202


def request_for(run: Any, path: str, query: str) -> Any:
    """A request standing for the one that started the run: its
    address, its query and its user - what a message method reads."""
    from django.conf import settings
    from django.http import HttpRequest, QueryDict

    request = HttpRequest()
    request.method = "GET"
    request.path = request.path_info = path
    request.GET = QueryDict(query)
    request.META = {
        "SERVER_NAME": (settings.ALLOWED_HOSTS or ["localhost"])[0].lstrip(".")
        or "localhost",
        "SERVER_PORT": "80",
        "QUERY_STRING": query,
    }
    request.user = run.triggered_by

    return request


def run_in_background(run: Any, path: str, query: str, name: str) -> Any:
    """The operation: find what the address answered, ask it again."""
    from django.urls import resolve

    request = request_for(run, path, query)
    match = resolve(path)
    callback = match.func
    resource = getattr(getattr(callback, "cls", None), "resource", None)

    if resource is not None:
        payload = background_resource(resource, request, match, name)
    else:
        view_class = getattr(callback, "view_class", None)

        if view_class is None:
            raise ImproperlyConfigured(
                f"{path} answers no deferred message: neither a "
                f"resource's endpoint nor a class-based view."
            )

        from generic.views.deferred import background_view

        payload = background_view(callback, request, match, name)

    run.tree = list(payload.get("report") or [])

    return {
        "summary": payload.get("message", ""),
        "results": [{"deferred": payload}],
    }


def background_resource(
    resource: Any, request: Any, match: Any, name: str
) -> dict[str, Any]:
    declared = resource.get_deferred_message(name)

    if declared is None:
        raise Http404

    arguments: tuple[Any, ...] = ()

    if declared.detail:
        arguments = (
            resource.get_queryset(request).get(pk=match.kwargs["pk"]),
        )

    method = getattr(resource, declared.method)

    return compute(
        f"{type(resource).__name__}.{declared.method}",
        lambda: method(request, *arguments),
    )


def register_task() -> None:
    """Declare the operation, once (``GenericConfig.ready()``)."""
    from generic.tasks import operation
    from generic.tasks.registry import registry

    if registry.get(TASK) is not None:
        return

    operation(
        run_in_background,
        name=TASK,
        label=_("Deferred message"),  # type: ignore[arg-type]
        description=_(  # type: ignore[arg-type]
            "A message a page fills in once it is ready, worked out in "
            "the background."
        ),
        icon="hourglass_top",
        # The page that asked is told by the operation.finished event;
        # a notification as well would say it twice.
        report=("page",),
    )


__all__ = [
    "DeferredMessage",
    "DeferredMessagesMixin",
    "deferred_message",
    "to_payload",
]
