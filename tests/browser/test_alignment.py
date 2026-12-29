"""Controls that stand side by side line up: edges, heights, tops.

Measured in the page, as the eye sees them: a box two pixels shorter
than its neighbour, or a card a step lower than the one beside it, is
what these tests catch.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from example.models import Team, TicketComment

LIST = "/example/ticket/"


@pytest.fixture
def signed_in(page, desk, admin, sign_in):
    sign_in(admin)

    return page


def box(locator):
    return locator.bounding_box()


def open_list(page):
    page.goto(LIST)
    expect(page.locator("#datatable tbody tr")).to_have_count(10)


def test_the_navigation_filter_shares_the_links_edges(signed_in):
    page = signed_in
    open_list(page)

    search = box(page.locator(".sidebar__search .input"))
    link = box(page.locator(".sidebar .nav-link").first)

    assert search["x"] == pytest.approx(link["x"], abs=0.5)
    assert search["x"] + search["width"] == pytest.approx(
        link["x"] + link["width"], abs=0.5
    )


def test_the_table_tools_are_one_height(signed_in):
    page = signed_in
    open_list(page)

    toolbar = page.locator(".dt-toolbar").first
    heights = {
        name: box(toolbar.locator(selector).first)["height"]
        for name, selector in (
            ("filter", ".dt-tool"),
            ("filter row", ".dt-filter-row-toggle"),
            ("reload", ".dt-toolbar__tools > .icon-button"),
        )
    }

    assert len({round(height) for height in heights.values()}) == 1, heights


def test_the_paging_buttons_are_as_tall_as_the_page_length(signed_in):
    page = signed_in
    open_list(page)

    length = box(page.locator(".dt-length select"))
    button = box(page.locator(".dt-paging button").first)

    assert button["height"] == pytest.approx(length["height"], abs=0.5)


def test_a_chart_period_picker_is_a_small_control(signed_in):
    page = signed_in
    open_list(page)
    # A list's charts start folded; a picker is an open card's.
    for button in page.locator(".chart-card__fold").all():
        button.click()

    period = page.locator(".chart-card__period").first
    expect(period).to_be_visible()
    tool = period.locator("xpath=..").locator(".icon-button").first

    assert box(period)["height"] == pytest.approx(30, abs=0.5)
    assert box(tool)["y"] + box(tool)["height"] / 2 == pytest.approx(
        box(period)["y"] + box(period)["height"] / 2, abs=0.5
    )


def test_cards_in_a_stack_take_only_its_gap(signed_in):
    page = signed_in
    page.goto("/account/")

    column = page.locator(".stack:has(> .card + .card)").first
    # The profile and preferences forms load their schema after the
    # page: measured before they are drawn, the first card grows
    # between one reading and the next.
    expect(column.locator(".js-schema-form .schema-form")).to_have_count(
        column.locator(".js-schema-form").count()
    )
    space, gap = page.evaluate(
        """el => {
            const [first, second] = el.querySelectorAll(":scope > .card");
            return [
                second.getBoundingClientRect().top
                    - first.getBoundingClientRect().bottom,
                parseFloat(getComputedStyle(el).rowGap),
            ];
        }""",
        column.element_handle(),
    )

    assert space == pytest.approx(gap, abs=0.5)


def first_line_middles(page, selector):
    """Where the icon, the first line of text and the button centre."""
    return page.evaluate(
        """selector => {
            const item = document.querySelector(selector);
            const middle = el => {
                const box = el.getBoundingClientRect();
                return box.top + box.height / 2;
            };
            const text = item.querySelector(
                ".message__text, .toast__text"
            );
            const box = text.getBoundingClientRect();
            const line = parseFloat(getComputedStyle(text).lineHeight);
            return {
                icon: middle(item.querySelector(":scope > .icon")),
                text: box.top + line / 2,
                button: middle(item.querySelector(":scope > .icon-button")),
            };
        }""",
        selector,
    )


def test_a_message_icon_and_dismiss_sit_on_its_first_line(signed_in):
    page = signed_in
    comment = TicketComment.objects.first()
    page.goto(f"/example/ticketcomment/{comment.pk}/delete/")
    page.locator(".delete-form button[type=submit]").first.click()

    message = page.locator(".message--success")
    expect(message).to_contain_text("was deleted")
    middles = first_line_middles(page, ".message--success")

    assert middles["icon"] == pytest.approx(middles["text"], abs=0.5)
    assert middles["button"] == pytest.approx(middles["text"], abs=0.5)


def test_a_toast_icon_and_dismiss_sit_on_its_first_line(signed_in):
    page = signed_in
    open_list(page)
    page.evaluate("""() => Generic.toast(
            "A message long enough to wrap onto a second line of the "
            + "toast, beneath its icon and its button.",
            "error"
        )""")

    expect(page.locator(".toast--error")).to_be_visible()
    middles = first_line_middles(page, ".toast--error")

    assert middles["icon"] == pytest.approx(middles["text"], abs=0.5)
    assert middles["button"] == pytest.approx(middles["text"], abs=0.5)


def middle(locator):
    found = box(locator)

    return found["y"] + found["height"] / 2


def test_a_switch_sits_level_with_the_input_beside_it(signed_in):
    """A switch has its label beside it, not on top: its box keeps a
    label's room so the switch is level with its neighbour's input."""
    page = signed_in
    ticket = TicketComment.objects.first().ticket
    page.goto(f"/example/ticket/{ticket.pk}/change/")

    billable = page.locator('.sf-field[data-field="is_billable"]')
    hours = page.locator('.sf-field[data-field="estimated_hours"]')
    # The section starts folded.
    billable.locator("xpath=ancestor::fieldset[1]").evaluate(
        "element => element.classList.remove('is-collapsed')"
    )
    expect(billable.locator(".switch")).to_be_visible()

    assert middle(billable.locator(".switch input")) == pytest.approx(
        middle(hours.locator("input").first), abs=1
    )


def test_a_switch_on_an_inline_card_sits_level_with_its_row(signed_in):
    page = signed_in
    team = Team.objects.get(code="FO")
    page.goto(f"/example/team/{team.pk}/change/")

    card = page.locator(".inline-card").first
    expect(card.locator(".switch")).to_be_visible()
    switch = card.locator(".sf-field--boolean")
    neighbour = switch.locator("xpath=following-sibling::div[1]")

    assert middle(switch.locator(".switch input")) == pytest.approx(
        middle(neighbour.locator("input").first), abs=1
    )
