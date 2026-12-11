# Forms and inlines

## The contract

The backend does not render forms. It publishes a **schema** describing
the fields, and the frontend renders it. DRF stays the authority on
everything that matters: field types, writability, required flags,
choices, limits and validation.

`form_overrides` carries presentation only — labels, placeholders,
sections, positions, widget hints, related-object editors. It cannot
make a read-only field writable or relax a validation rule. That
boundary is the point: a form cannot drift away from what the API
actually accepts.

## A minimal form endpoint

```python
from generic.api import FormModelSerializer, ModelFormViewSet


class BookFormSerializer(FormModelSerializer):
    class Meta:
        model = Book
        fields = ("id", "title", "author", "price", "is_available")

    form_sections = (
        {"name": "general", "title": "General", "position": 0},
        {"name": "commercial", "title": "Commercial", "position": 1},
    )

    form_overrides = {
        "title": {"placeholder": "Book title", "position": 0},
        "price": {"section": "commercial"},
        "is_available": {"section": "commercial"},
    }


class BookFormViewSet(ModelFormViewSet):
    serializer_class = BookFormSerializer
    queryset = Book.objects.all()
```

That gives you full CRUD plus:

- `GET  /api/books/form-schema/?mode=create|update|delete`
- `GET  /api/books/{pk}/deletion-preview/`

## The schema

```json
{
  "version": 2,
  "mode": "update",
  "title": "Edit the record",
  "submitLabel": "Save",
  "sections": [
    {"name": "general", "title": "General", "position": 0}
  ],
  "fields": [
    {
      "name": "title",
      "type": "text",
      "widget": "text",
      "label": "Title",
      "required": true,
      "readOnly": false,
      "maxLength": 200,
      "placeholder": "Book title",
      "section": "general",
      "position": 0,
      "width": 12
    }
  ],
  "inlines": [ … ]
}
```

Keys whose value is `None` are omitted, so the payload stays small.
`False`, `0` and `""` are kept — they are meaningful form values.

## Field types

Inferred from the DRF field: `boolean`, `integer`, `decimal`, `float`,
`datetime`, `date`, `time`, `duration`, `email`, `url`, `slug`, `uuid`,
`file`, `image`, `multiselect`, `select`, `json`, `list`, `object`,
`text`.

A relation becomes `select`, a many-relation `multiselect`, and both
carry `"relation": true`.

A `boolean` is a switch with its label beside it, not above. Its box
(`.sf-field--boolean`, on the form and on a stacked inline's card)
keeps a label's room on top, so the switch sits level with the inputs
on its row; on a phone, one field to a row, that room goes.

## Override options

| Key | Meaning |
| --- | --- |
| `enabled: False` | Drop the field from the form |
| `label`, `placeholder`, `helpText` | Text |
| `section`, `position` | Layout |
| `width` | Grid columns out of 12 |
| `widget` | Force a widget: `textarea`, `select`, `json`, `color` (a picker beside the text, which may stay empty)… |
| `multiline: True` | Turn an unbounded text field into a textarea |
| `rows`, `step` | Widget details |
| `relatedEditorView` | Named route to a create/edit page for the target |
| `relatedEditorUrl` | Literal URL, when the route is not reversible |
| `relatedPopupWidth`, `relatedPopupHeight` | Popup size |
| `relatedCreateForward` | Field of the new related record pre-filled with the value of the field this one follows (`forward`) |

`relatedEditorView` must reverse **without** a primary key: the frontend
appends one for edit and uses the bare URL for create. A route that
cannot reverse raises at schema build with a message naming the field,
rather than producing a dead button.

Overrides merge along the MRO, so a subclass restates only what it
changes.

## Adding in a dialog

An *Add* button goes to the add form, by default. With `add_in_dialog`
it opens the form in a dialog over the page instead - the record's
form in a frame (`Generic.dialogs.record`) - and the page reads its
rows again once it is saved:

```python
class EquipmentResource(ModelResource):
    add_in_dialog = True

# or for every resource, settings.py
GENERIC = {"ADD_IN_DIALOG": True}
```

The resource's attribute wins over the setting (`None`, the default,
follows it; the setting is off). It covers every *Add* of the
resource's records:

| Button | Once saved |
| --- | --- |
| The list's *Add ...* | the table reads its page again; an open outline every open level |
| A related table's *Add* on a record's page | the table and its tab's count |
| An outline level's *Add ...* (`docs/outlines.md`) | the parent read again, still open, the records open below it kept so, its count updated |
| The home page's *+* | nothing to read again |

A click with Ctrl, Cmd, Shift or Alt, or a middle click, still opens
the form's page. A button of your own does the same with
`ToolbarItem(..., dialog=True)`, or any link with
`data-record-dialog="<the dialog's title>"`; the page hears
`generic:record-dialog-saved` (`detail.result`: `{saved, id, label}`)
on the link, bubbling.

The form in the dialog is a popup (`?_popup=1&_relation_request=...`):
the resource's form, a [form page](form-pages.md#in-a-dialog) or a
classic `GenericCreateView` tells the dialog what it saved. A view that
redirects a popup keeps the parameters with
`generic.views.keep_popup(request, url)`. A frame the server refuses
falls back to a window, the same way.

The "+" and pencil beside a relation of a form already in a dialog open
another dialog over it, rather than a window behind the page, and
select the record saved there; the first form keeps what was typed.

## Forms that are not a record's

A form writing no model, a few fields of a record on a page of their
own, or several models at once (`ModelsForm`, `FormPart`) is a **form
page**: the same schema and widgets, posted to the page's own address.
See [Form pages](form-pages.md).

## Questions that are not fields

A form may ask something the record does not keep - why a file was
replaced, a confirmation - with `form_extra_fields` on the resource:
DRF fields, placed by `fieldsets` like any field (after the model's
fields when there are none), **write only**, never saved on the
record, and handed to `save_model`:

```python
from rest_framework import serializers


class DocumentResource(ModelResource):
    fieldsets = ((None, {"fields": ("title", "file", "version_note")}),)
    form_extra_fields = {
        "version_note": serializers.CharField(
            label=_("Change note"), required=False, allow_blank=True
        )
    }

    def save_model(self, request, serializer, change):
        note = serializer.extra_values.get("version_note", "")
        document = serializer.save()
        record_version(document, comment=note)
        return document
```

`serializer.extra_values` holds the validated answers; the record is
created or updated without them. They are left out of the summary
page's default sections and never sent back. A name that is a field of
the model, or a value that is not a DRF field, raises
`ImproperlyConfigured`.

## Relations that follow another field

A relation whose options depend on another field of the form - the
contacts of the customer chosen, the agents of the team - is declared
with `forwards` on the resource:

```python
from generic.sites import Forward


class TicketResource(ModelResource):
    forwards = (Forward("assignee", on="team", lookup="team"),)
```

- **The options.** Each search of `assignee`'s autocomplete sends the
  value `team` holds (its control's, or the record's when the reader
  may not change it), and the autocomplete offers only the agents whose
  `team` matches. With no team chosen, every agent is offered. The
  labels of values already held are not narrowed.
  The resource's own autocomplete does it, and so does an
  `AutocompleteView` named by an `autocompleteUrl` override.
- **A change.** When `team` changes, the form empties `assignee`
  (`clear=False` keeps it); a field following `assignee` is emptied in
  turn.
- **A save.** The pair is checked by the serializer, so the form, a
  table's or an outline's cell, a bulk edit and an import all keep to
  it: a value that is not one of the options of the `on` it is saved
  with is refused ("Not one of the choices for this team."). When
  `on` alone changes - a cell moving the ticket to another team - a
  value it no longer allows is emptied, as the form empties it, if the
  field may be empty and `clear` is set. A record saved before the
  rule is left alone until one of the two changes.

| Argument | Meaning |
| --- | --- |
| `field` | The relation whose options narrow |
| `on` | The field of the same form they follow |
| `lookup` | Path on the options' model matched against `on`'s value (its key, for a relation) |
| `filter` | `filter(queryset, value, request)` returning the options, for a rule a lookup cannot say; one of `lookup` and `filter` |
| `model` | The options' model when `field` is a plain key whose autocomplete `form_overrides` names (`autocompleteUrl`), so that a save is checked too |
| `clear` | Empty `field` when `on` changes (True) |

The "+" beside `field` adds an option of the `on` chosen with the
`relatedCreateForward` override, naming the new record's field to
pre-fill with `on`'s value (the add form reads it from the query
string); with nothing chosen in `on`, it asks for it first:

```python
class TicketResource(ModelResource):
    forwards = (Forward("assignee", on="team", lookup="team"),)
    form_overrides = {"assignee": {"relatedCreateForward": "team"}}
```

```python
def tasks_of_project(queryset, value, request):
    """A project's tasks, kept in another database."""
    project = Project.objects.filter(pk=value).first()
    return queryset.filter(project_id=project.board_id if project else None)


class MilestoneResource(ModelResource):
    form_overrides = {
        "board_task": {"relation": True, "autocompleteUrl": TASKS_URL},
    }
    forwards = (
        Forward("board_task", on="project", filter=tasks_of_project,
                model=Task),
    )
```

The browser names the form and the field (`forward_from`,
`forward_field`, `forward_value`); what is filtered on is declared on
the resource, never sent. A request naming a form the reader may
neither add to nor change, or a field nobody declared, is not
narrowed. A table cell's own autocomplete is not narrowed: the save
holds it to the rule.

## Sections

A field whose `section` names an undeclared section would silently
vanish from the rendered form, so `get_form_schema()` raises instead:

```
RuntimeError: BookFormSerializer places fields in undeclared sections:
nowhere. Declare them in form_sections.
```

## Tabular inlines

```python
class BookFormViewSet(ModelFormViewSet):
    serializer_class = BookFormSerializer
    queryset = Book.objects.all()

    inline_form_definitions = (
        InlineFormDefinition(
            name="chapters",
            serializer_class=ChapterFormSerializer,
            related_name="chapters",   # reverse manager on Book
            parent_field="book",       # FK on Chapter
            title="Chapters",
            min_rows=1,
            max_rows=20,
        ),
    )
```

`GET /api/books/{pk}/` then embeds the rows, and a write carries them
back:

```json
{
  "title": "Emma",
  "_inlines": {
    "chapters": [
      {"id": 1, "title": "Volume One"},
      {"id": 2, "_delete": true},
      {"title": "Volume III", "position": 3}
    ]
  }
}
```

A row with an `id` is updated, one without is created, one flagged
`_delete` is removed. A collection **absent** from the payload is left
alone entirely — a partial update need not resend rows it does not
touch.

### What is guaranteed

- **All or nothing.** Everything runs in one transaction. A rejected
  row rolls the parent change back with it.
- **No reparenting.** The parent link is never taken from the payload;
  whatever the client sends is overwritten with the real parent.
- **No cross-parent access.** A row `id` is looked up only among the
  rows belonging to *this* parent. An id from elsewhere is reported as
  "Row not found", not applied.
- **Deletions free their slots.** Removals are executed before the
  remaining rows are validated, so one request can delete the row
  holding a unique position and create another in its place.

### Definition options

| Option | Default | Meaning |
| --- | --- | --- |
| `primary_key` | `"id"` | Field identifying an existing row |
| `position` | `0` | Order among inlines |
| `extra` | `0` | Blank rows the client pre-renders |
| `min_rows`, `max_rows` | `0`, `None` | Enforced server-side |
| `can_add`, `can_delete` | `True` | Enforced server-side |
| `add_label`, `delete_label` | | Button text |
| `form_overrides` | `{}` | Presentation, on top of the serializer's |

### Error shape

Errors are addressed by collection and row index:

```json
{
  "_inlines": {
    "chapters": {
      "1": {"title": ["This field may not be blank."]},
      "_errors": ["At most 5 row(s) are allowed."]
    }
  }
}
```

`_errors` holds problems belonging to the collection rather than to one
row.

An inline's schema carries `changeUrl` (`"/shop/reference/{id}/change/"`)
and `recordUrl` (`"/api/shop/reference/{id}/"`) when its model has
pages on the site the reader may see: each row opens the first in a
popup window (`_popup=1`), and reads the second again once the popup
reports the record saved.

## Deletion preview

`GET /api/books/{pk}/deletion-preview/` reports what a deletion would
take with it, using Django's own cascade collector:

```json
{
  "canDelete": false,
  "object": {"model": "testapp.publisher", "id": "1",
             "label": "Gallimard"},
  "nested": [ … ],
  "protected": [{"model": "testapp.book", "label": "Emma", …}]
}
```

`canDelete` is `false` when a `PROTECT` or `RESTRICT` relation stands in
the way, so the confirmation dialog can say why instead of failing on
submit.

The cascade crosses models, and whoever may delete a book is not
thereby allowed to read everything hanging off it. A record of a model
the reader may neither view nor change is counted but not named: its
node keeps `model` and `modelLabel`, with `"id": null`, `"label": ""`
and `"hidden": true`. Override `may_name_in_deletion(request, record)`
on the viewset for another rule. On a site, the endpoint asks the
resource's delete permission - on the record too - and a record with
pages of its own is named by its resource's `has_view_permission`.

## Files

A model's `FileField` (and `ImageField`) is a field of the generated
form like any other: declared on the model, listed in `fields` or a
fieldset, and the form offers to choose a file, replace it or remove
it. Nothing is served from `MEDIA_URL`: a file is downloaded through
the record's own endpoint, which checks who asks.

```python
# models.py
attachment = models.FileField(
    _("attachment"),
    upload_to="tickets/%Y/%m/",
    blank=True,                       # may be removed
    validators=[FileExtensionValidator(["pdf", "png", "jpg", "txt"])],
)

# settings.py
MEDIA_ROOT = BASE_DIR / "media"       # where files are written; no MEDIA_URL
GENERIC = {"FILE_MAX_SIZE": 10 * 1024 * 1024}    # the default, in bytes
```

### What the form shows

In the schema, a file field has `type` `"file"` (or `"image"`) and two
keys more:

| Key | From |
| --- | --- |
| `accept` | The `FileExtensionValidator` of the model field (`".pdf,.png,.jpg,.txt"`); `"image/*"` for an image field without one; absent otherwise |
| `maxSize` | `GENERIC["FILE_MAX_SIZE"]`, in bytes |

The record's value - in the form's `GET`, a table cell, the summary
page - is an object, or `null` when the field is empty:

```json
{"name": "invoice.pdf", "url": "/api/example/ticket/7/files/attachment/", "size": 48213}
```

The widget shows the current file as a link to that `url`, with its
size; a *Choose a file* / *Replace* button - a real `<label>` over the
native `<input type="file" accept="...">`, which stays reachable by the
keyboard; *Remove* when the field may be empty (`blank=True`); the
chosen file's name and size before saving, and *Cancel* to drop it. A
file over `maxSize`, or outside `accept`, is refused at once, under
the field, before anything is sent - and by the server again.

### What is sent

Without a new file, the form sends JSON, exactly as before - a file
nobody touched is left out, and the API keeps it. With one, it sends
`multipart/form-data`:

| Part | Holds |
| --- | --- |
| `_payload` | The JSON body a form without files would have sent - the inline rows (`_inlines`) included, the files left out |
| `<field>` | One part per chosen file, named by its field |

`generic.api.parsers.MultiPartJSONParser` puts them back together: the
request's data is the payload, a plain dict, with each file under its
field - so a many-to-many, a JSON field or the inline rows arrive
exactly as JSON would carry them. A request without `_payload` is plain
multipart, as DRF parses it, and still works (`_inlines` then travels
as a JSON string). Every resource endpoint and `ModelFormViewSet`
reads JSON, `_payload` multipart and HTML forms
(`generic.api.viewsets.FORM_PARSERS`).

A removed file travels in the JSON as `"attachment": null`: a field
whose model field is `blank=True` accepts `null` (or `""`) and stores an
empty name; a required one refuses it with a 400. The size is checked
against `FILE_MAX_SIZE` ("The file is too large: at most 10 MB."), and
the model field's validators apply as usual - an extension outside the
`FileExtensionValidator` is a 400 under the field.

### The download

```
GET api/<app>/<model>/<pk>/files/<field>/        site:api_<app>_<model>-file
```

- The record is read through the resource's queryset: its view
  permission and its row restrictions (`get_queryset`) apply - 403
  without the permission, 404 for a record out of reach.
- `<field>` must be a file field the resource shows this reader - in
  its form, its summary page (sections and figures) or its list;
  `resource.get_file_fields(request)` says which. Anything else, an
  empty field and a file the storage no longer holds are a 404.
- `resource.may_download(request, obj, field)` may refuse a reader a
  file the record still shows them (default: allowed) - a draft kept
  for its authors, say. Refused, the download is a 404, and the summary
  page and the tables draw the name without a link.
- With `access_log = True` on the resource, every download is written
  in the access log, with the file's name ([Trash and access
  log](trash.md#the-access-log)).
- The file is opened through the field's own storage - any storage,
  not only the file system - and answered with `FileResponse`, its
  type guessed from its name (`application/octet-stream` otherwise).
- A PNG, JPEG, GIF or WebP image is shown in the browser (`inline`);
  everything else is `attachment; filename=...`, with the RFC 6266
  form for a name outside ASCII. The name is the stored one - which
  the storage may have suffixed to keep two files apart - unless
  `resource.get_download_name(request, obj, field)` gives another:
  the name the file was sent with, kept on the record. The type is
  always read from the stored name. An HTML page or an SVG is **never**
  shown: an uploaded file must not run script in the site's origin.
- Every answer, refusals included, carries `X-Content-Type-Options:
  nosniff` and `Content-Security-Policy: sandbox`.

In a table, a file column draws the name as a link to the download
(its `size` is left `null`: asking the storage would be a request per
row on a remote one); an export writes the name.

### Keeping files

`MEDIA_ROOT` is where files are written, and has to be set:
`manage.py check` warns `generic.W010` when a registered model has a
file field and it is empty - files would land relative to whatever
directory the server started in. Back it up with the database
([deployment](deployment.md#backups)).

A file that is **replaced or removed is not deleted** from the
storage: the record's history keeps versions naming it, and restoring
one of them must find its file. Clean the storage yourself, knowingly,
if it matters.

### What files do not do

- **Grids**: a file field in `editable_fields` raises
  `ImproperlyConfigured` - a cell writes JSON; a file is chosen on the
  record's form.
- **Imports**: a file field is not importable (`Import(fields=...)`
  naming one raises); a spreadsheet cell cannot hold a file.
- **Inline rows**: a file field of an inline is shown, read-only, with
  its link - rows travel inside the parent's JSON, where no file can.
  Choose the file on the row's own form.
