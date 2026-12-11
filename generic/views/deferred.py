"""Deferred messages on a view of the project's own.

A resource declares its messages on itself (:mod:`generic.sites.deferred`);
a view the project writes - a ``ResourcePageView``, a form page, any
class-based view drawing ``generic/base.html`` - declares them as its
own methods::

    from generic.sites import deferred_message
    from generic.views.deferred import DeferredMessagesMixin

    class PlanningView(LoginRequiredMixin, DeferredMessagesMixin,
                       TemplateView):
        template_name = "myapp/planning.html"      # extends generic/base.html

        @deferred_message(_("Checking the load..."))
        def load(self):
            return (_("Two teams are over 100%."), "warning")

        @deferred_message(_("Recomputing..."), background=True,
                          when=lambda view: view.request.user.is_staff)
        def totals(self):
            return Report(...)

        @deferred_message(_("Check the bookings against the calendar."),
                          trigger="click", button=_("Check"))
        def check(self):
            ...

The page is drawn as always, its placeholders under its title; the
browser asks the same address with ``?_deferred=<name>``. That request
goes through the view's own ``dispatch`` - sign-in, permissions, the
record's lookup - and then the method answers instead of ``get()``.
``self.object`` is set first when the view has one (``get_object()``,
or the record of a record's page). A method takes only ``self``.

``ResourcePageView`` has it already: a page of a resource may declare
messages of its own as well as show the resource's (``on=`` its name).
"""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ImproperlyConfigured
from django.http import Http404, HttpRequest, JsonResponse
from django.views import View

from generic.sites.deferred import (
    DeferredMessage,
    check_names,
    compute,
    declarations_of,
    start,
)

#: The query parameter naming the message asked for.
PARAM = "_deferred"


class DeferredMessagesMixin:
    """Serves the view's ``@deferred_message`` methods at its address.

    Before the Django view class, after the access mixins:
    ``class MyView(LoginRequiredMixin, DeferredMessagesMixin,
    DetailView)``. The other way round is refused at import.
    """

    request: HttpRequest
    args: tuple
    kwargs: dict

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        mro = cls.__mro__

        # After View, the mixin's setup() and get_context_data() would
        # never be reached: the page drawn, its messages never answered.
        if View in mro and mro.index(View) < mro.index(DeferredMessagesMixin):
            raise ImproperlyConfigured(
                f"{cls.__qualname__}: put DeferredMessagesMixin before the "
                f"Django view class - class {cls.__name__}"
                f"(LoginRequiredMixin, DeferredMessagesMixin, DetailView)."
            )

        declarations = declarations_of(cls)
        check_names(cls.__qualname__, list(declarations.values()))

        for declared in declarations.values():
            if isinstance(declared.when, str) and not callable(
                getattr(cls, declared.when, None)
            ):
                raise ImproperlyConfigured(
                    f"{cls.__qualname__}: the deferred message "
                    f"{declared.name!r} is shown when {declared.when!r} "
                    f"says so: the view has no such method."
                )

    @classmethod
    def deferred_declarations(cls) -> dict[str, DeferredMessage]:
        """Every ``@deferred_message`` of the view, by name."""
        cached = cls.__dict__.get("_generic_deferred_declarations")

        if cached is None:
            cached = declarations_of(cls)
            # On this class only: a subclass works out its own.
            cls._generic_deferred_declarations = cached  # type: ignore

        return cached

    def get_deferred_messages(self) -> list[DeferredMessage]:
        """The view's messages this request shows: override to choose,
        keeping ``super()``. Asked for the placeholders and for each
        message asked for (one left out is answered as no message)."""
        return [
            declared
            for declared in self.deferred_declarations().values()
            if self.deferred_shown(declared)
        ]

    def deferred_shown(self, declared: DeferredMessage) -> bool:
        when = declared.when

        if when is None:
            return True

        if isinstance(when, str):
            return bool(getattr(self, when)())

        return bool(when(self))

    def prepare_deferred_message(self) -> None:
        """What a message reads, before it runs: the view's record."""
        if getattr(self, "object", None) is None and hasattr(
            self, "get_object"
        ):
            self.object = self.get_object()

    # -- the request asking for one ------------------------------------

    def setup(self, request: HttpRequest, *args: Any, **kwargs: Any) -> None:
        super().setup(request, *args, **kwargs)  # type: ignore[misc]
        name = request.GET.get(PARAM)

        if name is not None and request.method in ("GET", "HEAD"):
            # On the instance: it wins over a get() of the view's own,
            # and dispatch - sign-in, permissions - still runs first.
            self.get = lambda request, *args, **kwargs: (
                self.deferred_response(name)
            )

    def deferred_response(self, name: str) -> JsonResponse:
        declared = self.deferred_declarations().get(name)

        if declared is None:
            raise Http404

        self.prepare_deferred_message()

        if declared not in self.get_deferred_messages():
            return JsonResponse({"empty": True})

        if declared.background:
            payload, status = start(self.request, declared)

            return JsonResponse(payload, status=status)

        label = f"{type(self).__qualname__}.{declared.method}"
        method = getattr(self, declared.method)  # type: ignore[arg-type]

        return JsonResponse(compute(label, method))

    # -- the page ------------------------------------------------------

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)  # type: ignore[misc]
        own = [
            declared.as_placeholder(self.get_deferred_url(declared.name))
            for declared in self.get_deferred_messages()
        ]
        context["deferred_messages"] = [
            *context.get("deferred_messages", ()),
            *own,
        ]

        return context

    def get_deferred_url(self, name: str) -> str:
        query = self.request.GET.copy()
        query[PARAM] = name

        return f"{self.request.path}?{query.urlencode()}"


def background_view(
    callback: Any, request: Any, match: Any, name: str
) -> dict[str, Any]:
    """A view's message, in the background: the view built again from
    its route, for the run's user, then asked."""
    view_class = callback.view_class
    view = view_class(**getattr(callback, "view_initkwargs", {}))
    view.setup(request, *match.args, **match.kwargs)
    declared = view_class.deferred_declarations().get(name)

    if declared is None:
        raise Http404

    view.prepare_deferred_message()

    return compute(
        f"{view_class.__qualname__}.{declared.method}",
        getattr(view, declared.method),
    )


__all__ = ["DeferredMessagesMixin", "PARAM"]
