"""Running an action on the rows ticked in a table."""

from __future__ import annotations


def run_on_selection(page, name: str) -> None:
    """Press the selection bar's button for ``name``, or, past the
    buttons the bar draws, pick it under *More actions* and apply."""
    bar = page.locator(".dt-selection-bar")
    button = bar.locator(f'.dt-selection-bar__run[data-action="{name}"]')

    if button.count():
        button.click()
        return

    bar.locator(".dt-selection-bar__action").select_option(name)
    bar.get_by_role("button", name="Apply").click()
