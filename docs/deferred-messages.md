# Deferred messages

Some things a page should say cost time to work out: a stock check
across suppliers, a consistency check over thousands of rows, a figure
from a slow service. The page should not wait for them.

A **deferred message** is a method. The page is drawn at once, with a
placeholder under its title; the browser asks for the message once the
page is there, and what the method returned takes the placeholder's
place - a sentence, or a report that folds.

```python
from django.utils.translation import gettext, gettext_lazy as _

from generic.reports import Report
from generic.sites import ModelResource, deferred_message, register


@register(Ticket)
class TicketResource(ModelResource):

    # On each ticket's summary page.
    @deferred_message(_("Checking the stock..."))
    def stock(self, request, ticket):
        report = Report(title=gettext("Stock check"))

        for line in ticket.lines.all():           # the slow part
            with report.section(str(line.product)) as part:
                if line.missing():
                    part.warning(gettext("Only 3 left."), gettext("12 ordered."))
                else:
                    part.success(gettext("In stock."))

        return report

    # On the list page: a message of the resource, not of a record.
    @deferred_message(_("Checking the deadlines..."), detail=False)
    def overdue(self, request):
        count = self.get_queryset(request).filter(due_on__lt=today()).count()

        if not count:
            return None                            # nothing to say

        return (gettext("%(count)s tickets are overdue.") % {"count": count}, "warning")
```

That is all: no URL, no template, no JavaScript. Every page extending
`generic/base.html` draws its placeholders and asks for them.

## What a method returns

| Returns | The page shows |
| --- | --- |
| a sentence | the sentence, as a success |
| `(sentence, level)` | the sentence at that level: `info`, `success`, `warning`, `error` |
| a `Report` (`generic.reports`) | its title, its level (the worst of its lines), its lines and sections, folded unless something in them went wrong - the same tree as an operation's |
| `{"message", "level"}`, `{"message", "report": Report}` | the same, spelled out |
| `None` | nothing: the placeholder goes |

A method that raises is logged (`generic.logs`) and the page says *This
message could not be worked out.* - never the exception.

Once drawn, a message has a cross closing it - never while it is still
worked out. Closed, it is gone until the page is opened again.

## Where it shows

| Declared | Method | `on=` (default first) |
| --- | --- | --- |
| `@deferred_message(...)` | `(self, request, obj)` | `summary` (the record's page), `change` (its form), the name of a record's page of the resource (`@page(detail=True)`, `ResourcePage(..., detail=True)`) |
| `@deferred_message(..., detail=False)` | `(self, request)` | `list`, the name of a page of the resource |

```python
@deferred_message(_("Looking for duplicates..."), on=("summary", "change"))
def duplicates(self, request, ticket): ...

@deferred_message(_("Adding up..."), on="timeline")       # a page of the resource
def workload(self, request, ticket): ...
```

A place the resource does not have is refused at registration, with the
places it has.

A message longer than three lines - a line and its report, say - shows
its first three and a *Show more* button, so that on a phone the record
under it stays in sight; *Show less* folds it again.

## Who sees it, and when

| | |
| --- | --- |
| `permission=` | needed besides the resource's view permission: `"change"` (or `view`, `add`, `delete`: the resource's own), a permission string, several, or `callable(user)` |
| `when=` | `callable(request, obj)` (`callable(request)` for a resource's), or the name of a resource method taking the same: False, no placeholder and nothing worked out |
| `get_deferred_messages(request, place, obj=None)` | override to choose per request; keep `super()` |
| the method returns `None` | decided by the work itself: the placeholder goes |

```python
@deferred_message(
    _("Checking the contract..."),
    permission="change",
    when=lambda request, customer: customer.is_active,
)
def contract(self, request, customer): ...

def get_deferred_messages(self, request, place, obj=None):
    shown = super().get_deferred_messages(request, place, obj)
    if request.user.groups.filter(name="Interns").exists():
        shown = [declared for declared in shown if declared.name != "contract"]
    return shown
```

`when` and `get_deferred_messages` are asked for the placeholders and
again when the message is asked for: a message they leave out is
answered as no message.

## On demand: a button

Work nobody should pay for unless they want it waits for a button:

```python
@deferred_message(
    _("Compare this ticket's time with its team's closed tickets."),
    trigger="click",
    button=_("Compare"),
)
def compare_time(self, request, ticket): ...
```

The placeholder then says what pressing does (its first argument) and
holds the button (`button=`, *Show* by default). Pressed, it turns into
the spinner, then the message - with the button again, to ask once more.
Everything else is the same: `on`, `when`, `permission`, `background`,
the endpoint. On a view, the same two arguments.

A template may put its own button anywhere on the page, naming the
message:

```django
{% deferred_message "compare-time" %}           {# the callout, where it goes #}
<button type="button" class="button" data-deferred-ask="compare-time">
  {% translate "Compare" %}
</button>
```

`Generic.deferred.ask(element)` does the same from a page's script.

## The endpoint

Each message is answered by the resource's endpoint, through its
permissions and its queryset like any reading:

```
GET api/<app>/<model>/messages/<name>/          a resource's message
GET api/<app>/<model>/<pk>/messages/<name>/     a record's message
```

| Answer | |
| --- | --- |
| `200 {"message", "level", "report", "counts"}` | the message |
| `200 {"empty": true}` | nothing to say, or not shown to this reader now |
| `202 {"message", "level", "pending": true, "operation"}` | worked out in the background (below) |
| `403` | the resource's view permission, or the message's own, refused |
| `404` | no such message, a record's asked as the resource's (or the other way round), a record out of reach |

The name is the method's, dashes for underscores (`name=` to choose).

## Work longer than a request

```python
@deferred_message(_("Recomputing the totals..."), background=True)
def totals(self, request, customer): ...
```

`background=True` runs the method as an [operation](operations.md):
in a Celery worker when one can be reached, otherwise in a thread of the
process (`GENERIC["OPERATION_FALLBACK"]`). The endpoint answers `202` at
once; the page keeps its placeholder, and draws the message when the
`operation.finished` event names that run (WebSocket, [events](events.md)).
Nobody is notified: the page that asked is the one told.

In the worker, the method gets a request standing for the one that asked:
the same user, the same address and query string, no body, no session.
The record is found again through the resource's queryset.

Each run is kept (*Tasks › Runs*, as `generic.deferred_message`), with
its report. Without the WebSocket (`EVENTS_WEBSOCKET_URL: None`), the
placeholder says the message is worked out in the background and will be
there when the page is opened again - it is not: each opening starts a
run of its own. Keep `background=True` for projects with the WebSocket,
or cache the method's result yourself.

## On a view of the project's own

A page the resource does not generate declares its messages on its own
view, with `generic.views.deferred.DeferredMessagesMixin`. A method
takes only `self` (`self.request`, `self.kwargs`, `self.object`):

```python
from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import TemplateView

from generic.sites import deferred_message
from generic.views.deferred import DeferredMessagesMixin
from generic.views.mixins import PageMixin


class PlanningView(LoginRequiredMixin, DeferredMessagesMixin, PageMixin,
                   TemplateView):
    template_name = "myapp/planning.html"     # extends generic/base.html

    @deferred_message(_("Checking the load..."))
    def load(self):
        return (gettext("Two teams are over 100%."), "warning")

    @deferred_message(_("Recomputing..."), background=True,
                      when=lambda view: view.request.user.is_staff)
    def totals(self):
        return Report(...)
```

- **Order of the bases**: access mixins, then `DeferredMessagesMixin`,
  then the Django view class. The other way round is refused at import,
  with the line to write.
- **Address**: none to add. The page's own answers
  `?_deferred=<name>`, after the view's `dispatch` - sign-in,
  permissions, the record's lookup - and in place of its `get()`, even
  one of the view's own. `self.object` is set first when the view has
  `get_object()`.
- **`when=`**: `callable(view)`, or the name of a view method taking
  nothing. **`get_deferred_messages()`** (no argument) chooses per
  request.
- **Background**: the run builds the view again from the address it
  was asked at (its route, its `as_view()` arguments), for the user who
  asked.

A [`ResourcePageView`](pages.md) has the mixin already: a page of a
resource may declare messages of its own, and shows the resource's
declared `on=` its name. The example's ticket timeline does both ways'
worth: its `workload` message is the view's own, in the background.

## Placing them

`generic/base.html` draws every placeholder under the page's title, in
`{% block deferred_messages %}`. A template placing them itself empties
that block and uses the tags (`generic_ui`):

```django
{% extends "generic/base.html" %}
{% load generic_ui %}

{% block deferred_messages %}{% endblock %}

{% block content %}
  ...
  {% deferred_message "stock" %}       {# one, where it belongs #}
  ...
  {% deferred_messages %}              {# or all of them #}
{% endblock %}
```

`js/deferred.js` (loaded by `generic/base.html`) asks for every
placeholder of the page, and for any added later - by a tab, an Alpine
template; one `trigger="click"` waits for its button, or for any
`[data-deferred-ask="<name>"]` of the page. `Generic.deferred.ask(element)`
asks (again), spinner first; each element fires `generic:deferred` with
the answer when it is drawn.

## Security

- A record's message is found through the resource's queryset
  (`get_queryset`, teams): a record out of reach is a 404.
- The resource's view permission, then the message's `permission`,
  are checked on every request; `when` cannot widen them.
- The browser names a message, never a method: the name resolves through
  the declarations.
- Every value reaches the page as text; a report line's `url` only when
  it is a path of the site or an http(s) address.
- An exception's text stays in the log.
