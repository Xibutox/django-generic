"""``seed_example`` on a database that has never been seeded: what a
newcomer runs first, so it must not fail there."""

from __future__ import annotations

import io

import pytest
from django.core.management import call_command

from example.models import Ticket
from generic.wiki.models import Wiki

pytestmark = pytest.mark.django_db


def test_it_seeds_a_new_database(settings, tmp_path):
    settings.MEDIA_ROOT = str(tmp_path)

    call_command("seed_example", stdout=io.StringIO())

    assert Ticket.objects.exists()
    runbooks = Wiki.objects.get(slug="infrastructure")
    assert runbooks.owner.username == "admin"
