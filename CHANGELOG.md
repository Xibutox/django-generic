# Changelog

What changed in the Support desk, the example application of this
repository, newest first.

This file is the application's: the *Help › What changed* page shows
it first, then the framework's own, which ships inside the package -
[generic/CHANGELOG.md](generic/CHANGELOG.md). A project built on
django-generic keeps its changelog here, at its root, the same way.

The format is [Keep a Changelog](https://keepachangelog.com).

## [Unreleased]

### Added
- A resource's features in a class-based view of the project's own:
  `ResourceMixin` (`resource = "app.model"`, its view permission, the
  record of the address through `get_queryset`, `resource_table()`,
  `related_table()`), and the tags `{% generic_table %}` and
  `{% generic_related %}` beside `{% generic_chart %}`, each drawing
  nothing for a reader who may not see it (docs/pages.md, In a view of
  your own). The example's customers have a *Desk view*.
- A question before a cell is written: `get_cell_questions(request,
  obj, changes)` on a resource returns `[{name, label, type:
  "boolean", default, help}]`; a grid or an outline asks the server
  (`POST .../<pk>/cells/questions/`) and shows a switch a question,
  *Cancel* putting the cell back, *Confirm* sending the answers under
  `_answers`, which `save_editable` reads in `request.cell_answers`. A
  write that does not answer is refused with 409. In the Triage grid,
  a ticket made urgent asks whether to note it on the ticket
  (docs/editable.md, Asking before a write).
- The sidebar in a forced order: `GENERIC["NAVIGATION_ORDER"]` names
  entries by key - `"<app>.<model>"`, `"<app>.<model>:<page>"`, a
  link's route, `"dashboard"`. They come first in their group, in that
  order, and their groups first after the top one; the rest keeps its
  place. Each navigation entry carries its `key` (docs/sites.md, The
  order of the sidebar).
- Relations that follow another field: `forwards = (Forward("assignee",
  on="team", lookup="team"),)` on a resource. The form sends the team
  chosen with each search of the assignee's autocomplete, which offers
  that team's agents only, and empties the assignee when the team
  changes. Saving checks the pair - form, cells, bulk edit, import -
  and a cell moving a ticket to another team leaves it unassigned
  (`filter=` for a rule a lookup cannot say, `model=` for a plain
  key). A ticket's assignee now follows its team (docs/forms.md,
  Relations that follow another field).
- Outlines, several relations a level: `Level(..., children=(...))`
  unfolds each record into several relations side by side, drawn in
  the order declared, each with its heading, columns, permissions,
  editing, order, pages and *Add* (in a dialog with `add_in_dialog`);
  `Outline(children=(...))` does the same for the top. Existing chains
  are unchanged. A customer's tickets now unfold into their time
  entries, then their comments (docs/outlines.md, Several relations a
  level).
- Outlines, records in a dialog outside edit mode: `Level(...,
  open_in_dialog=True)` (`Outline(open_in_dialog=True)` for the top)
  opens a record's form in a dialog from its link without the *Edit*
  button, for readers who may change it; once saved its section is read
  again, the open records kept open. Off by default. A customer's time
  entries open so (docs/outlines.md, Opening records in a dialog).
- Wiki, access and members: a wiki is *open* (as before), *protected*
  (everyone reads, its editors write) or *private* (its members read),
  has an owner - whoever made it - and members, people or groups, each
  a reader, an editor or a manager (`WikiMember`, `Wiki.access`,
  `Wiki.owner`, `generic.wiki.access`). A role is enough to write: no
  group has to give the page permissions. *Access and members* on a
  wiki's card and under its menu; `GET`/`PUT wikis/<id>/members/`,
  `GET wikis/<id>/candidates/?q=` (docs/wiki.md).
- Wiki, the trash: a deleted page or wiki waits in a trash, restored
  or deleted for good from there (`pages/trash/`, `wikis/trash/`,
  `undelete/`, `purge/`); `manage.py wiki_cleanup` empties it after
  `TRASH_DAYS` and, with `--uploads`, deletes the images and files no
  page shows.
- Wiki, comparing versions: *Changes* and *Compare* in a page's
  history show the lines and words put in and taken out
  (`generic/wiki/diff.py`, `GET`/`POST pages/<id>/diff/`).
- Wiki, drafts and conflicts: what is being written is kept in the
  browser until saved; a save refused because someone else saved
  shows what it would overwrite, to keep writing, take their version
  or save over it.

- Wiki, finding pages: a table of contents and anchors for a page's
  headings; search by words in the pages' text, with excerpts
  (`wiki/?q=`, `WikiPage.text`, `generic/wiki/search.py`); a link
  picker in the editor, *Linked from* under a page, and a renamed page
  redirecting from its old address (`WikiRedirect`).
- Wiki, watching: *Watch* a page or a whole wiki, told by notification
  or e-mail when someone else changes it; *Recent changes*
  (`generic/wiki/watching.py`, `pages/recent/`, `<id>/watch/`).
- Wiki, moving pages: drag them in the menu (`pages/<id>/place/`);
  *Move* a page and its subpages to another wiki, the old addresses
  redirecting (`pages/<id>/move/`, `generic/wiki/moving.py`).
- Wiki, invitations by e-mail: a manager invites an address with a
  role; the link works once, signed in with that address, for
  `WIKI_INVITATION_DAYS` (`WikiInvitation`, `wiki/invitations/<secret>/`).
- Wiki, public links: where `WIKI_PUBLIC_LINKS` allows it, a manager
  gives a wiki a read-only link for anyone (`wiki/shared/<secret>/`,
  `generic/wiki/sharing.py`).
- Wiki, comments under a page (`WikiComment`, `pages/<id>/comments/`),
  and who else is editing it, live through `generic.events`
  (`generic/wiki/presence.py`, topic `wiki.page.{page_id}`).
- Wiki, Markdown and templates: a page exported as Markdown or alone
  as a PDF (`<page>/export.md`, `export.pdf`), a Markdown file imported
  as a page (`pages/import/`), pages offered as templates for new ones
  (`WikiPage.is_template`); the history's size is `WIKI_MAX_REVISIONS`.
- `Generic.dialogs.fields` takes a field with `choices`, a list to pick
  from.
- An edit icon on each row of a list: `list_edit_link = True` on a
  resource draws *Edit* as a pencil before the row menu's button,
  straight to the record's form, for whoever may change the records
  (the `change` row action gains `inline: True`). Off by default; the
  example's tickets have it (docs/sites.md, Row menu).
- Outlines, a colour a model: the rows of each level are marked with
  their model's colour - a bar before the first column, a light wash
  over the record, its heading's name - so a ticket is told from a time
  entry at a glance. The palette's colours in turn, a model reached
  twice keeping its own; `Level(color="teal")` or `Outline(color=...)`
  (the top) names one, `color=False` none, `Outline(colors=False)`
  turns them off (docs/outlines.md, Each model its colour).

### Changed
- A record's page shows one row of buttons: its state buttons and
  actions join the page's own (*Edit*, *Watch*...), and its last change
  sits under its title.
- A list's charts start folded to their titles, so the page opens on
  the table; a reader who opens one keeps it open in their browser.
  `list_charts_folded = False` on a resource draws them open.
- The selection bar draws a button for each action instead of a menu
  and *Apply*; past five, the rest are listed under *More actions*.
- A deferred message longer than three lines is folded, with *Show
  more*.
- A table cut by its box shades the edge it is cut at, until it is
  scrolled there.
- "Add Ticket" reads "Add ticket" (French "Ajouter ticket"): a model's
  label inside a sentence starts in lower case, an acronym excepted.
- Whoever creates, copies or imports a wiki owns it and writes its
  pages: copying a wiki's pages and importing an archive need
  `add_wiki` only, no longer `add_wikipage` too.
- A deleted page's subpages move under the page it was under, not to
  the top of the menu.
- `invitations` and `shared` are reserved: no wiki takes them as its
  address.

### Fixed
- Accessibility: on a narrow window the search button, the
  application's link and the table's tools kept their names when their
  text was hidden; the row actions' column, an inline's and a tree's
  button columns are named; a tree's leaves no longer show screen
  readers a button without a name; a filter's button names what it
  shows ("Filter Team: All").
- An inline's count left out the blank row a form opens with until it
  is typed into.
- `seed_example` no longer fails on a database never seeded (the wiki
  step shadowed its users); a test runs it on an empty database.
- A cell emptied in a grid or an outline is cleared: a date, number or
  relation that may be null took the control's `""` as an invalid
  value ("Date has wrong format"); it is now `null`, as in the form.
  A field that may not be null still answers that it is required.
- Outlines: a record without records of the next level unfolds when
  the reader may add them, its foot offering *Add …* for the first
  one; before, the add row only showed under a record holding at
  least one (docs/outlines.md).

### Security
- A wiki page is saved only naming images and files its writer may
  open: a page grants reading what it shows, so naming an upload of a
  private wiki - in an image, a link or plain text - opened it to the
  writer, the page's readers and, through a public link, anyone. The
  API answers 400 on `content`; an archive doing so is refused.
- *Delete selected* and the trash's *Restore* ask
  `has_delete_permission(request, obj)` of every record, as the
  record's own *Delete* does: a selection holding one the reader may
  not delete is left as it was, and the answer says how many.
- An image or a file of the wiki is read by the readers of the wiki
  it was uploaded into - or of a page showing it - instead of by
  anyone signed in who knew its number. Migration 0009 gives each
  existing upload the wiki of the first page showing it; the editor
  sends the wiki with each upload.

## [1.6.0] - 2026-11-11

### Added
- Locking records: `lock = Lock("released", exclude=("unit_cost",),
  related=("bom_lines",))` on a resource. While the field (the record's
  own, or one read through foreign keys: `"order__is_closed"`; locked
  when set, or in `values=`) says so, the fields it freezes (`fields=`,
  all by default, but `exclude=` and the lock's own field) are refused
  by every write - the form and the API (the message under the field),
  a grid's cells and new rows, a bulk edit (counted refused), an import,
  a transition whose state is frozen, the form's inlines - and the
  record is not deleted (`delete=`). The records of its `related`
  relations lock with it, and none is added under it. `permission=`
  lets some through; `message=` says why, on the record's page and its
  form, frozen fields drawn read only. `resource.unlocked(request,
  queryset)` for a project's own `update()`. The example's articles lock
  once *Released* (docs/locks.md).
- Long tables scroll in a frame of the window's height: a data table's,
  a tree's or an outline's rows scroll inside their own box, the column
  titles and search row pinned at its top, sized so that the toolbar,
  the headers, the rows and the paging are in sight together
  (`table_frame.js`, loaded by `base.html`). A short table keeps its
  height, a table in a dialog is left alone, `data-table-frame="false"`
  on the frame opts out (docs/ui.md, The frame).
- Personal data (GDPR), `generic.privacy`: `personal_data =
  PersonalData(fields={"name": "pseudonym", "email": "email"},
  subject="user", email=("email",), retention=Retention(days=,
  after=, action="anonymize"|"delete", filter=))` on a resource (or
  `generic.privacy.register(Model, ...)`), the user model declared
  without a line. `manage.py personal_data inventory` lists where
  personal data lives (declared, suspected by type or name, relations
  to accounts, the framework's stores); `export --user|--email` writes
  everything kept about one person as JSON; `anonymize` erases them -
  declared fields, the same fields in every history version, the
  record's name in the access log, and for an account its password,
  its activity, its name and addresses in the history, access log and
  security events, its notifications, watches, views and tokens;
  `retention` anonymizes or deletes what is past its period, and runs
  nightly inside `apply_retention` (`personal_data` in its count). A
  declaring list offers the bulk action *Anonymize* to whoever may
  delete, without Undo. The example declares its agents and ticket
  comments, the ISO apps their personnel files, supplier and ISMS
  contacts. See docs/privacy.md.
- ISO apps: six policies and procedures in English and French,
  `iso/documents/` - access control and user access management (how
  accounts, groups and permissions really work in django-generic),
  backup and restore, logging and monitoring, change management,
  incident management, vulnerability management - written from the
  code, with what the organisation fills in left in brackets.
  `seed_iso` attaches them to the demo policies (`--language fr` for
  the French ones); a test checks that every permission they name
  exists.
- ISO change requests: *Failed, rolled back*, the step that records a
  change undone after approval or implementation; the status had no
  button reaching it.
- Document versions in the minimal example's products: a document keeps
  every file it has had, numbered 1, 2, 3..., on a *Versions* tab with
  a change note each; its download gives the latest. See
  minimal/README.md.
- CI test statistics and coverage: every test job adds a report to
  its run's summary - tests passed, failed, errored and skipped, time,
  per area of the suite, the slowest tests, coverage in total, per
  package and for the least covered files - and keeps its JUnit and
  coverage reports (HTML included) as artifacts; a *Test report* job
  gathers every run in one table, with the coverage of SQLite and
  Postgres combined (the history triggers and full-text search run on
  Postgres only). `scripts/ci_report.py` writes it,
  on GitLab too. See docs/testing.md.
- ISO 27001 apps, `iso/`: twelve apps a project installs one by one to
  hold the records of an information security management system -
  the ISMS itself (scope, context, interested parties, objectives,
  policies and their acknowledgements, management reviews), assets,
  the Statement of Applicability with the 93 Annex A controls
  preloaded, obligations, risks and their treatment on a 5 x 5 matrix,
  suppliers, incidents with the GDPR 72-hour deadline and evidence
  checksums, vulnerabilities with fix-by dates, change requests
  approved by someone other than their requester, business continuity
  and restore tests, audits and corrective actions, training and
  personnel files, access reviews that deactivate revoked accounts.
  French included; `seed_iso` fills them with demo data. The example
  project installs them all. Their main records are open to custom
  fields. See iso/README.md.
- `GENERIC["DJANGO_ADMIN"] = False` turns Django's admin off: every
  page of the default admin site answers 404, its sign-in form
  included, even where `urls.py` still mounts it, and the account
  menu loses its link. See docs/security.md, *The Django admin*.
- Custom fields: `custom_fields = True` on a resource (or
  `auto(..., custom_fields=True)`, or `CustomFields(section=, types=,
  max_fields=, permission=)`) lets the holders of
  `<app>.customize_<model>` add fields to the model while the
  application runs - text, long text, e-mail, web address, whole and
  decimal numbers, yes/no, date, time, date and time, choice - each
  with a label and help text per language, a default, limits, a unit
  and optional permissions to see and change it. They appear in the
  forms, the summary, the API and as table columns (filtered, sorted,
  searched, exported), and are versioned with the record: one save is
  one version, *Undo* puts them back. Settings `CUSTOM_FIELDS`,
  `CUSTOM_FIELDS_MAX_PER_MODEL`; check `generic.W013`. See
  docs/custom-fields.md.

### Fixed
- The logbook in Docker: `logbook/kit/`'s files only build in the kit
  `scripts/logbook_kit.py` assembles (they copy its `vendor/` and
  `logbook/`), so run from the repository they failed on a missing
  path. The kit's README says so, and the kit's stack (gunicorn,
  PostgreSQL, the COMET/DES scheduler) now builds from the checkout
  too: `docker compose -f logbook/compose.yaml up --build -d`, settings
  in `logbook/.env`. Both read `HTTP_PROXY`, `HTTPS_PROXY` and
  `NO_PROXY` from `.env`, for the build's pip and for `sync_kpi`.
- The logbook's import made the old planner's activities projects:
  they are the kind of work, not projects. A task now has an
  **activity type** (`Task.activity`, *Tasks > Activity types*, in
  its form, page, list and bulk edit), which the import fills; the
  projects are left to set by hand, and an import run again keeps
  them.
- The "System" theme on a dark system drew the tables' sort arrows
  near-black, where an explicit dark choice draws them light grey:
  DataTables darkens them only for `data-theme="dark"`, which "System"
  never sets. Its colours now follow the scheme in force.
- The Schedules list (django-celery-beat) read each row's interval,
  crontab, solar or clocked schedule with a query of its own: one
  query per row. They are joined now.
- What a caller gets wrong is answered instead of crashing: a write
  whose JSON body is a list, a string or a number (create, update,
  bulk actions, bulk edit, undo, an outline's move, the watches, the
  wiki) is a 400 *Send a JSON object*; a key that cannot be one
  (`ids=abc` on an autocomplete, in a selection, on a watch) names no
  record; a filter on a day that does not exist (`2024-02-30`), on
  the first or last year of the calendar, or on a choice that is no
  number is a 400; an autocomplete page far past the end is an empty
  one; a wiki archive cannot carry a position no column holds. Each
  was a 500 (`generic.api.body`, tests/test_bad_input.py).
- Undo: an action that wrote more versions than Undo reads
  (`UNDO_MAX_RECORDS`) is no longer offered an Undo of the part read.
- `manage.py check` names a key of `GENERIC` that is no setting
  (`generic.W014`), with the one probably meant: a misspelled
  `LOGIN_MAX_ATTEMPT` used to be ignored in silence.
- `TABLE_COUNT_LIMIT` said totals were estimated above it: nothing
  reads it, every total is counted, and the setting says so.

### Security
- People: an account that may do more than its editor is out of that
  editor's reach. Holding `auth.change_user` used to be enough to set
  the password of, edit, deactivate or delete an account holding
  permissions the editor lacks - a staff account, an administrator of
  another group - and so to sign in as it. The guard now asks that
  the editor hold everything the account holds
  (`generic.accounts.guard.outranks`); a superuser reaches everyone,
  and everyone their own account. See docs/people.md.
- The sign-in lock covers the Django admin's form: `/admin/login/`
  took as many guesses as one liked, on a locked account too. The
  default admin site now counts on the same lock
  (`generic.accounts.adminforms`), and `ThrottledSignInMixin` puts a
  project's own password form behind it. See docs/sso.md, *Locking
  out guessers*.
- The deletion preview (`.../<pk>/deletion-preview/`) answered anyone
  who could view the record and named every record the delete would
  take, of models they may not read. It asks the delete permission
  now, on the record too, and a record the reader may not view is
  counted without being named (`hidden`, `may_name_in_deletion`).
- A request for a right kept `//elsewhere/` as the page it was made
  from, which became the link of the answer's notification: only a
  path of this site is kept, or followed.
- twisted 26.10.0 and oauthlib 4.0.1 in `requirements/constraints.txt`:
  the releases fixing what the dependency audit reported; the
  exceptions they made unnecessary are gone from the audit's command
  (SECURITY.md).

## [1.5.0] - 2026-10-23

### Added
- Calendars on the hours: `Calendar(..., hours=(7, 20))` draws the week
  and a new **day** view as columns of hours, each record as tall as it
  lasts, side by side when they overlap, with the day's total in its
  header and a line at the current time. With `editable=True` a record
  dragged to another time starts there (its end follows), its foot
  stretches it, and a drag across empty hours opens the add form with
  the start and the end filled in; moves snap to `step` minutes. The
  move endpoint takes `{"start"}` and `{"end"}`. See docs/calendars.md,
  *On the hours*.
- `Allocate`: a calendar's panel of related records to drop on a time -
  tasks on a timesheet, tickets on a planning. Each drop creates a
  record pointing at the one dropped, through `create_editable`; the
  panel follows the declared filters, a search and pages
  (`calendars/<name>/sources/`). See docs/calendars.md, *Dropping
  records on it*.
- A logbook beside the examples, `logbook/`: notes written line by
  line, where a line can be a task - an FNC (a ticket) or a DM (an
  evolution) or an AUT (a meeting, support), numbered FNC-0001,
  DM-0001, AUT-0001 - with its status, a ticket's criticality (minor,
  major, critical) and a timer beside it, about several projects or
  none; a board of the tasks by status; a timesheet on the
  hours where the time is moved, stretched, and tasks dropped on a time
  to log it, then verified by a lead. See logbook/README.md.
- The logbook takes over an older planner: imputations and their
  distribution matrix with the Excel export on 7.4-hour days, a
  *Workdays* page (8 hours a day or not), the key figures API at its old
  address, COMET/DES usage read by `sync_kpi`, and a migration kit -
  `export_planner.py` on the old side, `import_planner` on the new,
  `scripts/logbook_kit.py` for a standalone Docker folder. See
  logbook/kit/README.md.
- *Support › Arrivals*: the tickets at the hour they were opened, on
  the new hourly week and day views.
- Outlines: `outline = ("equipment", "maintenances")` on a resource
  (or `Outline(Level(...), ..., title=, columns=, page_size=,
  editable=)`) gives its list an *Outline* button in the table's
  toolbar. The rows make way for a tree drawn like the tree pages: the
  table's records first - its search, filters and order still apply -
  each with an arrow to its related records of the next level, which
  have one to theirs, five levels at most. Each level shows its own
  resource's columns with its table's renderers and comes from its
  resource's queryset, a page at a time
  (`GET api/<app>/<model>/outline/?level=&parent=`); the outline goes
  as far down as the reader may view. Its *Edit* button turns the
  cells each level's resource lets the reader write into their
  controls, written through that resource's `cells/` endpoint and
  `save_editable`. `auto()` takes `outline=` too, and gives the
  levels' models pages of their own. A record's tabs of related rows
  get the button too (`RelatedTable(outline=...)`): by default what the
  record's outline has below that relation - a supplier's equipment
  tab unfolds into the visits - else the related resource's outline.
  In edit mode a record's link opens its whole form in a dialog
  (`Generic.dialogs.record`, the form's popup in a frame), and records
  kept in an order of their own - an integer field their ordering
  starts with, or `Level(position=...)` - are dragged into another
  (`POST .../outline/move/`). `auto()` lists a model's long texts
  (`TextField`) last, hidden at first, so an outline shows them and
  writes them in place with nothing declared. A record's popup form
  also answers `Content-Security-Policy: frame-ancestors 'self'` when
  the site enforces no policy, so a second `X-Frame-Options` from a
  proxy does not refuse the dialog; a frame refused anyway opens the
  form in a window. Outlines' and trees' rows alternate their colour,
  and an outline's long texts are as tall as their text plus a line.
  See docs/outlines.md.
- An *Edit* button on a list: `list_editable = "toggle"` keeps the
  list a list and puts *Edit* in its toolbar, the page coming back as
  the grid of its `editable_fields` (`?edit=1`, filters kept) for
  readers who may write one of them. `auto()` now works out
  `editable_fields` - the list's columns that are the model's own
  fields on its form, no file, key, read-only or state field - and
  declares `list_editable = "toggle"`: every `auto` list can be
  corrected in place without a declaration. See docs/editable.md.
- Suppliers and customers as outlines: the suppliers' list has an
  *Outline* button unfolding each supplier into its equipment and each
  piece into its maintenance visits, every level edited in place; the
  customers' list unfolds into their tickets and the tickets' time
  entries (*Tickets and time*). The suppliers', equipment's and
  visits' lists also get an *Edit* button turning them into a grid.
  On a record's page, the supplier's *Equipment* tab, the customer's
  and the team's *Tickets* tabs unfold the same way. The tickets' list
  unfolds into their comments (*Conversation*): their text written in
  place, dragged into another order, each one opened in a dialog.
- Records holding records, from the top one's form: each row of an
  inline gets an icon opening its record's own form in a popup window,
  as a relation's pencil does - where the rows it holds in turn are
  edited, a reference's characteristics under an article. The form
  underneath keeps what is not saved yet, and the row is read again
  once the window saved it; a row not saved yet offers to save the
  form first. Offered when the related model has pages on the site
  (declared, or worked out by `auto`) and the reader may see them:
  read only without the change permission. Nothing to declare. See
  docs/auto.md, *Records holding records*.
- Undo after a delete, a bulk action or a bulk edit: the toast (or the
  report, or the delete page's message) gets an *Undo* button, and for
  `GENERIC["UNDO_SECONDS"]` (ten minutes) it puts every record the
  action touched back as its history had it - deleted records created
  again with their key, many-to-many values and what the delete took
  with them, changed ones given their values back, created ones
  deleted. Refused, with nothing changed, when a record was changed
  since, the reader lost the permission, or the token is somebody
  else's; not offered when the history could not bring everything
  back (a cascade to a model without one, `history_exclude`). Nothing
  to declare; `undo = False` on a resource, `UNDO_SECONDS = None` for a
  project. The API's `DELETE` answers its undo with `?undo=1`. See
  docs/undo.md.
- Duplicating a record: `duplicate = True`, or `Duplicate(exclude=...,
  related=..., values=..., permission=...)`, on a resource puts
  *Duplicate* on each record's page and row menu. It opens the add form
  filled with the record's values, editable before anything is
  written, and a *Copy with it* section: a box per many-to-many field
  and inline (ticked, the form holds the record's values or rows;
  unticked, empty) and per declared relation (its records copied, each
  through its own form, once the copy is saved, in the same
  transaction). Field permissions apply: a field the reader may not
  see or change is not copied. Unique fields and files never are. On
  by default for `auto()` resources; the example duplicates tickets
  and articles, with their bill of materials. See docs/duplicate.md.
- Duplicating a wiki page, with its subpages if wanted, or a whole
  wiki with its pages: the copy's title or name is asked first, the
  text is copied, the history is not, images and files are shared.
  `wiki_duplicated` tells the project, so a team's wiki copied keeps
  its readers (docmanager does). See docs/wiki.md, *Duplicating*.
- A wiki exports as a zip, `wiki/<wiki>/export.zip` - *Export* on its
  card, the archive button beside its name in the menu: `wiki.json`
  (the wiki, its pages, their tree and text) and the images and files
  the pages show. *Import a wiki* on the list of wikis makes a new wiki
  from one, on this site or any other running the wiki: pages cleaned,
  images told by their bytes, sizes held to `FILE_MAX_SIZE` and the new
  `WIKI_ARCHIVE_MAX_SIZE` (100 MB), nothing left behind when refused.
  `POST wiki/api/wikis/import/`, `manage.py wiki_export` and
  `wiki_import`. See docs/wiki.md, *Export and import*.
- A chart card folds to its title with a chevron beside its tools,
  remembered per page and chart in the browser; folded, it fetches
  nothing until opened. See docs/charts.md.

### Changed
- Laptops at 125% or 150% display scaling draw the interface a tenth
  smaller: a desktop-width window (1025px to 1800px) at 1.2 to 1.75
  device pixels per pixel takes a 90% root font size, every rem with
  it - about what Windows draws at 110%. Phones, retina and 1x screens
  are unchanged. See docs/ui.md, *Size*.
- Laptops at 125% or 150% display scaling: under 820px of window height
  - 1920x1080 at 125% leaves about 730 - the page keeps its type and
  controls and gives up the air between them: a slimmer top bar, page
  margins and card gaps a quarter smaller, closer navigation links,
  slimmer table rows, summary figures and label and value lists - the
  account page among them - and charts at most 28% of
  the window tall, so a list shows its rows under its charts. Between
  1025px and 1400px of width the pinned navigation is 15rem. At 100%
  on a 1080p screen nothing moves. See docs/ui.md, *Size*.
- A record's summary puts its state buttons, its actions and its last
  change on one line, where each took a line of its own.
- A summary section shows its fields in two columns from a narrower
  card (10rem a column, was 12rem).
- A table's search box gives up width before its tools wrap onto a
  second line.

### Fixed
- The table under a list's charts touched them: the chart builder
  between them broke the rule spacing the two.
- The account page's Appearance card had twice the space under its
  title that the other cards have.
- The Appearance card's sample buttons showed a *Save* that saved
  nothing, next to the card's own *Save*: the sample is an *Add*.

## [1.4.0] - 2026-10-18

### Added
- Field permissions: `field_permissions` on a resource names who may
  see a field and who may change it (`{"unit_cost":
  "example.change_article"}`, or `(view, change)`). A field a reader
  may not see is gone for them from the list's columns, filters,
  ordering, search and facets, the exports and mailings, the form, the
  record's JSON, imports, the summary's sections and figures, the
  history tab, charts and the chart builder, trees, calendars, boards,
  comparisons and labels. A field they may see but not change is read
  only in the form and refused in table cells, grids, bulk edits,
  imports, calendar and board moves. The example's articles show
  their cost to who may change them. See docs/field-permissions.md.
- Accessibility checks: the browser tests run axe-core (vendored for
  the tests only) on every kind of page of the example, light and dark,
  against WCAG 2.1 AA, and on a tag in any colour. See docs/testing.md.
- Boards: records as cards, a column per value of a field - a choice,
  a yes or no, or a foreign key - with *Not set* for records without
  one. `boards = (Board("name", field=..., ...),)` on a resource gives
  a page `<model>/<name>/` with the list's search and filters above
  it, each column's count and first 100 cards, cards coloured by a tag
  field and showing the values named in `fields`. With
  `editable=True`, a card dragged to another column - or sent there
  from its *Move to* menu, by keyboard - takes that value, written
  through `save_editable` (the field must be in `editable_fields`; a
  state field stays read only). `GET api/<app>/<model>/boards/<name>/`
  and `PATCH api/<app>/<model>/<pk>/boards/<name>/` `{"column"}`. In the
  example: *Support › Priorities*, tickets by priority. See
  docs/boards.md.
- Records side by side: `compare_fields` on a resource (`True` for
  the summary page's sections, or a tuple of fields) puts *Compare the
  selected ...* in the list's selection bar, for two to six rows
  ticked. The page `<model>/compare/?ids=3,8,12` shows a column per
  record and a row per field, each value drawn as the summary page
  draws it, the rows that differ marked, a switch showing only them,
  and records taken out one by one. Records come through the list's
  queryset and each one's view permission.
  `GET api/<app>/<model>/compare/?ids=`. In the example: tickets and
  articles. See docs/compare.md.
- Pivot tables: the chart builder's new *Table* form crosses the
  chosen fields in a table of figures - a row per value of the first,
  a column per value of the second - with a total column, a total row
  and the grand total, each its own aggregate (the total of an average
  is the average of every row). Figures are tinted by size, a click on
  one filters the table, and the table downloads as CSV. Every row is
  kept, with no *Other*, up to 200 rows and 50 columns. A declared
  `Chart(type="pivot", ...)` draws the same table. See docs/charts.md.
- Labels with QR codes: `labels = True` or `Labels(fields=...,
  size=..., content=...)` on a resource adds the bulk action *Print
  labels* (the rows ticked or every matching row, up to 500) and a
  *Label* button on each record's page. The sheet lays out stickers of
  the record's name, a few values and a QR code holding the address of
  its page (or a field's value), printed without the frame at small,
  medium or large sizes. Codes come from segno, the new `labels` extra;
  without it the address is written out. In the example: equipment.
  See docs/labels.md.
- A chart each reader draws above a list: `chart_builder` on a
  resource puts a *Chart* button in its table's toolbar, opening a
  card above the list - closed until opened - where the reader picks
  the form (bars, lines, areas, pie, donut, heatmap), the field the rows
  are grouped by, a second one splitting them, and the count of rows or
  the total or average of a number; a date by day, week, month, quarter
  or year. It follows the table's filters, a click on a bar filters the
  table, and the choices are remembered per table and saved with the
  table's views. `auto()` resources have it, the fields worked out
  (`chart_builder = False` takes it away); a `ModelResource` says
  `chart_builder = True`, a tuple of fields, or `ChartBuilder(...)`.
  `GET api/<app>/<model>/chart-builder/` accepts only the offered
  fields, by key. In the example: equipment and tickets. See
  docs/charts.md.
- `scripts/new_project.py`: a new project on the framework in one
  command, ready to deploy - the code, the framework's wheel in
  `vendor/`, a development and a production Docker stack, and
  `docker/prod.env` / `docker/dev.env` with every secret random and
  readable by its owner alone. The production stack drops every
  container's capabilities, runs them read-only with limits and
  rotated logs, keeps Postgres and Redis on a network with no way out,
  and backs the database and the uploaded files up every day,
  encrypted (GnuPG, AES-256), checked, pruned, with a weekly restore
  test recorded in `backups/restore-tests.log`. `python ops.py backup |
  verify | restore-test | restore` from the project, on any system;
  its `SECURITY-CONTROLS.md` maps each choice to ISO/IEC 27001 Annex A.
  See docs/new-project.md.
- `PageSweep` counts queries: `test_rows_cost_the_same_however_many`
  reads each resource's rows once with one row and once with up to
  `query_rows` (25), and fails, listing the SQL, when the second costs
  more - a column reading a relation row by row (an N+1) is caught on a
  test database of a few records instead of in production. A resource
  with one record gets a copy of it to compare. Every project's sweep
  gains the test; `generic.testing.capture_queries` counts the queries
  of any block. The framework's 32 resources all pass.
- Bulk edit: `bulk_edit_fields = ("team", "assignee", "tags", ...)` on
  a resource puts *Edit the selected …* first in its tables' selection
  bar. A dialog asks which fields to change and to what - in the form's
  own controls; a many-to-many may be added to or removed from, an
  optional field cleared - then reviews the change (the whole edit run
  and rolled back: how many records would change, which would be left
  as they are and why) before writing it. Each record goes through its
  form serializer and `save_bulk_edit` (`save_model` by default),
  asked `has_change_permission(request, obj)` and `can_edit_column`;
  one history version each (*Bulk edit: <fields>*), one live event.
  `BULK_EDIT_MAX_ROWS` (1000). `auto()` works the fields out. In the
  example: tickets, where a closed ticket keeps its team. See
  docs/bulk-edit.md.
- Rights given on request: with `GENERIC["ACCESS_ON_REQUEST"] =
  ("export", "download")`, exporting tables (Excel, CSV, copy, print,
  scheduled mailings) and downloading files are permissions
  (`generic.export_rows`, `generic.download_files`) that people ask
  for. The export menu offers *Ask for permission…*, a record's file
  *Ask to download*, and the account page lists each right with a
  button to ask or remind. Every superuser and holder of
  `generic.validate_accessrequest` is notified, and grants or refuses
  on *People › Access requests*, which keeps every request. Asking
  again reminds them, no more than once an hour per person and right
  (`ACCESS_REQUEST_INTERVAL`). Off by default; on in the example,
  where the viewer has a download request waiting. Migration
  `generic 0021`. See docs/access-requests.md.
- A reminder before exporting or downloading: `EXPORT_DISCLAIMER` and
  `DOWNLOAD_DISCLAIMER` (a text, or `{"text", "title", "checkbox"}`)
  show a privacy notice with a box to tick before every table export,
  scheduled mailing and file download. Off by default; the example
  shows one for each.
- Reporting a bug: a bug icon in the top bar of every page - and
  *Report a bug* in the account menu and on the help page - opens the
  team's ticket service in a new tab. The project sets it with
  `GENERIC["BUG_REPORT_URL"]` (the example points at this repository's
  issues); an administrator holding `generic.change_helpsettings`
  replaces it for everyone from the form on the help page, without a
  deployment. `https://`, `http://` or `mailto:` only; nothing is drawn
  while no link is set. Migration `generic 0020`. See docs/ui.md.
- Server status: *Monitoring › Server status* shows this server's
  processors, memory, swap and disks as gauges, a trend line since the
  page opened, and whether each database, the migrations, each cache,
  the channel layer, Celery, the media folder and the tasks are
  working - and, beside it, every other server running django-generic
  added under *Monitoring › Monitored servers* with its address and
  token (`STATUS_TOKEN` on the other side). One maintenance server
  watches them all; a server that does not answer says why. Projects
  add checks of their own with `@generic.status.register_check` (the
  example's: *External services*). Every server answers the same JSON
  at `api/generic/status/`, and `api/generic/status/health/` is the
  one-word answer for a load balancer. psutil, the new `status` extra,
  measures; without it the page reads the standard library and
  `/proc`. Migration `generic 0019`, permission
  `generic.view_status`. See docs/status.md.
- Wiki history: every version can be read without restoring it -
  *View* opens it in the page's layout, read-only, with the way back
  to the page and, for a writer, *Restore*
  (`wiki/<wiki>/<page>/versions/<id>/`). The history marks the page's
  current version, and restoring a version no longer writes it to the
  history a second time: the page points back at its entry.
- A user guide for every application built on the framework: the
  everyday actions - finding one's way, the search, filtering, views,
  exports, bulk actions, a record's page, the forms, deleting, the
  history, the wiki, the account - written once, in English and French.
  Every wiki starts with it: a migration puts *User guide* / *Guide
  utilisateur* in the first wiki, one page per language of the site,
  and `manage.py wiki_user_guide` puts it back or brings it up to date
  (`--update`, the replaced text kept in the page's history). The same
  text as a Word document, illustrated, is
  `docs/user-guide/guide-utilisateur.docx`
  (`scripts/build_user_guide.py`).
- Text colour in the wiki's editor: the *A* in its toolbar colours the
  selected text red, orange, green, blue, purple or gray, or gives it
  back its own colour. The colours read in the light and the dark
  scheme (`--wiki-text-*` tokens) and are printed in the wiki's PDF;
  the server keeps only these (`TEXT_COLORS` in
  `generic.wiki.sanitize`, as `ql-color-<name>` classes), never an
  inline style.
- Tables in the wiki's editor: the table button in its toolbar, or
  Ctrl+Alt+T, puts a 3 x 3 table on a line of its own; the menu next to
  it adds a row above or below, a column left or right, or deletes the
  row, the column or the table. A table already in a page is now kept
  as a table when the page is edited (Quill's table module), and an
  empty cell keeps a line's height on the page.
- More styles in the wiki's editor: *Heading 1* joins the style menu
  (Heading 1 to 4, Normal), and a size menu beside it makes text
  small, large or huge (`ql-size-*` classes, printed in the PDF). The
  menus' names are translated.
- Text beside an image in the wiki: click an image, then the image
  menu puts it on the left or the right with the text running beside
  it, or back in the line (`wiki-float-left` / `-right` on the image,
  at most half the text's width). The PDF does the same: the image on
  its side, the following paragraphs in the room beside it until one
  starts below it.
- Several images side by side look the same in the wiki's editor, on
  its page, on the dashboard and in the PDF: images in a line of their
  own stay on it, each at most its share of the width; images to one
  side stand next to each other, the next below when the line is full;
  a heading starts below the images beside the text.
- A wiki's PDF in landscape: its *PDF* button offers *Portrait* or
  *Landscape* (`export.pdf?orientation=landscape`;
  `generic.wiki.pdf.render(wiki, orientation="landscape")`).

### Changed
- Every version pinned: `requirements/constraints.txt`, written by
  `python scripts/lock.py` from `requirements/constraints.in`, is what
  the Docker images (`PIP_CONSTRAINT`), the minimal example's and the
  document manager's images, and every CI job but the version matrix
  install. Two builds of the same commit now hold the same packages, the
  ones pip-audit checked; Dependabot proposes their updates weekly, and
  CI fails when the file no longer matches what `constraints.in` lists.
- The images run Python 3.13 (3.12 before). CI also tests Python 3.14,
  Django 6.0 beside the newest (6.1), and PostgreSQL 17 beside 16.
  `POSTGRES_IMAGE` and `REDIS_IMAGE` choose the database and Redis
  images of the compose files - 16 stays the default, so an existing
  volume keeps starting; docs/deployment.md says how to move one to 17.
  A project written by `scripts/new_project.py` starts on 17.
- mypy fails CI on a new error: the ones carried today are listed in
  `scripts/mypy-baseline.txt` (`python scripts/mypy_baseline.py`).
- `pre-commit install` runs black, isort, flake8 and the catalogs check
  before each commit (`.pre-commit-config.yaml`, with the versions
  already installed).
- CI installs with uv, several times faster than pip.

### Fixed
- Tags keep a readable text whatever colour a record gives them: its
  lightness is held where it reads on the tag's background in either
  scheme (4.5:1); an orange tag read at 4.4:1, a white one at 2:1.
- The warning colour (badges, the appearance preview) reads at 4.5:1 on
  its background.
- A Select2 choosing several values is named after its label for screen
  readers.
- The table's *Search or filter* box is a combobox: the suggestions it
  offers are announced.
- The calendar's days sit in rows, one per week, as a grid's cells
  must.
- A message at the top of a page, and a toast in the corner, reads on
  one line: its icon and its dismiss button centre on its first line
  of text, where the icon stood a few pixels above it and the text a
  pixel below. A long message wraps beneath them, and a one-line
  message is no taller than its text and padding.
- Small misalignments across the interface, the style unchanged. The
  navigation's filter box shares the edges of the links below it, and
  the version in the sidebar's foot their icons' column. A table's
  tools are one height: the filter-row toggle, the reload button and
  the page buttons now match the small buttons beside them, and the
  server-rendered list's *Apply* its action picker. A chart's period
  picker is a small control again, so a chart card holding one has
  the header height of the card beside it. Cards laid out by a grid or
  a stack take only its gap: the wiki's page starts level with its
  menu, every task card on the task catalogue level with the first,
  the customer map's legend level with the map, and the cards of the
  account page, the help and the import pages no longer stand twice as
  far apart as anywhere else. The account page's *Watching* rows start
  where the card's title does. The dashboard's shortcuts keep their
  titles on one line across a row, a two-line description no longer
  pushing one down. *Yes* and *No* in a table sit on the line of the
  row's text, not a pixel above. In the document manager, *Start each
  file on a new page* lines up with the file name beside it.
- A table pasted into the wiki's editor from Excel, Word, Google
  Sheets or a web page no longer breaks the page. Merged cells no
  longer push the cells after them into the wrong column: the content
  stays in the first cell and the covered cells are left empty. A cell
  holding several paragraphs or a list stays one cell, the text on one
  line, instead of being torn into several cells or tables. Headers
  become plain cells and a caption becomes a line above the table. A
  single copied cell pastes as plain text, and a table pasted inside a
  table pastes as its text.
- A wiki's PDF no longer fails on a table cell whose text is partly
  formatted - a bold word, a coloured figure, as Excel and Word paste
  them - which fpdf2 refuses: such a cell is printed as its text, and a
  cell formatted throughout keeps its format. A table fpdf2 still
  cannot draw - a row taller than the paper, as a wide spreadsheet
  makes ("The row with index ... is too high") - is printed as lines of
  text, a row a line, its cells separated by " | ", rather than
  stopping the whole wiki's PDF.
- A wiki's PDF keeps the editor's indentation - a paragraph, heading,
  quote or list item moved right with the indent buttons or Tab is
  moved right in the PDF too, an image in it included - and a tab
  typed in a line is printed as
  space, not dropped. On the page, tabs and runs of spaces show as in
  the editor.
- A table in a wiki's PDF has its borders: every cell framed, as the
  page shows it, and the table as wide as the text. fpdf2 drew only a
  line over it.
- A large image no longer runs off a wiki's PDF: every image is drawn
  at most the text's width and a page's height, its shape kept, and a
  smaller one at the size the page shows it.
- The document manager in Docker: gunicorn takes request lines up to
  8190 bytes (`--limit-request-line`), not 4094, so a table with many
  columns or filters no longer answers 400 "request line is too
  large". Tables also ask for less: of what DataTables builds, they
  send only what the endpoint reads (each column's name, the order, the
  search box), not six parameters a column.

### Security
- Signed out after a silence: `generic.middleware.SessionIdleMiddleware`
  and `GENERIC["SESSION_IDLE_MINUTES"]` sign out a session nobody used
  for that long. What a page fetches by itself carries `X-Generic-Idle`
  (seconds since the reader last clicked, typed or scrolled), so a live
  table refreshing all night keeps nobody signed in; the refused page
  reloads onto the sign-in page, which says why. The example, the
  document manager and new projects: an hour, in a session of a working
  day at most (`SESSION_COOKIE_AGE`, the example's was Django's two
  weeks).
- A Content-Security-Policy: `generic.middleware.CSPMiddleware` and
  `GENERIC["CONTENT_SECURITY_POLICY"]` (`"recommended"`, or directives of
  your own; `CONTENT_SECURITY_POLICY_REPORT_ONLY` to try it). Nothing
  from elsewhere runs in a page; the framework's three inline scripts
  carry the request's nonce (`{% csp_nonce %}`), and the API docs page
  loads its script from its own address. The browser tests run under
  it, so a page it would break fails CI. On in the example, the document
  manager and new projects.
- API rate limits in the example and new projects: DRF's throttles, 600
  requests a minute per person and 60 per signed-out address
  (`DJANGO_API_RATE_USER`, `DJANGO_API_RATE_ANON`).
- Argon2: the `argon2` extra (`argon2-cffi`); the example and the
  document manager hash with it when it is installed, as their images
  do, and rehash older passwords at the next sign-in.
- Password rules in the minimal example and the document manager, which
  accepted any password: Django's four validators, twelve characters at
  least. See docs/security.md.
- Exports no longer carry formulas: a text starting with `=`, `+`, `-`,
  `@`, a tab or a carriage return - `=HYPERLINK(...)` typed into a
  record - is written to Excel as a text cell, and to the CSV behind an
  apostrophe, so it never runs in the spreadsheet of whoever exports
  the table or receives it by mailing (CWE-1236).
- Security events (`generic.audit`): every sign-in, failed sign-in,
  lockout, sign-out, password change, API token made or deleted, right
  granted or refused and export (Excel, CSV, mailings: the table and
  the number of rows) is written to the `generic.security` logger -
  refusals at `WARNING`, with the account and the address - and to the
  read-only *History › Security events* screen
  (`generic.view_securityevent`). Nothing to declare; `SECURITY_LOG`
  turns it off, `SECURITY_LOG_RETENTION_DAYS` keeps it to a size.
  Migration `generic 0022`. The lockout's own log line, which named
  neither the account nor the address, is replaced by its event.
  See docs/security-log.md.
- `SECURITY.md`: how to report a vulnerability privately, what
  follows, the versions supported, and the one dependency
  vulnerability accepted and why. The CI checks every dependency with
  `pip-audit`, runs `bandit` over the example applications too, and
  Dependabot proposes updates of the packages, Actions and images.
  The document manager reads Office XML through `defusedxml`.
- The history records every write. `QuerySet.update()`,
  `bulk_update()` and `bulk_create()` - which fire no signal and left
  no trace, nor did the framework's own uses of them (a right granted,
  a folder moved to another team) - now record a version of each row,
  as the database holds it, with the person behind it
  (`generic.history.bulk`; `with unrecorded():` for a data migration).
  On PostgreSQL a trigger on every recorded table records what is
  written outside the application - `psql`, another application, raw
  SQL - by the database role, "Database (outside the application)";
  the ORM's own statements are tagged and left to the application, so
  nothing is recorded twice (`generic.history.triggers`, installed
  after `migrate`, `manage.py history_triggers`, `HISTORY_TRIGGERS`).
  An API token's history is kept at last (`HistoryEntry.object_id`
  holds 128 characters, migration `generic 0023`), without its hash.
- Retention that runs: `manage.py apply_retention` and the managed
  task `generic.apply_retention` (to schedule daily) delete the history,
  access log and notifications older than `HISTORY_RETENTION_DAYS`,
  `ACCESS_LOG_RETENTION_DAYS` and `EVENTS_RETENTION_DAYS`
  (`generic.retention`). `EVENTS_RETENTION_DAYS` (90) was documented
  but applied by nothing: notifications were kept forever. The example
  keeps its access log a year, as the CNIL recommends.
- Document manager: an approval given for somebody else is stamped
  under the name of who gave it - "Alice (for Bob)" - on the approved
  PDF. It named the person asked, who had approved nothing.

## [1.3.0] - 2026-10-05

### Added
- The document manager runs in Docker: `docmanager/compose.yaml` puts
  gunicorn behind nginx, which redirects HTTP to HTTPS, serves the
  static files and signs its own certificate on its first start. The
  data lives in PostgreSQL, the cache (and so the sign-in lock, shared
  by every worker) in Redis, and the documents' files in
  `docmanager/data/documents` on the host (`DOCUMENTS_DIR`). Ports and
  names come from `docmanager/.env`. Without those services the
  settings fall back on SQLite and the local-memory cache, as before.
  `DEMO_DATA=0` starts it empty, with its roles (Editors, Readers,
  Quality, Managers - `seed_documents --roles-only`) and, from
  `DJANGO_SUPERUSER_USERNAME`, `_PASSWORD` and `_EMAIL`, a first
  administrator. See docmanager/README.md.
- The document manager grows: search inside files (Office formats and
  PDF), versions labelled 0.1, 1.0, 1.1, 2.0 with readers seeing only
  the published one, approved PDFs stamped, a preview page for
  documents and versions, folders in folders, periodic reviews that
  remind and start on their own, and deleted documents kept in a
  trash. Every documents table carries preview and download icons,
  and the documents list starts with fewer columns.
- Customers keep an access log: who opened which customer, under
  *History › Access log* and from each customer's page. A ticket's
  page offers *Mark as billable* only when the ticket is not billable
  yet, and every action button says what it does.
- A minimal example beside the full one, `minimal/`: one settings
  file, the URLs and one app with one model whose screens come from
  `auto(Book)`, on the core package alone, with the wiki and a Docker
  image of its own. With `MICROSOFT_CLIENT_ID`,
  `MICROSOFT_CLIENT_SECRET` and `MICROSOFT_TENANT_ID` set, it signs in
  with Microsoft through django-allauth. See minimal/README.md.
- The document manager becomes a GED: documents numbered by each
  team's codification (`LEG-CTR-2026-0001`, a pattern per team on the
  framework's new `generic.numbering`), with or without a file -
  a number may be reserved before the document is written; document
  types; review circuits anyone may draw (steps of review, approval
  or reading, asking people, roles, the team's leaders or members, one
  of them or each of them), a document sent through one with its steps
  still editable, a task per person answered with a comment or handed
  to someone else, each person asked told by notification and e-mail,
  the starter and the team's leaders told of every step; nothing
  blocks - a step nobody can answer is skipped, the starter and the
  leaders may skip, add, remind, answer for someone or cancel.
  Also comments, related documents, a next-review date, an advisory
  check-out, *Make obsolete*. Wikis get editing teams: only they write
  in a wiki that has some (`GENERIC["WIKI_EDIT_ACCESS"]`). Teams get
  leaders (`Team.leaders`).
- The document manager gives each team its wiki: `TeamWiki` links a
  wiki to a team, and `documents/wikis.py`, plugged in as
  `GENERIC["WIKI_ACCESS"]`, lets only its members - and whoever sees
  every team - read it, its pages and its PDF. `seed_documents` makes
  *Company* (everyone's) and three teams' handbooks.
- A document manager beside the examples, `docmanager/`: teams each
  with their folders and documents, every file a document has had kept
  as a version - who sent it, when, why, its size and SHA-256 - and
  downloaded under the name it was sent with; *Restore* makes an old
  version current again as a new one. Lists search and filter by
  format (`DOCX`, `PDF`...), with a *Word files* preset. *Merge Word
  files*, in the navigation, puts documents and versions together into
  one `.docx` made from a `.docx`/`.dotx` template - downloaded, or
  kept as a new document - and the lists' *Merge into Word* action
  opens it with the selection. The merge is the example's own
  (`docmanager/requirements.txt`: python-docx, docxcompose).
  `seed_documents` makes three teams and six accounts. See
  docmanager/README.md.
- A bulk action may open a page of the site: `{"redirect": "/path/"}`
  sends the browser there (`Generic.operations.handle`); another
  site's address is refused. See docs/sites.md.
- Teams in the framework, `generic.teams` (migration `0001`): a `Team`
  of members, and `team_field` on a resource - `"team"`,
  `"folder__team"`, `"teams"` - narrows its lists, pages, searches,
  files, watches and the forms pointing at it to the reader's teams;
  another team's key sent by hand is refused. Superusers and holders of
  `generic_teams.see_every_team` see everything; `scope_to_teams()`
  for views of a project's own. `scope_relations = True` gives forms
  the same narrowing for any resource restricting its rows. See
  docs/teams.md.
- `form_extra_fields`: questions a form asks that the model does not
  keep - a change note - write only and handed to `save_model` as
  `serializer.extra_values`; `get_download_name()` downloads a file
  under another name than the stored one. See docs/forms.md.
- Files in the wiki: the editor's paperclip - or a drop, or a paste -
  uploads files into a page, where each becomes a block linking to its
  download; images dropped or pasted land in the text the same way.
  The arrows of the toolbar (Alt+Up / Alt+Down) move a line, an image
  or a file up and down the page, and a page lists its attachments
  under its text. *How we triage* holds a checklist file. The
  framework's side: `generic_wiki.WikiFile` (migration `0003`),
  `POST api/generic/wiki/files/`, `GET wiki/files/<id>/` (always a
  download), the `wiki-file` block kept by the cleaning, and
  `attachments` in the page's API. See docs/wiki.md.
- Operations: the work behind a button, answered with a report. On the
  ticket list (or a ticket's page) **Check** looks at each selected
  ticket in the request and answers with a card holding a section per
  ticket - folded when nothing is wrong, open on the warning or the
  error otherwise. On the customer list **Review** goes through the
  selected customers in the background (a thread on a laptop, a worker
  in Docker): the card says it is running, then turns into the report
  when it ends, and the bell leads to the run's page with the same
  tree. The framework's side: `generic.reports.Report` (levelled lines,
  sections that fold, isolated sections that roll back one item and go
  on), `@operation` and `operation_response` in `generic.tasks`, a
  report on every task run (`TaskRun.tree`, migration `0016`), the
  `OPERATION_FALLBACK` setting and `Generic.operations` in the browser.
  See docs/operations.md.

## [1.2.0] - 2026-09-27

### Added
- Tickets carry an attachment, chosen in their form and downloaded from
  their page - behind the ticket's own permission - and the wiki's
  pages show images uploaded from its editor. The seed attaches a log
  to SD-1000. The production stacks keep uploads in an `app-media`
  volume, to back up with the database (docs/deployment.md). The
  framework's side is in generic/CHANGELOG.md, 1.2.0.
- Browser tests: `tests/browser/` drives the Support desk through a
  real Chromium - signing in, the ticket list (search, ordering,
  paging, a reload, a `status:open` chip, a bulk transition, the Excel
  download), the add and change forms, a summary page's tabs (the
  regression test for 1.1.0's `GenericDataTables.start` race), a
  transition's dialog, the Triage grid, an import, the command
  palette, the dark theme, French and the navigation on a phone, a
  ticket's attachment (chosen, downloaded, replaced, removed, refused
  before sending, refused to a stranger) and a wiki image uploaded
  from the editor - and fails on any error a page logs. Python Playwright through
  pytest-playwright against `live_server`, no Node; opt-in with the
  new `browser` extra (`pytest tests/browser -m browser --no-cov`, a
  plain `pytest` leaves them out), and a CI job of their own that keeps
  the screenshots of what failed. See docs/testing.md.
- The production stack behind nginx: `docker/docker-compose.prod-nginx.yml`
  is the Caddy stack with nginx in front (the `nginx` image target),
  serving the server's own certificate, or plain HTTP to try it. For a
  server whose nginx already serves other applications,
  `docker/docker-compose.host-nginx.yml` runs the stack without a
  proxy - Daphne on 127.0.0.1, the static files copied to a folder -
  and `docker/nginx/host-site.conf.example` is the server block to add.
  `docker/nginx/django-generic.conf` holds what any nginx needs for the
  application: the WebSocket upgraded and kept open, the scheme and the
  client's address set by nginx, uploads the size imports send. CI runs
  `nginx -t` on every configuration. See docs/deployment.md.
- Unexpected errors are mailed to `DJANGO_ADMINS`, and everything is
  logged to standard output and, with `DJANGO_LOG_FILE`, to a file: the
  production stack writes `/app/logs/app.log` in an `app-logs` volume
  from every service. The worker logs through the project's settings
  rather than Celery's own handlers (`generic.logs`, docs/logging.md).

### Fixed
- The installation guide says how the framework really arrives: it is
  not on PyPI, where `django-generic` is an unrelated package, so a
  project builds its wheel from the repository, keeps it in `vendor/`
  and names it by its path in `requirements.txt`. Two walkthroughs, a
  new project from nothing and an existing one, both run as written;
  Docker, updating and working on the framework beside a project
  follow. The README and the feature pages no longer say `pip install
  django-generic[...]`.

## [1.1.0] - 2026-09-26

### Added
- Searches ignore accents: `region` finds *Région Occitanie*. The
  project installs `generic.search`, and tickets and customers have
  trigram indexes on PostgreSQL. Some seeded names carry their accents
  to show it.
- Tickets and customers can be imported from a spreadsheet: *Import*
  on their lists. A ticket's reference and a customer's code find the
  record to update.
- The admin account is sent the open urgent tickets every weekday at
  eight (*Scheduled mailings*, in the Tasks group), and the scheduler
  runs the mailings every five minutes.
- A ticket moves through its life by buttons: *Wait for the customer*,
  *Customer answered*, *Resolve* (with a resolution), *Close*, and
  *Reopen* for supervisors (`example.reopen_ticket`). The status is no
  longer edited in forms, the Triage grid or imports, and the list's
  *Close* action is the generated one.
- Scripts call the API with a token made on the account page; the
  seed prints a read-only one for admin. `api/docs/` describes every
  endpoint.

### Fixed
- *Run now* hands the task to the Celery worker. The web server never
  loaded the project's Celery application, found no broker, and ran
  every task in the request; `example_project/__init__.py` now imports
  it, as Celery's guide for Django does.
- A page left quiet keeps its live connection. With redis-py 8, a reply
  from Redis is given up on after 5 seconds - the time channels-redis
  waits for the next event - and every quiet WebSocket was closed and
  reopened, deaf in between. The channel layer now waits 15.
- The development Docker stack migrates first, in a `migrate` service
  web, worker and beat wait for: beat no longer exits on a new
  database, its tables not there yet.
- `pytest` in the development image passes whoever owns the mounted
  checkout: the coverage data go to `/tmp`.
- Mail is configured the Django 6.1 way, with `MAILERS`, and still
  with `EMAIL_BACKEND` and the `EMAIL_*` settings on Django 5.2
  (`mail_settings` in `example_project/settings/base.py`). The same
  `EMAIL_*` variables drive production; without `EMAIL_HOST`, mail
  still goes to the log and `check --deploy` still has nothing to say.

## [1.0.0] - 2026-09-25

The example released with django-generic 1.0.0: a small support desk
chosen to show every feature at work.

### Screens
- Tickets, customers, time entries, teams, agents and tags, declared by
  hand in `example/resources.py`: coloured tags, summary pages with
  figures, charts and related tables, inlines, bulk actions, presets.
- Suppliers, equipment and maintenance visits declared with two
  `auto()` lines.
- External services and their incidents, a status API's answer served
  by data resources, with a runbook page per service.
- Pages of their own: a map of the customers and the same as GeoJSON, a
  ticket's timeline.
- Triage and a ticket's hours as grids; the classic server-rendered
  views kept under `/demo/` for comparison.
- *Live updates*: what the connection behind every page carries, each
  frame with what it made happen, and channels of the project's own.

### Running it
- `seed_example` fills the desk with customers, a few hundred tickets,
  time entries, comments, a wiki, a welcome message to everyone and
  three users - `admin`, `viewer` and `guest`, password `demo`.
- Development and production settings, and a Docker stack for each.
- `debug.py`, the server under a debugger in one process, and the VS
  Code configurations for it - server, a command, the tests, a Celery
  worker, and attaching to the development stack in Docker.
