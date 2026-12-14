"""A list's outline, and its Edit button, in the browser.

The suppliers' list unfolds into their equipment, and each piece of
equipment into its maintenance visits (``auto(Supplier, ...,
outline=("equipment", "maintenances"))``); the list itself has an
*Edit* button turning it into a grid.
"""

from __future__ import annotations

import re

import pytest
from playwright.sync_api import expect

from example.models import Equipment, Maintenance, Supplier

pytestmark = pytest.mark.browser

LIST = "/example/supplier/"


@pytest.fixture
def stock(transactional_db):
    acme = Supplier.objects.create(name="Acme", country="France")
    Supplier.objects.create(name="Bolt", country="Spain")
    laptop = Equipment.objects.create(
        name="Laptop", serial_number="L-1", supplier=acme
    )
    Equipment.objects.create(name="Screen", serial_number="S-1", supplier=acme)
    Maintenance.objects.create(equipment=laptop, description="Battery")

    return {"acme": acme, "laptop": laptop}


def rows(page, depth):
    return page.locator(f"tr.outline-row[data-depth='{depth}']")


def unfold(page, depth, text):
    row = rows(page, depth).filter(has_text=text)
    row.locator(".tree-row__toggle").click()

    return row


def test_the_list_unfolds_level_after_level(page, admin, sign_in, stock):
    sign_in(admin)
    page.goto(LIST)

    page.locator(".dt-outline-toggle").click()

    # The table's rows make way for the outline.
    expect(page.locator(".dt-outline")).to_be_visible()
    expect(page.locator("#datatable")).to_be_hidden()
    expect(rows(page, 0)).to_have_count(2)
    expect(page.locator(".outline-table thead tr")).to_have_attribute(
        "data-outline-level", ""
    )
    expect(rows(page, 0).first).to_have_attribute("data-outline-level", "")

    unfold(page, 0, "Acme")
    expect(rows(page, 1)).to_have_count(2)
    expect(page.locator(".outline-head").first).to_contain_text("Equipment")
    expect(page.locator(".outline-head").first).to_have_attribute(
        "data-outline-level", "equipment"
    )
    expect(rows(page, 1).first).to_have_attribute(
        "data-outline-level", "equipment"
    )

    unfold(page, 1, "L-1")
    expect(rows(page, 2)).to_contain_text("Battery")
    expect(page.locator(".tree-row--foot").first).to_contain_text(
        "Add maintenance visit"
    )

    # The table's search narrows the first level.
    page.locator(".dt-toolbar__search input").fill("bolt")
    expect(rows(page, 0)).to_have_count(1)
    expect(rows(page, 0)).to_contain_text("Bolt")

    # Remembered, and back to the table.
    page.reload()
    expect(page.locator(".dt-outline")).to_be_visible()
    page.locator(".dt-outline-toggle").click()
    expect(page.locator("#datatable")).to_be_visible()


def test_a_record_without_children_takes_a_first_one(
    page, admin, sign_in, stock
):
    """A row holding nothing yet still unfolds where the level below
    can be added to: its foot offers the first record."""
    screen = Equipment.objects.get(serial_number="S-1")
    sign_in(admin)
    page.goto(LIST + "?outline=1")

    unfold(page, 0, "Acme")
    row = unfold(page, 1, "S-1")
    expect(row.locator(".tree-row__count")).to_be_hidden()
    foot = page.locator(".tree-row--foot[data-depth='2']")
    expect(foot).to_contain_text("Nothing here.")
    expect(foot).to_have_attribute("data-outline-level", "maintenances")
    add = foot.get_by_role("link", name="Add maintenance visit")
    expect(add).to_have_attribute("href", re.compile(f"={screen.pk}"))

    # Folded again, and a supplier without equipment too.
    row.locator(".tree-row__toggle").click()
    expect(page.locator(".tree-row--foot[data-depth='2']")).to_have_count(0)
    unfold(page, 0, "Bolt")
    expect(
        page.locator(".tree-row--foot[data-depth='1']").get_by_role(
            "link", name="Add equipment"
        )
    ).to_be_visible()


def test_a_reader_cannot_unfold_an_empty_record(page, viewer, sign_in, stock):
    sign_in(viewer)
    page.goto(LIST + "?outline=1")

    toggle = rows(page, 0).filter(has_text="Bolt").locator(".tree-row__toggle")
    expect(toggle).to_be_disabled()


def test_a_level_unfolds_at_once(page, admin, sign_in, stock):
    """*Expand first level*, then *Expand next level*: one request a
    level, whatever the number of rows unfolded."""
    bolt = Supplier.objects.get(name="Bolt")
    Equipment.objects.create(name="Phone", serial_number="P-1", supplier=bolt)
    sign_in(admin)
    page.goto(LIST)
    page.locator(".dt-outline-toggle").click()
    expect(rows(page, 0)).to_have_count(2)

    asked = []
    page.on(
        "request",
        lambda request: "/outline/" in request.url
        and asked.append(request.url),
    )
    expand = page.locator(".dt-outline-expand")
    expect(expand).to_contain_text("Expand first level")

    expand.click()
    expect(rows(page, 1)).to_have_count(3)
    expect(expand).to_contain_text("Expand next level")
    assert len(asked) == 1 and "parents=" in asked[0]

    # Only the laptop holds visits: the screen and the phone stay leaves.
    expand.click()
    expect(rows(page, 2)).to_contain_text("Battery")
    expect(expand).to_be_disabled()
    expect(expand).to_contain_text("Expand next level")
    assert len(asked) == 2

    page.get_by_role("button", name="Collapse all").click()
    expect(rows(page, 1)).to_have_count(0)
    expect(expand).to_contain_text("Expand first level")
    expect(expand).to_be_enabled()

    # Unfolded before: shown again without asking.
    expand.click()
    expect(rows(page, 1)).to_have_count(3)
    assert len(asked) == 2


def test_a_cell_is_written_where_it_stands(
    page, admin, sign_in, stock, console
):
    # The refused serial number below is a 400, on purpose.
    console.allow(400, "/api/example/equipment/")
    sign_in(admin)
    page.goto(LIST + "?outline=1")

    unfold(page, 0, "Acme")
    page.locator(".dt-outline-edit").click()

    # The level in the name's order: the laptop first.
    laptop = rows(page, 1).first
    laptop.locator("select").first.select_option("other")

    expect(laptop.locator("td.is-saving")).to_have_count(0)
    page.wait_for_function(
        "() => !document.querySelector('.outline-table td.is-saving')"
    )
    expect(laptop.locator("td.is-invalid")).to_have_count(0)
    page.wait_for_timeout(300)
    assert Equipment.objects.get(pk=stock["laptop"].pk).kind == "other"

    # Refused: said under the cell, nothing written.
    serial = laptop.locator("input.input").nth(1)
    expect(serial).to_have_value("L-1")
    serial.fill("")
    serial.press("Enter")
    expect(laptop.locator(".cell-editor__error")).to_be_visible()
    assert Equipment.objects.get(pk=stock["laptop"].pk).serial_number == "L-1"

    # Back to reading: the values, not the controls.
    page.locator(".dt-outline-edit").click()
    expect(laptop.locator("select")).to_have_count(0)
    expect(laptop).to_contain_text("Other")


def test_a_row_can_hide_a_cell_in_reading_and_editing(
    page, admin, sign_in, stock
):
    def visibility(row):
        row["_outline_hidden"] = ["country"] if row["name"] == "Acme" else []

    def respond(route):
        response = route.fetch()
        data = response.json()
        if "/outline/" in route.request.url:
            for item in data.get("items", []):
                visibility(item["row"])
        elif (
            route.request.method == "PATCH" and "/cells/" in route.request.url
        ):
            visibility(data)
        route.fulfill(response=response, json=data)

    sign_in(admin)
    page.route("**/api/example/supplier/**", respond)
    page.goto(LIST + "?outline=1")

    acme = rows(page, 0).first
    bolt = rows(page, 0).nth(1)
    expect(acme.locator("td").nth(4)).to_be_empty()
    expect(bolt.locator("td").nth(4)).to_contain_text("Spain")

    page.locator(".dt-outline-edit").click()
    expect(acme.locator("td").nth(4).locator("input")).to_have_count(0)
    expect(bolt.locator("td").nth(4).locator("input")).to_have_count(1)

    name = acme.locator("td").first.locator("input")
    name.fill("Acme changed")
    name.press("Enter")
    expect(acme.locator("td").nth(4).locator("input")).to_have_count(1)
    name.fill("Acme")
    name.press("Enter")
    expect(acme.locator("td").nth(4).locator("input")).to_have_count(0)


def test_a_cell_creating_a_sibling_refreshes_its_section(
    page, admin, sign_in, stock
):
    def respond(route):
        response = route.fetch()
        data = response.json()
        created = Equipment.objects.create(
            name="New equipment", serial_number="N-1", supplier=stock["acme"]
        )
        data["_outline_created"] = created.pk
        route.fulfill(response=response, json=data)

    sign_in(admin)
    page.route("**/api/example/equipment/*/cells/", respond)
    page.goto(LIST + "?outline=1")
    unfold(page, 0, "Acme")
    unfold(page, 1, "L-1")
    page.locator(".dt-outline-edit").click()

    rows(page, 1).first.locator("select").first.select_option("other")
    expect(rows(page, 1)).to_have_count(3)
    expect(rows(page, 1).nth(1).locator("input.input").first).to_have_value(
        "New equipment"
    )
    expect(rows(page, 2).get_by_label("Description")).to_have_value("Battery")


def test_created_sibling_waits_for_edits_and_loads_past_pages(
    page, admin, sign_in, stock
):
    Equipment.objects.bulk_create(
        [
            Equipment(
                name=f"Spare {index:03}",
                serial_number=f"S-{index + 2}",
                supplier=stock["acme"],
            )
            for index in range(201)
        ]
    )
    created = []

    def respond(route):
        response = route.fetch()
        data = response.json()
        if not created:
            item = Equipment.objects.create(
                name="Z new equipment",
                serial_number="N-1",
                supplier=stock["acme"],
            )
            created.append(item.pk)
            data["_outline_created"] = item.pk
        route.fulfill(response=response, json=data)

    sign_in(admin)
    page.route("**/api/example/equipment/*/cells/", respond)
    page.goto(LIST + "?outline=1")
    unfold(page, 0, "Acme")
    page.locator(".dt-outline-edit").click()
    page.evaluate("""() => {
        const get = Generic.api.get;
        Generic.api.get = function (url, params) {
            if (params && params.level === 1 && !window.releaseOutline) {
                return new Promise((resolve, reject) => {
                    window.releaseOutline = () => get.call(Generic.api, url, params).then(resolve, reject);
                });
            }
            return get.call(Generic.api, url, params);
        };
    }""")

    laptop = rows(page, 1).first
    laptop.locator("select").first.select_option("other")
    page.wait_for_function("() => !!window.releaseOutline")
    serial = laptop.locator("input.input").nth(1)
    serial.fill("L-changed")
    page.evaluate("() => window.releaseOutline()")
    page.wait_for_timeout(500)
    expect(serial).to_have_value("L-changed")
    expect(serial).to_be_focused()
    expect(rows(page, 1)).to_have_count(25)

    serial.press("Enter")
    serial.evaluate("(input) => input.blur()")
    expect(rows(page, 1)).to_have_count(204, timeout=15000)
    expect(rows(page, 1).last.locator("input.input").first).to_have_value(
        "Z new equipment"
    )
    assert (
        Equipment.objects.get(pk=stock["laptop"].pk).serial_number
        == "L-changed"
    )


@pytest.fixture
def asking():
    """The equipment's resource asks before its kind changes."""
    from generic.sites import site

    resource = site.get_resource(Equipment)
    resource.get_cell_questions = lambda request, obj, changes: (
        [{"name": "sure", "label": "Really?", "default": True}]
        if "kind" in changes
        else []
    )

    yield

    del resource.get_cell_questions


def test_an_outline_cell_asks_first_as_a_grid_does(
    page, admin, sign_in, stock, asking
):
    sign_in(admin)
    page.goto(LIST + "?outline=1")
    unfold(page, 0, "Acme")
    page.locator(".dt-outline-edit").click()
    laptop = rows(page, 1).first
    kind = laptop.locator("select").first
    before = kind.input_value()

    # Cancelled: the cell as it was, the record too.
    kind.select_option("other")
    dialog = page.locator("dialog")
    expect(dialog).to_contain_text("Really?")
    dialog.get_by_role("button", name="Cancel").click()
    expect(kind).to_have_value(before)
    page.wait_for_timeout(300)
    assert Equipment.objects.get(pk=stock["laptop"].pk).kind == before

    # Confirmed: written, with the answer.
    kind.select_option("other")

    with page.expect_response(
        lambda response: "/cells/" in response.url
        and response.request.method == "PATCH"
    ) as saved:
        dialog.get_by_role("button", name="Confirm").click()

    assert saved.value.ok
    assert saved.value.request.post_data_json["_answers"] == {"sure": True}
    assert Equipment.objects.get(pk=stock["laptop"].pk).kind == "other"


def test_a_reader_reads(page, viewer, sign_in, stock):
    sign_in(viewer)
    page.goto(LIST + "?outline=1")

    unfold(page, 0, "Acme")
    expect(rows(page, 1)).to_have_count(2)
    expect(page.locator(".dt-outline-edit")).to_have_count(0)
    expect(page.locator(".dt-edit-toggle")).to_have_count(0)


def test_the_edit_button_turns_the_list_into_a_grid(
    page, admin, sign_in, stock
):
    sign_in(admin)
    page.goto(LIST)

    page.locator(".dt-edit-toggle").click()
    page.wait_for_url("**edit=1**")

    acme = page.locator("#datatable tbody tr").first
    country = acme.locator("input.input").nth(4)
    expect(country).to_have_value("France")
    country.fill("Italy")
    country.press("Enter")
    page.wait_for_timeout(500)
    page.wait_for_function(
        "() => !document.querySelector('#datatable td.is-saving')"
    )
    assert Supplier.objects.get(name="Acme").country == "Italy"

    page.locator(".dt-edit-toggle").click()
    page.wait_for_url(lambda url: "edit=1" not in url)
    expect(page.locator("#datatable input.input")).to_have_count(0)


def test_a_records_tab_unfolds_too(page, admin, sign_in, stock):
    sign_in(admin)
    page.goto(f"{LIST}{stock['acme'].pk}/")

    # The supplier's equipment tab: its rows, then their visits.
    panel = page.locator("#related-equipment")
    panel.locator(".dt-outline-toggle").click()

    expect(panel.locator(".dt-outline")).to_be_visible()
    expect(rows(panel, 0)).to_have_count(2)
    unfold(panel, 0, "L-1")
    expect(rows(panel, 1)).to_contain_text("Battery")

    # The page's address is the record's, not the tab's.
    assert "outline=" not in page.url


def comment_rows(page):
    return rows(page, 1)


def author_of(row):
    return row.locator("input").first


def test_comments_are_written_moved_and_opened_in_a_dialog(
    page, admin, sign_in, desk
):
    from example.models import TicketComment

    sign_in(admin)
    page.goto("/example/ticket/?outline=1")
    unfold(page, 0, "SD-1001")
    expect(comment_rows(page)).to_have_count(2)
    page.locator(".dt-outline-edit").click()

    # A long text, in its control.
    first = comment_rows(page).first
    body = first.locator("textarea")
    expect(body).to_have_value("Reproduced on staging.")
    body.fill("Reproduced on staging, twice.")
    body.press("Tab")
    page.wait_for_function(
        "() => !document.querySelector('.outline-table td.is-saving')"
    )
    page.wait_for_timeout(300)
    assert TicketComment.objects.filter(
        body="Reproduced on staging, twice."
    ).exists()

    def order():
        return list(
            TicketComment.objects.filter(
                ticket__reference="SD-1001"
            ).values_list("author", flat=True)
        )

    # Dragged by its handle below the other one.
    second = comment_rows(page).nth(1)
    height = second.bounding_box()["height"]
    first.locator(".outline-row__handle").drag_to(
        second, target_position={"x": 40, "y": height - 6}
    )
    expect(author_of(comment_rows(page).first)).to_have_value("Yanis Bertrand")
    assert order() == ["Yanis Bertrand", "Camille Rousseau"]

    # And back, with the keyboard.
    comment_rows(page).nth(1).focus()
    page.keyboard.press("Alt+ArrowUp")
    expect(author_of(comment_rows(page).first)).to_have_value(
        "Camille Rousseau"
    )
    assert order() == ["Camille Rousseau", "Yanis Bertrand"]

    # Its link opens its whole form over the outline.
    comment_rows(page).first.locator(".outline-row__open").click()
    dialog = page.locator("dialog.dialog--frame")
    expect(dialog).to_be_visible()
    form = page.frame_locator("dialog.dialog--frame iframe")
    author = form.locator("input[name='author'], [data-field='author'] input")
    expect(author.first).to_have_value("Camille Rousseau")
    author.first.fill("Camille R.")
    form.get_by_role("button", name="Save", exact=True).click()
    expect(dialog).to_have_count(0)
    expect(author_of(comment_rows(page).first)).to_have_value("Camille R.")
    assert order()[0] == "Camille R."


def test_a_long_text_is_as_tall_as_it_needs(page, admin, sign_in, desk):
    sign_in(admin)
    page.goto("/example/ticket/?outline=1")
    unfold(page, 0, "SD-1001")
    page.locator(".dt-outline-edit").click()

    body = comment_rows(page).first.locator("textarea")
    expect(body).to_be_visible()

    def lines():
        return body.evaluate(
            "(area) => Math.round((area.clientHeight"
            " - parseFloat(getComputedStyle(area).paddingTop)"
            " - parseFloat(getComputedStyle(area).paddingBottom))"
            " / parseFloat(getComputedStyle(area).lineHeight))"
        )

    # One line written, one more to write on.
    assert lines() == 2

    body.fill("")
    assert lines() == 1

    body.fill("First\nSecond")
    assert lines() == 3


def test_the_rows_alternate_their_colour(page, admin, sign_in, desk):
    sign_in(admin)
    page.goto("/example/ticket/?outline=1")
    unfold(page, 0, "SD-1001")

    striped = page.locator("tr.outline-row.is-stripe")
    expect(striped.first).to_be_attached()
    stripes = page.evaluate(
        "() => Array.from(document.querySelectorAll("
        "'.outline-table tr.tree-row:not(.tree-row--foot)"
        ":not(.tree-row--head)')).map("
        "(row) => row.classList.contains('is-stripe'))"
    )
    assert stripes[:2] == [False, True]
    assert all(a != b for a, b in zip(stripes, stripes[1:]))


def test_each_model_has_its_colour(page, admin, sign_in, stock):
    """The suppliers, their equipment, its visits: three models, three
    colours, on the rows, the level's heading and its foot."""
    sign_in(admin)
    page.goto(LIST + "?outline=1")
    unfold(page, 0, "Acme")
    unfold(page, 1, "L-1")

    def tint(selector):
        return page.locator(selector).first.evaluate(
            "(row) => row.style.getPropertyValue('--outline-tint')"
        )

    colours = [tint(f"tr.outline-row[data-depth='{d}']") for d in range(3)]
    assert colours == ["#2563eb", "#16a34a", "#d97706"]
    assert tint(".outline-head[data-depth='1']") == "#16a34a"
    assert tint(".tree-row--foot[data-depth='2']") == "#d97706"

    # A bar before the first column, in the level's colour.
    shadow = (
        rows(page, 1)
        .first.locator("td")
        .first.evaluate("(td) => getComputedStyle(td).boxShadow")
    )
    assert "22, 163, 74" in shadow


def test_a_refused_frame_opens_a_window(
    page, admin, sign_in, desk, monkeypatch, console
):
    """A server or a proxy refusing to be framed, whatever we say."""
    from generic.sites.views import ResourceFormView

    dispatch = ResourceFormView.dispatch

    def refusing(self, request, *args, **kwargs):
        response = dispatch(self, request, *args, **kwargs)
        response["X-Frame-Options"] = "DENY"
        response["Content-Security-Policy"] = "frame-ancestors 'none'"
        return response

    monkeypatch.setattr(ResourceFormView, "dispatch", refusing)
    sign_in(admin)
    page.goto("/example/ticket/?outline=1")
    unfold(page, 0, "SD-1001")
    page.locator(".dt-outline-edit").click()

    with page.expect_popup() as opened:
        comment_rows(page).first.locator(".outline-row__open").click()

    window = opened.value
    expect(page.locator("dialog.dialog--frame")).to_have_count(0)
    author = window.get_by_role("textbox", name="Author", exact=True)
    expect(author).to_have_value("Camille Rousseau")
    author.fill("Camille W.")
    window.get_by_role("button", name="Save", exact=True).click()

    # The window closes itself and the outline shows the change.
    expect(author_of(comment_rows(page).first)).to_have_value("Camille W.")

    # The browser's word on the refused frame is the one error expected.
    console.errors[:] = [
        error for error in console.errors if "frame-ancestors" not in error
    ]


def test_a_level_unfolds_into_several_relations(page, admin, sign_in, desk):
    """Each customer's tickets unfold into their time entries, then
    their comments: two relations side by side, in the order declared,
    each headed, paged and closed by its own *Add*."""
    sign_in(admin)
    page.goto("/example/customer/?outline=1")
    unfold(page, 0, "Acme Corporation")
    ticket = unfold(page, 1, "SD-1001")

    heads = page.locator(".outline-head[data-depth='2']")
    expect(heads).to_have_count(2)
    expect(heads.nth(0)).to_contain_text("Time entries")
    expect(heads.nth(1)).to_contain_text("Comments")
    # Three time entries, two comments, each below its own heading.
    expect(rows(page, 2)).to_have_count(5)
    expect(ticket.locator(".tree-row__count")).to_have_text("5")
    order = page.evaluate(
        "() => Array.from(document.querySelectorAll("
        "'.outline-table tr[data-depth=\"2\"]')).map((row) =>"
        " row.classList.contains('outline-head') ? 'head'"
        " : row.classList.contains('tree-row--foot') ? 'foot' : 'row')"
    )
    assert order == [
        "head",
        "row",
        "row",
        "row",
        "foot",
        "head",
        "row",
        "row",
        "foot",
    ]
    feet = page.locator(".tree-row--foot[data-depth='2']")
    expect(feet.nth(0)).to_contain_text("Add time entry")
    expect(feet.nth(1)).to_contain_text("Add comment")
    expect(rows(page, 2).last).to_contain_text("Yanis Bertrand")

    # Folded and unfolded again: both relations come back.
    ticket.locator(".tree-row__toggle").click()
    expect(rows(page, 2)).to_have_count(0)
    ticket.locator(".tree-row__toggle").click()
    expect(rows(page, 2)).to_have_count(5)


def test_several_relations_unfold_at_once(page, admin, sign_in, desk):
    """*Expand next level* asks for each relation of the rows shown: one
    request a relation."""
    sign_in(admin)
    page.goto("/example/customer/?outline=1")
    expand = page.locator(".dt-outline-expand")
    expand.click()
    expect(rows(page, 1).filter(has_text="SD-1001")).to_have_count(1)

    asked = []
    page.on(
        "request",
        lambda request: "/outline/" in request.url
        and asked.append(request.url),
    )
    expand.click()
    expect(page.locator(".outline-head[data-depth='2']").first).to_be_visible()
    expect(
        rows(page, 2).filter(has_text="Fixed in the next release.")
    ).to_have_count(1)
    levels = sorted(
        re.search(r"[?&]level=(\d+)", url).group(1) for url in asked
    )
    assert set(levels) == {"2", "3"}
