"""The Triage grid: cells that are their controls, saved as they change."""

from __future__ import annotations

from playwright.sync_api import expect

from example.models import Ticket

TRIAGE = "/example/triage/"


def priority(page, reference):
    row = page.locator("table.dataTable tbody tr").filter(has_text=reference)

    return row.locator('select[aria-label="Priority"]')


def test_an_edited_cell_is_saved_and_still_there_after_a_reload(
    page, desk, admin, sign_in
):
    sign_in(admin)
    page.goto(TRIAGE)
    cell = priority(page, "SD-1001")
    expect(cell).to_have_value("high")

    with page.expect_response(
        lambda response: "/cells/" in response.url
        and response.request.method == "PATCH"
    ) as saved:
        cell.select_option("urgent")
        # Made urgent: the example asks first (get_cell_questions).
        page.locator("dialog").get_by_role("button", name="Confirm").click()

    assert saved.value.ok
    assert (
        Ticket.objects.get(reference="SD-1001").priority
        == Ticket.Priority.URGENT
    )

    page.reload()

    expect(priority(page, "SD-1001")).to_have_value("urgent")
    # The ticket beside it kept its own.
    expect(priority(page, "SD-1002")).to_have_value("normal")


def test_cancel_puts_the_cell_back_and_sends_nothing(
    page, desk, admin, sign_in
):
    """``get_cell_questions``: the question comes before the write, and
    Cancel leaves the ticket - and the cell - as they were."""
    sign_in(admin)
    page.goto(TRIAGE)
    cell = priority(page, "SD-1001")
    expect(cell).to_have_value("high")

    written = []
    page.on(
        "request",
        lambda request: "/cells/" in request.url
        and request.method == "PATCH"
        and written.append(request.url),
    )
    cell.select_option("urgent")

    dialog = page.locator("dialog")
    expect(dialog).to_contain_text("Note it on the ticket")
    expect(dialog).to_contain_text("who made it urgent")
    # Opened on the question's default.
    expect(dialog.locator("input[type=checkbox]")).to_be_checked()

    dialog.get_by_role("button", name="Cancel").click()

    expect(dialog).to_have_count(0)
    expect(cell).to_have_value("high")
    page.wait_for_timeout(300)
    assert written == []
    assert Ticket.objects.get(reference="SD-1001").priority == "high"


def test_the_answers_go_with_the_write(page, desk, admin, sign_in):
    sign_in(admin)
    page.goto(TRIAGE)
    ticket = Ticket.objects.get(reference="SD-1001")
    comments = ticket.comments.count()
    cell = priority(page, "SD-1001")

    cell.select_option("urgent")
    dialog = page.locator("dialog")
    # Switched off: written, and no comment.
    dialog.locator("label.switch").click()

    with page.expect_response(
        lambda response: "/cells/" in response.url
        and response.request.method == "PATCH"
    ) as saved:
        dialog.get_by_role("button", name="Confirm").click()

    assert saved.value.ok
    assert saved.value.request.post_data_json["_answers"] == {"comment": False}
    ticket.refresh_from_db()
    assert ticket.priority == "urgent"
    assert ticket.comments.count() == comments
    expect(cell).to_have_value("urgent")

    # And left on, the example notes it.
    other = priority(page, "SD-1002")
    other.select_option("urgent")

    with page.expect_response(
        lambda response: "/cells/" in response.url
        and response.request.method == "PATCH"
    ):
        dialog.get_by_role("button", name="Confirm").click()

    assert (
        Ticket.objects.get(reference="SD-1002")
        .comments.filter(body__startswith="Made urgent")
        .exists()
    )
