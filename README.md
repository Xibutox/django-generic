# django-generic

A reusable Django foundation for internal applications: an admin-like
interface built on a REST API, rich server-side data tables with
coloured tag columns, summary pages with tables of related records,
charts computed by the database, schema-driven forms with inline
editing and file uploads, per-user colour personalisation, a small
wiki, and real-time events over WebSocket.

![A list page: charts computed by the database above a filterable table](https://raw.githubusercontent.com/Xibutox/django-generic/main/docs/screenshots/list.png)

*The example support desk that ships with the repository - every
screenshot below is a page it generates, or a page of its own.*
[More screenshots](#screenshots)

The guiding idea is **declare once**. Declare how a model should appear
and you get its list page, its summary page, its forms, its delete
page, its REST endpoint and its place in the navigation:

```python
from generic.sites import (
    Chart, ModelResource, RelatedTable, TabularInline, TagStyle, register,
)


class CommentInline(TabularInline):
    model = TicketComment
    fields = ("author", "body", "position")


@register(Ticket)
class TicketResource(ModelResource):
    icon = "confirmation_number"
    list_display = ("reference", "title", "customer", "tags", "status")
    search_fields = ("reference", "title")
    tag_fields = {"tags": TagStyle(color="color", background="background")}
    fieldsets = (
        (None, {"fields": ("reference", ("title", "customer"), "tags")}),
        ("Billing", {"fields": ("is_billable",), "classes": ("collapse",)}),
    )
    inlines = (CommentInline,)
    related_tables = (RelatedTable("time_entries"),)
    charts = (Chart("by_status", type="donut", group_by="status"),)
    list_charts = ("by_status",)
```

It reads like a `ModelAdmin`, and the difference is underneath: every
page talks to the server through DRF, in JSON. The table is DataTables
with filters as chips — any column, any operator, relative dates, groups
of *all* and *any*, values offered with their counts, typed as
`status:open hours:>2` in the search box or in a row of fields under
the headers, kept in the address — a
multi-word search, saved views, exports to Excel and CSV, bulk actions
and live refresh; relations are Select2
fields fed by autocomplete endpoints, with popups to edit or create the
related record. A record opens on its summary page — figures, values
linking to the related records, and a tab per related table, each one
the related model's full table narrowed to that record. Charts are
declared the same way, computed by the database, served by the same
endpoint under the same filters, and drawn with Apache ECharts in the
page's own colours - or drawn by the reader: a *Chart* button above the
list, closed until opened, groups the rows by the field they choose.

One layer down, the same machinery is available à la carte. A column
declared on a serializer field drives the table configuration, the
filtering whitelist, the ordering whitelist and the export:

```python
class BookSerializer(DataTableModelSerializer):
    title = CharColumn(title="Title")
    author = CharColumn(source="author.name", title="Author",
                        filter_field="author__name",
                        order_field="author__name", read_only=True)

    class Meta:
        model = Book
        fields = ("id", "title", "author")


class BookViewSet(DataTableViewSet):
    serializer_class = BookSerializer
    queryset = Book.objects.select_related("author")
```

## Screenshots

Taken from the example application in this repository
([Seeing it run](#seeing-it-run)); click one for the full size.

| | |
| --- | --- |
| [![Filters as chips](https://raw.githubusercontent.com/Xibutox/django-generic/main/docs/screenshots/filters.png)](https://raw.githubusercontent.com/Xibutox/django-generic/main/docs/screenshots/filters.png) **Filters as chips** - typed as `status:open priority:urgent,high`, kept in the address | [![A record's summary page](https://raw.githubusercontent.com/Xibutox/django-generic/main/docs/screenshots/record.png)](https://raw.githubusercontent.com/Xibutox/django-generic/main/docs/screenshots/record.png) **A summary page** - figures, typed values, actions, related tables |
| [![A form](https://raw.githubusercontent.com/Xibutox/django-generic/main/docs/screenshots/form.png)](https://raw.githubusercontent.com/Xibutox/django-generic/main/docs/screenshots/form.png) **Forms** - drawn from the serializer: tabs, Select2 relations with edit and add popups | [![Dark theme with charts](https://raw.githubusercontent.com/Xibutox/django-generic/main/docs/screenshots/dark.png)](https://raw.githubusercontent.com/Xibutox/django-generic/main/docs/screenshots/dark.png) **Charts and the dark theme** - computed by the database, drawn in the page's colours |
| [![An editable grid](https://raw.githubusercontent.com/Xibutox/django-generic/main/docs/screenshots/grid.png)](https://raw.githubusercontent.com/Xibutox/django-generic/main/docs/screenshots/grid.png) **Grids** - every writable cell a control, saved as it is left | [![The command palette](https://raw.githubusercontent.com/Xibutox/django-generic/main/docs/screenshots/palette.png)](https://raw.githubusercontent.com/Xibutox/django-generic/main/docs/screenshots/palette.png) **Ctrl+K** - every page and record, searched from anywhere |
| [![A page of the project's own: a map](https://raw.githubusercontent.com/Xibutox/django-generic/main/docs/screenshots/map.png)](https://raw.githubusercontent.com/Xibutox/django-generic/main/docs/screenshots/map.png) **Pages of your own** - a map, declared on the resource with `@page` | [![A page of the project's own: a timeline](https://raw.githubusercontent.com/Xibutox/django-generic/main/docs/screenshots/timeline.png)](https://raw.githubusercontent.com/Xibutox/django-generic/main/docs/screenshots/timeline.png) **...or a timeline** - the record found, the permissions checked, the frame drawn |
| [![The dashboard](https://raw.githubusercontent.com/Xibutox/django-generic/main/docs/screenshots/dashboard.png)](https://raw.githubusercontent.com/Xibutox/django-generic/main/docs/screenshots/dashboard.png) **The dashboard** - a pinned wiki page, shortcuts with live counts, charts | [![On a phone](https://raw.githubusercontent.com/Xibutox/django-generic/main/docs/screenshots/mobile.png)](https://raw.githubusercontent.com/Xibutox/django-generic/main/docs/screenshots/mobile.png) **On a phone** - the same pages, the navigation as an overlay |

## Installation

Python 3.10 or later, Django 5.2 or later, Django REST framework 3.16 or
later.

django-generic is not on PyPI - and the name `django-generic` there
belongs to an unrelated project, so never `pip install` it by name.
Build its wheel from this repository, keep it in the project's
`vendor/` folder, and name it by its path:

```bash
git clone https://github.com/Xibutox/django-generic.git
cd django-generic && git checkout v1.6.0
python -m pip wheel --no-deps --wheel-dir dist .
mkdir -p ../mysite/vendor && cp dist/django_generic-1.6.0-py3-none-any.whl ../mysite/vendor/
```

```text
# mysite/requirements.txt
./vendor/django_generic-1.6.0-py3-none-any.whl[export,events,tasks,wiki,postgres]
```

```bash
cd ../mysite && pip install -r requirements.txt
```

The wheel alone is the core, which needs nothing but Django and DRF.
The extras in brackets add the optional parts: `export` the Excel
export (openpyxl), `import` Excel imports (openpyxl, defusedxml), `api`
API tokens and the OpenAPI description (django-rest-knox,
drf-spectacular), `fsm` state machines (django-fsm-2), `events` live
updates over WebSocket (Channels, Daphne), `tasks` background tasks
(Celery, Redis), `beat` schedules managed from the pages, `wiki` the
wiki (nh3, fpdf2 for its PDF), `postgres` psycopg.

[Installation](docs/installation.md) walks through both cases, a new
project from nothing and an existing one, and covers Docker, updating,
and working on the framework and a project together. Or let
`python scripts/new_project.py` write the new project, with its
secrets, its production stack and its backups
([A new project, ready to deploy](docs/new-project.md)).

Then, in the project's settings and URLs - the full version, with what
each line is for, is in [Installation](docs/installation.md):

```python
INSTALLED_APPS = [..., "rest_framework", "generic", "myapp"]

MIDDLEWARE = [
    ...,
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "generic.middleware.UserLanguageMiddleware",
    "generic.middleware.CurrentUserMiddleware",
    ...,
]
# TEMPLATES: the "django.template.context_processors.request" processor.

LOGIN_URL = "site:login"
```

```python
from django.views.i18n import JavaScriptCatalog
from generic.sites import site

urlpatterns = [
    path("jsi18n/", JavaScriptCatalog.as_view(packages=["generic"]),
         name="javascript-catalog"),
    path("api/generic/", include("generic.urls", namespace="generic")),
    path("", site.urls),          # or "app/" when the root is taken
]
```

```bash
python manage.py migrate
python manage.py check          # names anything missing from the wiring
python manage.py runserver
```

## Declaring screens

Resources go in a `resources.py` module of any installed app, imported
at start-up the way `admin.py` is: a `ModelResource` like the one above
([Sites and resources](docs/sites.md)), or nothing but the related rows,
letting the model say the rest — the columns, the search, the tags, the
form, the tables of related rows and the rows edited on the form:

```python
from generic.sites import auto

auto(Supplier, related=("equipment",))
auto(Equipment, related=("maintenances",))
```

Each line is a model's five pages, endpoint and navigation entry, worked
out from the model. See [Pages from the model](docs/auto.md).

Rows that are not in the database — an external API's answer, a list of
dicts — get a list page and a page per row the same way, read only:

```python
@register_data
class ServiceResource(DataResource):
    columns = {"name": CharColumn(title=_("Service")), "uptime": float}

    def get_rows(self, request):
        return statuspage.services()
```

See [Rows from elsewhere](docs/data.md).

And when the generated pages are not enough, a resource declares pages
of its own — any content, at its address, behind its permission, in the
frame:

```python
@page(title=_("Customer map"), icon="map", template="myapp/map.html")
def map(self, request):
    return {"customers": self.get_list_queryset(request)}
```

See [Pages of a resource's own](docs/pages.md).

## Documentation

- [Installation](docs/installation.md) — the wheel, a new project from nothing, an existing project, extras, Docker, updating, the checks, the optional parts
- [The example project](docs/example.md) — click through every feature
- [Pages from the model](docs/auto.md) — `auto()`: the five pages of a model from one line, and what is worked out
- [Rows from elsewhere](docs/data.md) — `DataResource`: a list and a page per row for data that is not a model's, an external API's answer
- [Pages of a resource's own](docs/pages.md) — `@page` / `ResourcePage`: a map, a timeline, a gallery, a report, JSON… declared on the resource, any content
- [Form pages](docs/form-pages.md) — `FormPageView`, `ResourceFormPageView`: forms that are not a resource's add page, over no model, one model, or several at once (`ModelsForm`), drawn and validated like every form
- [Sites and resources](docs/sites.md) — resources, tags, summary pages, related tables, inlines, actions, navigation, accounts, appearance
- [Charts](docs/charts.md) — declaring charts, where they are drawn, the chart each reader draws above a list (`chart_builder`), computed charts, the payload
- [Key figures and cards](docs/dashboard.md) — `Kpi(...)`, `Cards(...)`: numbers and records on the dashboard, each a filter over the list it opens, coloured by thresholds, live
- [Calendars](docs/calendars.md) — `Calendar(...)`: records on their days, by month, week or list, the list's filters above them, dragged to another day
- [Boards](docs/boards.md) — `Board(...)`: records as cards, a column per value of a field, the list's filters above them, dragged to another column
- [Comparing records](docs/compare.md) — `compare_fields`: two to six records ticked in the list, side by side, the values that differ marked
- [Duplicating records](docs/duplicate.md) — `duplicate = True` or `Duplicate(...)`: a record's values in a new add form, edited before it is written, its many-to-many values, inline rows and declared relations ticked to come along; wiki pages and wikis too
- [Locking records](docs/locks.md) — `lock = Lock("released", related=("bom_lines",))`: once a field says so, a record's fields and its related records are refused by every write - form, API, grid, bulk edit, import, transition - and it is not deleted
- [Labels](docs/labels.md) — `labels = Labels(...)`: stickers with a QR code leading to each record, printed from a selection or a record's page
- [Trees](docs/trees.md) — `Tree(...)`: records holding records (a bill of materials, nested categories) unfolded a level at a time, thousands of children included, searched at any depth, and laid flat as an exploded BOM table
- [Outlines](docs/outlines.md) — `outline = ("equipment", "maintenances")`: a list unfolding into its related records, level after level, behind an *Outline* button, every level edited in place
- [Teams](docs/teams.md) — records split between teams: `team_field` narrows every screen, endpoint and form to the reader's teams; team leaders
- [Numbering](docs/numbering.md) — `allocate("{team}-{year}-{seq:04}", team="LEG")`: numbers from a pattern, each series counting on its own, under a lock
- [User guide](docs/user-guide/guide-utilisateur.docx) — for the people using an application built on the framework: the everyday actions of every screen, in Word (French) and as a page every wiki starts with ([how](docs/wiki.md#the-user-guide))
- [The wiki](docs/wiki.md) — several wikis, each with its access, owner and members (readers, editors, managers), exported as a PDF or as a zip another site imports; a trash, versions compared, drafts kept in the browser; pages, editor, images and files uploaded into a page and ordered in it, history, the HTML it keeps
- [Search without accents](docs/search.md) — `generic.search`: `societe` finds *Société* everywhere, trigram indexes, best match first
- [Testing](docs/testing.md) — the suite, and `generic.testing.PageSweep`: every page and endpoint of a project swept from ten lines
- [Building with an AI assistant](ai/README.md) — prompts that teach an assistant this framework, per use case
- [Architecture](docs/architecture.md) — how the modules fit together, and why the UI is DRF-first
- [Data tables](docs/tables.md) — columns, filters, ordering, exports
- [The API for scripts](docs/api.md) — personal tokens made on the account page, and the OpenAPI description and Swagger page of every endpoint
- [Scheduled mailings](docs/mailings.md) — a list, as each reader may see it, e-mailed as Excel or CSV every day, weekday, week or month
- [State machines](docs/transitions.md) — a model's django-fsm-2 transitions as buttons, bulk actions and an endpoint, the state read only elsewhere
- [Imports](docs/imports.md) — `Import(...)`: a spreadsheet read back into records, matched, previewed, all or nothing
- [Forms and inlines](docs/forms.md) — schema, sections, related rows, files uploaded and downloaded behind the record's permission
- [Editing in the table](docs/editable.md) — editable cells, fields of another model, the write
- [Bulk edit](docs/bulk-edit.md) — `bulk_edit_fields`: the selected rows given one value per field, reviewed before written, each record through its form
- [Undo](docs/undo.md) — an *Undo* button after a delete, a bulk action or a bulk edit: every record it touched put back from its history, for ten minutes, refused when somebody changed one since
- [Custom fields](docs/custom-fields.md) — `custom_fields = True`: typed fields people with the model's *customize* permission add at run time, with labels per language and limits, shown as columns, versioned with the record
- [Field permissions](docs/field-permissions.md) — `field_permissions`: a field some readers may not see, or not change, gone from every column, filter, export, form, summary and chart for them
- [UI layer](docs/ui.md) — the classic generic views, templates, CSS and JS
- [Events, notifications and messages](docs/events.md) — who hears what, messages from an administrator, publishing, topics, the client protocol
- [Watching](docs/watch.md) — being told when a record, or a model, changes
- [History](docs/history.md) — the versions every record keeps, who changed what, when
- [People](docs/people.md) — users, groups and permissions, passwords, and what the screens refuse
- [Single sign-on](docs/sso.md) — declaring a provider, the sign-in page, forbidding local passwords, locking out guessers
- [Rights given on request](docs/access-requests.md) — exports and downloads people ask for and administrators grant, and a privacy reminder before them
- [Trash and access log](docs/trash.md) — deleted records kept to be restored, who opened what and downloaded which file
- [Personal data (GDPR)](docs/privacy.md) — `personal_data` on a resource: where personal data lives, one person's export, their anonymization (history included), retention periods
- [Tasks](docs/tasks.md) — declaring one, the four steps, the runs, Celery Beat schedules
- [Deferred messages](docs/deferred-messages.md) — `@deferred_message`: what a page says once the slow work behind it is done, drawn under its title after the page; on a record's page, its form, the list, a page of the resource or a view of the project's own, in the request or the background
- [Operations and reports](docs/operations.md) — the work behind a button, in the request or the background, answered with a tree of messages that fold
- [Planned restarts](docs/maintenance.md) — announcing one, the three warnings, restarting the server
- [Server status](docs/status.md) — processors, memory, disks and every service of this server, and of the other servers it watches, on one page
- [Translation](docs/i18n.md) — the French catalog, the language menu, the workflow
- [Settings](docs/settings.md) — every knob and its default
- [A new project, ready to deploy](docs/new-project.md) — `scripts/new_project.py`: a project, its random secrets, a hardened Docker stack and encrypted backups that test their own restore, in one command
- [Development and production](docs/deployment.md) — the two settings modules, the two Docker stacks, debugging in VS Code, the variables, starting a new project
- [Logs and error reports](docs/logging.md) — a log file shared by every process, the unexpected errors mailed to the admins
- [Sessions, pages and passwords](docs/security.md) — signed out after a silence, a Content-Security-Policy, API rate limits, Argon2, password rules
- [Security events](docs/security-log.md) — sign-ins and their failures, lockouts, passwords, API tokens, rights granted and exports, in the log and on a screen
- [Testing](docs/testing.md) — running and extending the suite

## Seeing it run

The repository holds an example application built on the framework -
it is not part of the package. From a checkout:

```bash
pip install -e ".[export,events,tasks,wiki,dev]"
python manage.py migrate
python manage.py seed_example
python manage.py runserver
```

Open <http://127.0.0.1:8000/> and sign in as `admin` / `demo`. The
dashboard opens on a pinned wiki page and says what each part
demonstrates and what to try.

Under a debugger, `python debug.py` in place of `runserver` - or F5 in
VS Code, whose configurations the repository carries. See
[Debugging](docs/deployment.md#debugging).

### The minimal example

`minimal/` is the other end: the least a project needs to run the
framework - one settings file, the URLs, one model and `auto(Book)` for
its screens, with no real time, Celery or wiki. It runs on the
framework alone:

```bash
pip install -e .
cd minimal
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Or in a container, from the repository's root: `docker compose -f
minimal/compose.yaml up --build`. See [its README](minimal/README.md) for what each line is for.

### The document manager

`docmanager/` is a document management system built on the framework:
teams, each with its own folders and documents, and every file a
document has had kept as a version with its sender, date, size,
checksum and change note - restore one and it is current again, as a
new version. Lists search and filter by format, and *Merge Word files*
puts documents and versions together into one `.docx` made from a
template - picked in the lists with *Merge into Word*. Documents are
numbered by each team's pattern - with a file or not yet - and sent
through review circuits anyone may draw, each step telling the people
it asks by notification and e-mail, and the sender and the team's
leaders how it goes. Each team has its own wiki, written by the teams
that may, exported to PDF. Seven demonstration accounts in three
teams show who sees what:

```bash
pip install -e ".[export,wiki]"
cd docmanager
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_documents
python manage.py runserver
```

See [its README](docmanager/README.md).

### The logbook

`logbook/` is a planner merged with a note-taking app and a time
tracker. Notes are written line by line - headings, bullets, check
boxes - and a line can be a task: an FNC (a ticket, with its
criticality), a DM (an evolution) or an AUT (a meeting, support),
numbered on its own, with its status and a timer beside it, about
several projects or none. The tasks are on a board, by status or by person; the time logged
is on a timesheet drawn on the hours, where an entry is moved and
stretched, a task dropped on a time logs an hour of it, and a lead
verifies the week:

```bash
cd logbook
python manage.py migrate
python manage.py seed_planner
python manage.py runserver
```

See [its README](logbook/README.md).

### The ISO 27001 apps

`iso/` is twelve apps a project installs one by one to run an ISO/IEC
27001 information security management system: assets, risks and their
treatment, the Statement of Applicability with the 93 Annex A controls
preloaded, suppliers, incidents (with the GDPR 72-hour deadline),
vulnerabilities, changes, continuity, audits and corrective actions,
training and personnel files, access reviews, policies and management
reviews. The example project installs them all:

```bash
python manage.py migrate
python manage.py seed_iso
python manage.py runserver
```

See [its README](iso/README.md).

### The full example

The bundled example is a small support desk chosen for coverage: every
column type in one table, fieldsets with a collapsed section and a tab,
tabular and stacked inlines, customers with close to a hundred tickets
and hundreds of time entries each, a cascade delete and a protected
one, exports, autocomplete, permissions and live events. See
[the example](docs/example.md).

## Running the tests

The suite is self-contained: SQLite and an in-memory channel layer, no
services to start. From a checkout, with the `dev` extra installed as
above:

```bash
pytest
```

The pages themselves, driven through a real Chromium - tables, forms,
summary pages, grids, imports - are opt-in: install the `browser`
extra and the browser (`python -m playwright install chromium`), then
`pytest tests/browser -m browser --no-cov`.

Against the real backends, through Docker:

```bash
docker compose -f docker/docker-compose.dev.yml run --rm web pytest
```

And the package as a user receives it - built, installed alone in a
clean environment, plugged into a brand-new project and opened page by
page:

```bash
python -m build
python -m venv /tmp/try && /tmp/try/bin/pip install dist/*.whl
/tmp/try/bin/python scripts/smoke_install.py
```

See [Testing](docs/testing.md).

## Development and production

Two modes, each with its settings module and its Docker stack — what a
new project copies. See [Development and production](docs/deployment.md).

```bash
docker compose -f docker/docker-compose.dev.yml up --build
```

**Development**: `example_project.settings.dev`, DEBUG, the Debug
Toolbar, runserver reloading on the mounted source, Postgres and Redis
in containers.

```bash
cp docker/prod.env.example docker/prod.env    # then fill it in
docker compose -f docker/docker-compose.prod.yml --env-file docker/prod.env up -d --build
```

**Production**: `example_project.settings.prod`, every secret from the
environment or no start, Daphne behind Caddy (HTTPS, hashed static
files), migrations run once per start, Celery worker and scheduler.
The same stack behind **nginx** is `docker/docker-compose.prod-nginx.yml`,
and behind an nginx the server already runs for other applications,
`docker/docker-compose.host-nginx.yml` added to it
([With nginx](docs/deployment.md#with-nginx-in-place-of-caddy)).

Either way the web server is **ASGI**, not WSGI: the events module
needs it. A WSGI server serves the REST API perfectly well and drops
every WebSocket.

## Versions and changes

The versions follow [semantic versioning](https://semver.org): from
1.0.0 on, a declaration that works keeps working until the next major
version. What changed, release by release, is in
[generic/CHANGELOG.md](generic/CHANGELOG.md) - shipped inside the
package, and shown on the *Help › What changed* page of every
application built on it, after the application's own
[CHANGELOG.md](CHANGELOG.md).

## Security

A vulnerability is reported privately, never in a public issue: how,
what follows and which versions receive fixes are in
[SECURITY.md](SECURITY.md).

## Licence

BSD 3-Clause, as Django's own - see [LICENSE](LICENSE). The libraries
shipped under `generic/static/generic/vendor/` keep their own licences,
each beside its files.
