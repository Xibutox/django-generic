"""What a page shows first: the record, the table, the buttons.

A long message folds to its first lines; a list's charts start folded;
a table cut by its box says so on that edge; a selection's actions are
buttons; a record's buttons join the page's; a phone reader's screen
reader finds a name for every button.
"""

from __future__ import annotations

import re

import pytest
from playwright.sync_api import expect

from tests.browser.test_accessibility import assert_accessible

PHONE = {"width": 390, "height": 844}

#: Beyond WCAG's own tags: what a reader of a narrow window ran into.
NAMES = [
    "button-name",
    "link-name",
    "empty-table-header",
    "label-content-name-mismatch",
]


def has_class(name):
    return re.compile(rf"(^|\s){name}(\s|$)")


@pytest.fixture
def signed_in(page, desk, admin, sign_in):
    sign_in(admin)

    return page


def test_a_long_message_folds_to_its_first_lines(signed_in, desk):
    page = signed_in
    page.set_viewport_size(PHONE)
    page.goto(f"/example/ticket/{desk['login'].pk}/")

    # The customer's other open tickets: a line and its report.
    message = page.locator(".deferred-message").first
    content = message.locator(".deferred-message__content")
    more = message.locator(".deferred-message__more")
    expect(more).to_have_text("Show more")
    expect(content).to_have_class(has_class("is-folded"))
    expect(more).to_have_attribute("aria-expanded", "false")
    folded = content.bounding_box()["height"]

    more.click()
    expect(more).to_have_text("Show less")
    expect(more).to_have_attribute("aria-expanded", "true")
    expect(content).not_to_have_class(has_class("is-folded"))
    assert content.bounding_box()["height"] > folded

    more.click()
    expect(content).to_have_class(has_class("is-folded"))


def test_a_table_cut_by_its_box_says_so_on_that_edge(signed_in):
    page = signed_in
    page.set_viewport_size({"width": 900, "height": 800})
    page.goto("/example/ticket/")
    expect(page.locator("#datatable tbody tr").first).to_be_visible()

    frame = page.locator(".dt-layout-table").first
    expect(frame).to_have_class(has_class("dt-cut-end"))
    expect(frame).not_to_have_class(has_class("dt-cut-start"))

    # Scrolled to the end - again, while the columns still settle (their
    # filters' options, the fonts): the end moves with them.
    page.wait_for_function(
        """() => {
          const box = document.querySelector("#datatable").parentElement;
          box.scrollLeft = box.scrollWidth;

          return !box.parentElement.classList.contains("dt-cut-end");
        }""",
        polling=200,
    )
    expect(frame).to_have_class(has_class("dt-cut-start"))
    expect(frame).not_to_have_class(has_class("dt-cut-end"))

    # Wide enough for every column: no shade.
    page.set_viewport_size({"width": 3000, "height": 800})
    expect(frame).not_to_have_class(has_class("dt-cut-end"))
    expect(frame).not_to_have_class(has_class("dt-cut-start"))


def test_a_selections_actions_are_buttons(signed_in):
    page = signed_in
    page.goto("/example/ticket/")
    page.locator(".dt-row-check").first.check()

    bar = page.locator(".dt-selection-bar")
    buttons = bar.locator(".dt-selection-bar__run")
    expect(bar.get_by_role("group", name="Actions")).to_be_visible()
    # Changing the selection's values first.
    expect(buttons.first).to_have_attribute("data-action", "__bulk_edit__")
    assert 1 <= buttons.count() <= 5

    # Past the buttons, the rest are listed.
    listed = bar.locator(".dt-selection-bar__action option")

    if listed.count():
        expect(listed.first).to_have_text("More actions\u2026")
        assert buttons.count() == 4


def test_the_blank_row_of_a_form_is_not_counted(signed_in):
    page = signed_in
    page.goto("/example/ticket/add/")

    group = page.locator('[data-inline="comments"]')
    badge = group.locator(".inline-group__title .badge")
    expect(group.locator("tbody tr")).to_have_count(1)
    expect(badge).to_have_text("0")

    group.locator("tbody tr textarea").first.fill("Called back.")
    group.locator("tbody tr textarea").first.press("Tab")
    expect(badge).to_have_text("1")


@pytest.mark.parametrize(
    "path, drawn",
    [
        ("/example/ticket/", "#datatable tbody tr"),
        ("/example/ticket/{ticket}/", "main h1"),
        ("/example/ticket/add/", "form .select2-container"),
        ("/example/article/{article}/", ".tree-row"),
    ],
)
def test_every_control_has_a_name_on_a_phone(
    signed_in, desk, bom, path, drawn
):
    page = signed_in
    page.set_viewport_size(PHONE)
    page.goto(path.format(ticket=desk["login"].pk, article=bom["BK-1"].pk))
    expect(page.locator(drawn).first).to_be_attached()
    page.wait_for_load_state("networkidle")

    assert_accessible(page, rules=NAMES)
