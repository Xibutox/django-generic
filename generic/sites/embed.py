"""A resource's features in a view of the project's own.

A page that belongs to no resource - a team's dashboard, a report over
several models - is still built from what the resources declare: their
tables, with filters, saved views, actions, exports and live updates;
their related tables; their charts. :class:`ResourceMixin` gives any
class-based view a resource, behind its permission::

    class WorkloadPage(ResourceMixin, TemplateView):
        resource = "example.ticket"
        template_name = "myapp/workload.html"

        def get_context_data(self, **kwargs):
            context = super().get_context_data(**kwargs)
            context["tickets"] = self.resource_table("workload")
            return context

and the template tags of ``generic_ui`` draw the pieces anywhere, each
for a reader allowed to see it and nothing otherwise::

    {% generic_table "example.customer" key="workload" %}
    {% generic_related ticket "time_entries" %}
    {% generic_chart "example.ticket" "opened" %}
"""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ImproperlyConfigured
from django.http import Http404

from generic.sites.views import SiteViewMixin


def find_resource(site: Any, declared: Any) -> Any:
    """The resource ``declared`` names on ``site``: a label
    (``"app.model"``), a model, or a resource class. None when it names
    nothing registered."""
    if isinstance(declared, str):
        return site.get_resource_by_label(declared)

    if isinstance(declared, type):
        for resource in site.get_resources():
            if type(resource) is declared or resource.model is declared:
                return resource

        return None

    # Already a bound resource.
    return declared if hasattr(declared, "get_table_config") else None


def resource_table(
    request: Any, resource: Any, key: str, **options: Any
) -> dict[str, Any] | None:
    """``resource``'s table for a page of the project's own, or None
    for a reader who may not see it. ``key`` names the table on the
    page: its saved layout is its own."""
    if resource is None or not resource.has_view_permission(request):
        return None

    return resource.get_page_table_config(request, key, **options)


def related_table(
    request: Any, resource: Any, obj: Any, name: str
) -> dict[str, Any] | None:
    """The related table ``name`` of ``obj``, a record of ``resource``,
    or None for a reader who may not see the record or the rows."""
    if resource is None or not resource.has_view_permission(request, obj):
        return None

    bound = resource.get_bound_related_table(name)

    if bound is None:
        raise ImproperlyConfigured(
            f"{resource.label_lower} declares no related table '{name}'."
        )

    if not bound.get_resource().has_view_permission(request):
        return None

    return bound.get_table_config(request, obj)


class ResourceMixin(SiteViewMixin):
    """A class-based view working with one resource.

    ``resource`` is a label (``"app.model"``), a model or a resource
    class. The view asks for a signed-in reader holding the resource's
    view permission (403 otherwise) and draws in the site's frame; its
    template extends ``generic/datatable.html``, which loads the tables'
    scripts. With ``record_kwarg`` in the address (``pk`` by default),
    ``self.object`` is that record, found through the resource's own
    ``get_queryset`` - a reader never reaches one the list would not
    show (404).
    """

    resource: Any = None
    record_kwarg = "pk"
    kwargs: dict[str, Any]

    def dispatch(self, request: Any, *args: Any, **kwargs: Any) -> Any:
        if self.site is None:
            from generic.sites import site

            self.site = site

        return super().dispatch(request, *args, **kwargs)

    def get_resource(self) -> Any:
        found = self.__dict__.get("_resource")

        if found is None:
            found = find_resource(self.site, self.resource)

            if found is None:
                raise ImproperlyConfigured(
                    f"{type(self).__name__}.resource names no registered "
                    f"resource: {self.resource!r}."
                )

            self.__dict__["_resource"] = found

        return found

    def get_object(self) -> Any:
        """The record the address names, or None without one."""
        if "_object" in self.__dict__:
            return self.__dict__["_object"]

        pk = self.kwargs.get(self.record_kwarg)
        obj = None

        if pk is not None:
            resource = self.get_resource()

            try:
                obj = resource.get_queryset(self.request).get(pk=pk)
            except (resource.model.DoesNotExist, ValueError, TypeError):
                raise Http404

            if not resource.has_view_permission(self.request, obj):
                raise Http404

        self.__dict__["_object"] = obj

        return obj

    def has_permission(self) -> bool:
        return bool(self.get_resource().has_view_permission(self.request))

    def resource_table(self, key: str, **options: Any) -> Any:
        """This resource's table, with a saved layout of its own named
        ``key``: what ``{% generic_table %}`` draws."""
        return resource_table(
            self.request, self.get_resource(), key, **options
        )

    def related_table(self, name: str, obj: Any = None) -> Any:
        """The related table ``name`` of ``obj`` (default: the record
        of the address)."""
        return related_table(
            self.request,
            self.get_resource(),
            obj if obj is not None else self.get_object(),
            name,
        )

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        resource = self.get_resource()
        context.update(
            resource=resource,
            opts=resource.opts,
            object=self.get_object(),
        )

        return context
