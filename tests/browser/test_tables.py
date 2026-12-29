"""The ticket list: a DataTable drawn from the API, and what it offers."""

from __future__ import annotations

import re

import pytest
from playwright.sync_api import expect

from example.models import Ticket
from tests.browser.selection import run_on_selection

LIST = "/example/ticket/"


def references(page):
    """The Reference cell of every row on screen, whatever its column."""
    return page.locator("#datatable tbody td").filter(
        has_text=re.compile(r"^SD-\d+$")
    )


def row(page, reference):
    return page.locator("#datatable tbody tr").filter(has_text=reference)


def info(page):
    return page.locator("#datatable_wrapper .dt-info")


def search_box(page):
    return page.locator(".dt-toolbar__search input")


def numbers(*values):
    return [f"SD-{value}" for value in values]


@pytest.fixture
def ticket_list(page, desk, admin, sign_in):
    sign_in(admin)
    page.goto(LIST)
    expect(references(page)).to_have_text(numbers(*range(1001, 1011)))

    return page


def test_the_rows_are_drawn_from_the_api(ticket_list):
    page = ticket_list

    expect(info(page)).to_have_text("1 to 10 of 25 rows")
    expect(row(page, "SD-1001")).to_contain_text(
        "Login fails after password reset"
    )
    expect(row(page, "SD-1001")).to_contain_text("Acme Corporation")


def test_typing_in_the_search_box_narrows_the_rows(ticket_list):
    page = ticket_list

    search_box(page).fill("invoice")

    expect(references(page)).to_have_text(numbers(1002, 1003, 1016))
    expect(info(page)).to_contain_text("1 to 3 of 3 rows")


def test_a_column_header_orders_the_rows(ticket_list):
    page = ticket_list

    page.locator('#datatable th[title="Title"]').click()

    # By title, A to Z: "Backup job failed overnight" first.
    expect(references(page).first).to_have_text("SD-1020")
    expect(page.locator("#datatable tbody tr").first).to_contain_text(
        "Backup job failed overnight"
    )


def test_the_next_page_shows_the_next_rows(ticket_list):
    page = ticket_list

    page.locator(".dt-paging").get_by_role("link", name="Next").click()

    expect(references(page)).to_have_text(numbers(*range(1011, 1021)))
    expect(info(page)).to_have_text("11 to 20 of 25 rows")


def test_a_reload_keeps_the_search_and_the_page(ticket_list):
    page = ticket_list

    # Every other ticket was reported by phone: thirteen, two pages.
    search_box(page).fill("phone")
    expect(info(page)).to_contain_text("1 to 10 of 13 rows")
    page.locator(".dt-paging").get_by_role("link", name="Next").click()
    expect(references(page)).to_have_text(numbers(1021, 1023, 1025))

    # The search travels in the address, the page in the table's own
    # saved state: both come back.
    expect(page).to_have_url(re.compile(r"[?&]search=phone"))
    page.reload()

    expect(search_box(page)).to_have_value("phone")
    expect(references(page)).to_have_text(numbers(1021, 1023, 1025))
    expect(info(page)).to_contain_text("11 to 13 of 13 rows")


def test_a_typed_filter_narrows_and_its_chip_takes_it_back(ticket_list):
    page = ticket_list

    # name:value followed by a space turns into a chip.
    search_box(page).fill("status:open ")

    chip = page.locator(".dt-filterbar .dt-chip")
    expect(chip).to_have_count(1)
    expect(chip).to_contain_text("Status")
    expect(chip).to_contain_text("Open")
    expect(search_box(page)).to_have_value("")
    expect(references(page)).to_have_text(
        numbers(1001, 1005, 1009, 1013, 1017, 1021, 1025)
    )
    expect(page).to_have_url(re.compile(r"[?&]filters="))

    chip.locator(".dt-chip__remove").click()

    expect(chip).to_have_count(0)
    expect(references(page)).to_have_text(numbers(*range(1001, 1011)))
    expect(info(page)).to_have_text("1 to 10 of 25 rows")


def test_a_typed_relation_filter_can_hold_words(ticket_list):
    page = ticket_list

    # "~": every customer whose name contains the words, none picked.
    search_box(page).fill("customer:~acme ")

    chip = page.locator(".dt-filterbar .dt-chip")
    expect(chip).to_have_count(1)
    expect(chip).to_contain_text("contains")
    expect(chip).to_contain_text("acme")
    expect(info(page)).to_contain_text("1 to 9 of 9 rows")


def assignee_values(page, term):
    # The search row's field, not the header's funnel.
    page.locator(
        ".dt-filter-field__picker[aria-label^='Filter Assignee:']"
    ).click()
    editor = page.locator(".dt-editor")
    editor.locator(".dt-choices input[type=search]").fill(term)
    # Camille Rousseau and Lea Martin.
    expect(editor.locator(".dt-choice")).to_have_count(2)

    return editor


def test_every_value_a_search_found_is_picked_at_once(ticket_list):
    page = ticket_list
    editor = assignee_values(page, "ea")

    editor.get_by_role("button", name="Select the 2 values found").click()

    expect(editor.locator(".dt-choice input:checked")).to_have_count(2)
    expect(info(page)).to_contain_text("1 to 10 of 12 rows")
    expect(
        editor.get_by_role("button", name="Unselect these values")
    ).to_be_visible()


def test_a_relation_search_can_become_the_filter(ticket_list):
    page = ticket_list
    editor = assignee_values(page, "ea")

    editor.get_by_role("button", name="Contains \u201cea\u201d").click()

    expect(editor.locator(".dt-editor__operator")).to_have_value("contains")
    expect(info(page)).to_contain_text("1 to 10 of 12 rows")


def test_a_bulk_transition_says_what_was_done_and_skipped(ticket_list):
    page = ticket_list
    # SD-1001 is open and may close; SD-1004 is closed already.
    for reference in ("SD-1001", "SD-1004"):
        row(page, reference).locator(".dt-row-check").check()

    bar = page.locator(".dt-selection-bar")
    expect(bar).to_contain_text("2 selected")
    run_on_selection(page, "transition:close")

    dialog = page.get_by_role("dialog")
    expect(dialog).to_contain_text("Close this ticket?")
    dialog.locator(".dialog__footer").get_by_role(
        "button", name="Close"
    ).click()

    expect(page.locator(".toast")).to_contain_text("Close: 1 done, 1 skipped")
    expect(row(page, "SD-1001")).to_contain_text("Closed")
    assert (
        Ticket.objects.get(reference="SD-1001").status == Ticket.Status.CLOSED
    )


def test_the_excel_export_downloads_a_workbook(ticket_list):
    page = ticket_list

    page.get_by_role("button", name="Export", exact=True).click()

    with page.expect_download() as download:
        page.locator(".dt-export-panel").get_by_role(
            "button", name="Excel"
        ).click()

    assert download.value.suggested_filename.endswith(".xlsx")


def test_a_reader_is_offered_no_add_button(page, desk, viewer, sign_in):
    sign_in(viewer)
    page.goto(LIST)

    expect(references(page)).to_have_text(numbers(*range(1001, 1011)))
    expect(page.get_by_role("link", name="Add ticket")).to_have_count(0)
    # Nor bulk actions to change anything: ticked rows may only be
    # compared.
    page.locator(".dt-row-check").first.check()
    choices = page.locator(".dt-selection-bar__run")
    expect(choices).to_have_count(1)
    expect(choices).to_have_accessible_name("Compare the selected tickets")
    expect(page.locator(".dt-selection-bar__action")).to_have_count(0)


def test_the_request_carries_only_what_the_endpoint_reads(ticket_list):
    page = ticket_list

    with page.expect_request(
        lambda request: "order%5B0%5D" in request.url
    ) as caught:
        page.locator('#datatable th[title="Title"]').click()

    url = caught.value.url

    assert "columns%5B1%5D%5Bdata%5D=reference" in url
    assert "order%5B0%5D%5Bdir%5D=asc" in url
    assert "search%5Bvalue%5D=" in url

    # Per column, DataTables builds six parameters; one is left.
    for dropped in ("searchable", "orderable", "regex", "%5Bname%5D"):
        assert dropped not in url


def test_a_column_declared_centred_is_centred(page, desk, admin, sign_in):
    """``list_display_align``: the cells and the header, over what
    DataTables makes of the values' type."""
    sign_in(admin)
    page.goto("/example/team/")

    table = page.locator("#datatable")
    expect(table.locator("tbody tr").first).to_be_visible()

    def align(cell):
        return cell.evaluate("node => getComputedStyle(node).textAlign")

    code = table.locator("th.dt-align-center", has_text="Code")
    expect(code).to_have_count(1)
    assert align(code) == "center"

    cells = table.locator("tbody td.dt-align-center")
    expect(cells.first).to_be_visible()
    assert align(cells.first) == "center"

    # Left alone, a name stays on the left.
    assert align(table.locator("tbody tr").first.locator("td").nth(1)) in (
        "left",
        "start",
    )


def test_the_values_past_the_first_page_load_as_the_list_scrolls(
    page, desk, admin, sign_in, monkeypatch
):
    from example.models import Agent
    from generic.api.facets import FacetMixin

    # Every ticket its own assignee: 25 values, five to a page.
    for index, ticket in enumerate(Ticket.objects.order_by("pk"), 1):
        ticket.assignee = Agent.objects.create(
            name=f"Agent {index:02d}",
            email=f"agent{index}@example.test",
            team=desk["teams"][0],
        )
        ticket.save()

    monkeypatch.setattr(FacetMixin, "facet_limit", 5)
    sign_in(admin)
    page.goto(LIST)
    expect(references(page)).to_have_count(10)
    page.locator(
        ".dt-filter-field__picker[aria-label^='Filter Assignee:']"
    ).click()
    editor = page.locator(".dt-editor")
    values = editor.locator(".dt-choices__list")
    choices = editor.locator(".dt-choice")

    # A first page too short to scroll is followed by the next at once.
    expect(choices.nth(5)).to_be_attached()

    for _ in range(10):
        if choices.count() == 25:
            break

        values.evaluate("node => { node.scrollTop = node.scrollHeight; }")
        page.wait_for_timeout(300)

    expect(choices).to_have_count(25)
    last = Ticket.objects.order_by("-assignee__pk").first().assignee.name
    expect(editor.get_by_text(last, exact=True)).to_be_attached()

    # A search starts over from its own first page.
    editor.locator(".dt-choices input[type=search]").fill("Agent 0")
    expect(choices).to_have_count(9)


def test_the_pencil_on_a_row_opens_its_form(ticket_list):
    # TicketResource.list_edit_link: Edit as an icon of its own.
    page = ticket_list
    ticket = Ticket.objects.get(reference="SD-1001")
    pencil = row(page, "SD-1001").locator("a.dt-row-link")

    expect(pencil).to_have_attribute("aria-label", "Edit")
    pencil.click()

    expect(page).to_have_url(
        re.compile(rf"/example/ticket/{ticket.pk}/change/$")
    )


def test_no_pencil_for_who_may_only_read(page, desk, viewer, sign_in):
    sign_in(viewer)
    page.goto(LIST)
    expect(references(page)).to_have_count(10)

    expect(page.locator("#datatable a.dt-row-link")).to_have_count(0)
    expect(page.locator("#datatable .dt-row-menu").first).to_be_visible()
