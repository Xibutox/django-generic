# Outlines

A supplier, the equipment bought from it, the maintenance visits of
each piece: three tables, three pages. Or one view, where each supplier
has an arrow to its equipment and each piece of equipment an arrow to
its visits, every level corrected where it stands.

An outline is declared on the resource of the top level, by the
relations to walk down. The list page then gets an **Outline** button
in its table's toolbar: pressed, the table's rows make way for the
outline, drawn like a [tree](trees.md), and the table's search, filters
and order still choose its first level.

```python
from generic.sites import auto

# Each name is a relation of the level above: suppliers > equipment >
# maintenance visits.
auto(Supplier, related=("equipment",), outline=("equipment", "maintenances"))
```

```python
from generic.sites import Level, ModelResource, Outline, register

@register(Customer)
class CustomerResource(ModelResource):
    list_display = ("name", "segment", "account_manager", "ticket_count")
    outline = Outline(
        Level("tickets", columns=("reference", "title", "assignee", "priority")),
        Level("time_entries", columns=("spent_on", "agent", "hours", "note")),
        title=_("Tickets and time"),
        columns=("name", "segment", "account_manager", "ticket_count"),
    )
```

![The suppliers' outline](screenshots/outline.png)

## What it shows

- **The first level is the table's rows.** The same search box, filter
  chips, presets and order: change them and the outline follows. The
  count above it is the table's.
- **Each record has an arrow to its records of the next level**, and
  their number beside its name. Nothing is fetched before it is
  unfolded: a level is one request, the first `page_size` records (25)
  with *Show more* for the next ones, so a supplier with a thousand
  pieces of equipment opens as fast as one with three.
- **Each level is drawn with its own resource's columns**, with the
  renderers of its own table - tags, dates, yes and no, links to the
  records a row points at. A heading row names the level and its
  columns above its first record; the first column sits beside the
  arrow, and links to the record's page. The icon at the end of each
  row opens it too.
- **Under each unfolded level, *Add …***, when the level is reached by
  a foreign key and the reader may add its records: the add form, the
  parent filled in, back to the list once saved. A record holding
  nothing yet unfolds too, so its first record is added the same way
  (*Nothing here.*, then *Add …*); for a reader who may not add, it
  stays a leaf.
  With the level's resource's `add_in_dialog` (docs/forms.md), the form
  opens in a dialog over the outline instead: once saved, the parent is
  read again - still open, the records open below it kept so - and its
  count follows.
- **Kept**: the outline is remembered for the table (in the browser,
  and in the address as `?outline=1`, so a link opens it). *Collapse
  all* folds everything, *Refresh* reads every open level again; a
  record changed elsewhere refreshes the levels open on screen (live
  updates), unless the reader is in the middle of typing.
- **A level at once.** *Expand first level* unfolds every record of
  the first level shown; the button then reads *Expand next level*, and
  each press unfolds the next level of every row shown, until nothing
  is left (it is then greyed out). The records are asked for together -
  one request for up to 25 of them (`parents=`), in the order they are
  drawn, so the rows on screen come first - each with its first
  `page_size` records and *Show more* for the rest. One press unfolds
  at most 50 records; a level holding more takes another press. A
  record unfolded before and folded again comes back without a request.
- **The keyboard** walks it as it walks a tree: up and down, right to
  unfold, left to fold or go up, Enter to open the record.

## Several relations a level

A record may unfold into more than one relation: a project into its
architecture, an architecture into its milestones *and* its platforms,
each platform into its own milestones. The level names its relations
in `children`, and they are drawn below each record in that order -
each one headed by its name and columns, its records, its *Show more*
and its *Add ...*:

```python
outline = Outline(
    Level(
        "architectures",
        children=(
            Level("milestones", title=_("Architecture milestones")),
            Level("platforms", children=(
                Level("milestones", title=_("Platform milestones")),
            )),
        ),
    ),
)
```

```
Project
└── Architecture
    ├── Architecture milestones
    └── Platforms
        └── Platform milestones
```

Each relation is a level of its own: its columns, its title, its
colour, `editable`, `position` and the permissions of its resource, as
for any level; its *Add* opens in a dialog when its resource says
`add_in_dialog`. A record's arrow counts the records of all its
relations; a relation with nothing in it and nothing to add is left
out. *Expand next level* unfolds every relation of the rows shown, one
request a relation for up to 25 records.

`Outline("a", "b")` stays what it was - a chain, each level below the
one before; the last level of a chain may have `children`. For the top
itself to unfold into several relations, `Outline(children=("tickets",
"invoices"))` - a chain or `children`, not both. Five levels deep at
most, twenty relations in all; the same relation twice below one level
is refused.

In the example, a customer's tickets unfold into their time entries,
then their comments:

```python
outline = Outline(
    Level(
        "tickets",
        columns=("reference", "title", "assignee", "priority", "due_on"),
        children=(
            Level("time_entries", columns=("spent_on", "agent", "hours", "note")),
            Level("comments", columns=("author", "body", "created_at")),
        ),
    ),
    title=_("Tickets and time"),
)
```

## Editing in place

The outline has an **Edit** button when some of its cells may be
written by this reader. Pressed, every such cell becomes its control,
written as a [grid](editable.md) writes it:

- which cells: the level resource's `editable_fields` among the
  columns shown, and only those this reader may change - the
  resource's change permission, `field_permissions`, `can_edit_column`;
- how: the control the form would have used, one `PATCH
  api/<app>/<model>/<pk>/cells/` a cell, through the level resource's
  `save_editable` - validated by its form serializer, refused under the
  cell with the reason;
- the answer is the whole row, which updates the cells around it.
- If a cell write creates a sibling row, its response can include
  `_outline_created` with the new primary key. The affected section
  refreshes through that row once other edits can safely be replaced.

*Stop editing* puts the values back. A page opened as the list's grid
(`?edit=1`, below) opens its outline in edit mode too.

When a column does not apply to a particular record, its row serializer
can include `_outline_hidden`, a list of column names. Those cells are
empty in both reading and editing and update when a saved row changes.
This only controls the outline's display: enforce write restrictions
separately, for example with `can_edit_column`.

A long text is a textarea in its cell, written when it is left, and as
tall as what it holds plus one line to write on: one line when empty,
two for a line of text, three for two - lines the cell's width wraps
count too. A level
that names no columns shows its long texts after its visible columns -
with `auto()`, a model's `TextField`s are in its list, hidden at first,
so a comment's body is there and written in place with nothing
declared. In edit mode, the icon at the end of a row turns into a
pencil, *Edit in a dialog* - as does a record's name when it is not a
control itself - and opens its **whole form in a dialog** over the
outline, for what its row does not
show: a text the list leaves out, its own inlines, its files. Saved
there, its level is read again; the outline stays where it was. The
dialog is the form's popup (`?_popup=1`), the one a relation's pencil
opens, in a frame of the page: offered to readers with the change
permission on the level's model. That popup answers
`X-Frame-Options: SAMEORIGIN`, and `Content-Security-Policy:
frame-ancestors 'self'` when the site sends no policy of its own - the
browser reads that one first, so a second `X-Frame-Options` added in
front of Django (a proxy, a middleware: *conflicting values, falling
back to deny*) does not refuse it. A frame refused all the same opens
the form in a window of its own instead, which answers the outline the
same way.

### Opening records in a dialog, edit mode or not

A level whose records are read and changed in their form more than in
their cells - a time entry's note, a task's details - says
`open_in_dialog=True`: the first column's link and the icon at the end
of each row open the record's form in the dialog without the *Edit*
button, for readers with the change permission on its model (others
follow the link to its page). Once saved, the record's section is read
again - the records open in it stay open, and so do the record's own
relations that were open - and the record keeps the focus. The level
need not be editable in place: `Level("tasks", editable=False,
open_in_dialog=True)` opens its forms all the same. Off by default;
`Outline(open_in_dialog=True)` does the same for the top level.

```python
outline = Outline(
    Level("tickets", children=(
        Level("time_entries", open_in_dialog=True),
        "comments",
    )),
)
```

The rows alternate their colour as a table's do, counted down the
page whatever their level.

## Each model its colour

The records of each level are marked with their model's colour: a bar
before the first column of its rows, its heading and its foot, a light
wash over its records, and the level's name in the heading. A customer,
its tickets and their time entries are three colours, so a ticket is
told from a time entry at a glance however deep the outline is open.

![Customers, tickets and time entries, each its colour](screenshots/outline-colours.png)

Nothing to declare: the models get the colours of the palette in turn
(the one choices' tags get with `auto()`), top first; a model reached
twice - authors > documents > authors - keeps the colour it was given.
To choose:

```python
outline = Outline(
    Level("tickets", color="#7c3aed"),     # any CSS colour
    Level("time_entries", color=False),    # this level, none
    color="teal",                          # the top level's
)

outline = Outline("tickets", "time_entries", colors=False)  # none at all
```

A colour that is not one (`"red; display: none"`) is refused at
registration. The wash is light enough for the stripes, the tags and
the controls of edit mode to read through it, in either theme.

Each row, heading and foot also names its level in
`data-outline-level` (the relation's name, `""` for the top level and
the column headings), so a stylesheet or a test can pick one level out:
`.outline-table tr[data-outline-level="tickets"]`.

`auto()` works `editable_fields` out (see below), so an `auto` outline
is editable without a word more. On a hand-declared resource the
levels are as editable as their resources say.
`Outline(..., editable=False)`, or `Level(..., editable=False)` for one
level, reads only.

## Putting records in order

Records that keep an order of their own among their parent's - the
comments of a ticket, the lines of a bill of materials - are dragged
into another, in edit mode, by the handle before their first column (or
moved with Alt and the up and down arrows). The order is an integer
field of the application's model:

```python
class TicketComment(models.Model):
    ticket = models.ForeignKey(Ticket, related_name="comments", ...)
    body = models.TextField()
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ("position", "pk")
```

Nothing more to declare: a level whose ordering starts with an
ascending integer field - its resource's `ordering`, else the model's,
the key back up to the parent aside - is put in order by it.
`Level("comments", position="rank")` names another field,
`position=False` keeps the level as it is. Only a level reached by a
foreign key: a record shared by several parents has no place of its
own among one's.

A move writes the positions the parent's records already had, given out
again in the new order (1, 2, 3... when some were shared), and only
those whose place changed - each one saved, so history and live updates
follow, and each one asked to the level's resource: the change
permission on the record, the field neither read only nor locked by
`field_permissions`. A position unique among a parent's records is
fine: the records moved step out of the way first.

`POST api/<app>/<model>/outline/move/` with `{"level": 1, "parent":
<key>, "id": <key>, "before": <key>}` (or `"after"`, or neither for
last) answers the new order.

## Declaring it

`outline` on a resource takes relation names - a tuple, or one name -
or an `Outline`:

| `Outline(...)` | Default | Means |
| --- | --- | --- |
| `*levels` | | the levels below the top, a chain, each below the one before: relation names, or `Level(...)` |
| `children` | | in place of `*levels`: the relations the top unfolds into side by side |
| `title` | "Outline" | the button's label and the outline's name |
| `columns` | the list's visible columns | the top level's columns, by name |
| `page_size` | `25` | records per request when a level unfolds (1 to 200) |
| `editable` | `True` | `False`: nothing edited at any level |
| `max_columns` | `6` | columns a level shows at most, when none are named |
| `icon` | `account_tree` | the button's icon |
| `color` | the palette's | the top level's rows' colour, a CSS colour; `False`: none |
| `colors` | `True` | `False`: no level coloured |
| `open_in_dialog` | `False` | the top level's records open in a dialog, edit mode or not, as `Level`'s |

| `Level(...)` | Default | Means |
| --- | --- | --- |
| `name` | | the relation reaching the level from the level above |
| `columns` | the level's visible list columns, without the one pointing back up, then its long texts hidden in the list | its columns, by their names in the level resource's `list_display`; the first beside the arrow |
| `title` | the model's plural name | the heading above its records |
| `editable` | `True` | `False`: this level read only |
| `position` | the integer field its ordering starts with | the field keeping the records in order among their parent's, dragged in edit mode; `False`: none |
| `color` | the palette's next one for a model not seen above | its rows' colour, a CSS colour; `False`: none |
| `children` | the next level of the chain | the relations each record unfolds into, side by side in this order: names or `Level(...)` |
| `open_in_dialog` | `False` | `True`: its records' form opens in a dialog over the outline, edit mode or not, their section read again once saved ([above](#opening-records-in-a-dialog-edit-mode-or-not)) |

A name is what `related` takes ([auto](auto.md#related-rows-the-one-thing-to-say)):
a reverse foreign key's `related_name` or a many-to-many, either side.
Five levels at most below the top, twenty relations in all.

Checked at registration: each name must be a relation of the model
above holding several records - a misspelt one names the relations
there are. The levels' resources may be registered later: a level
whose model is not registered, or a column its list does not have,
raises `ImproperlyConfigured` when the outline is first drawn. With
`auto()`, the models of the levels nobody registered get pages worked
out from them, out of the navigation, as `related` models do.

## Who sees what

- Each level's records come from **its resource's** `get_queryset(request)`:
  its teams, its trash, its own rules - never a record its list would
  not show.
- The outline goes **as far down as the reader may view**: without the
  view permission on the visit model, the equipment has no arrow, and
  its endpoint answers 404 for that level. With nothing to unfold below
  the top, there is no button. A relation out of sight leaves its
  siblings: a reader who may not view the time entries still unfolds a
  ticket into its comments.
- Columns are each level's table columns as **this reader** sees them
  (`field_permissions`).
- Writing asks each record's resource, as any grid does; the endpoint
  checks again.

## The endpoint

`GET api/<app>/<model>/outline/` - one page of one level:

| Parameter | |
| --- | --- |
| `level` | `0`, the top (default), or a level's number: the levels are numbered top first, each before the relations below it (`index` in the page's configuration; a chain's are 0, 1, 2...) |
| `parent` | below the top: the key of the record unfolded, a record of the level above |
| `offset`, `limit` | the page (`limit` ≤ 200, default `page_size`) |
| `filters`, `search`, `ordering` | the top level: the table's, applied by its own backends |

```json
{"level": 1, "total": 9, "offset": 0, "limit": 25,
 "items": [{"id": "12", "url": "/example/equipment/12/", "children": 2,
            "row": {"_pk": 12, "name": "MacBook Air 13", "kind": "laptop", "...": "..."}}]}
```

Each `row` is the level resource's own table row - what its renderers
and its cells read; `children` counts the records of the next level the
reader may see. A level unfolding into several relations adds
`counts`, one a relation in order (`"children": 5, "counts": [2, 3]`). 404 for a level the reader may not view, a parent they
may not see, or a list without an outline; 400 for a parameter that is
not a number or a missing `parent`.

## On a record's page

A record's tab of related rows ([`RelatedTable`](sites.md)) gets the
same **Outline** button, its first level being the tab's rows - the
record's - and every level below editable as on the list:

```python
class TeamResource(ModelResource):
    related_tables = (
        # Each of the team's tickets unfolds into its time entries.
        RelatedTable("tickets", outline=("time_entries",)),
    )
```

`outline` takes what a resource's does (names, or `Outline(...)`),
walked down from the related model; `False` offers no button. Left out,
the tab finds it by itself:

1. **The record's own outline, below this relation.** A supplier's
   outline is `("equipment", "maintenances")`: on a supplier's page,
   the *Equipment* tab unfolds into the visits, with the columns the
   outline gives them. Nothing to declare - `auto` included.
   When the record unfolds into several relations, each tab takes
   what is below its own - a customer's *Tickets* tab unfolds into the
   time entries and the comments.
2. **Else the related resource's outline**, if it declares one.

The column pointing back at the record is left out of the first level,
as the tab leaves it out of its table. *Add ...* comes back to the
record's page, on the tab. The choice is remembered per tab, not in the
page's address, which several tabs share. The endpoint is the related
resource's `outline/`, with the tab's `_related` parameter: the first
level is the record's rows, and the levels below those of that tab's
outline. A misspelt level is refused when the related tables are first
resolved.

## The list's own Edit button

A list may also be corrected where it is, as a [grid](editable.md):
`list_editable = "toggle"` keeps the list a list and puts an **Edit**
button in its toolbar. Pressed, the page comes back as the grid of the
resource's `editable_fields` (`?edit=1`, the filters kept); *Stop
editing* brings the list back. The button is there for readers who may
write at least one of those cells.

`auto()` declares it: it works out `editable_fields` - the list's
columns that are the model's own fields on its form, never a file, a
key, a read-only field or a state field - and sets `list_editable =
"toggle"`. Both are declarations like any other: `auto(Supplier,
editable_fields=("country",))`, or `list_editable=False` for no button.

## In the example

- *Suppliers* (`auto`): the outline unfolds into equipment, then
  maintenance visits, every level editable; *Edit* turns the list into
  its grid.
- A supplier's page: its *Equipment* tab unfolds into the visits (the
  supplier's outline, below the equipment). A customer's *Tickets* tab
  into their time entries; a team's *Tickets* tab too, declared on the
  tab (`RelatedTable("tickets", outline=("time_entries",))`).
- *Tickets* (by hand): *Conversation* unfolds each ticket into its
  comments, their text written in place, dragged into another order
  (`TicketComment.position`), each one opened in a dialog.
- *Customers* (by hand): *Tickets and time* unfolds into each
  customer's tickets, then each ticket into two relations side by side,
  its time entries and its comments, with the columns named per level; the ticket's assignee, priority and due date and the time
  entry's date, agent, hours and note are the editable ones - what
  those resources declare. A time entry opens in a dialog, edit mode
  or not (`open_in_dialog=True`).
- Every outline colours its levels by model, nothing declared: a
  customer blue, its tickets green, their time entries amber.
