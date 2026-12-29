"""A private wiki's images and files stay its readers', whatever another
page names: a page grants reading what it shows, so a writer may only
show what they may open themselves."""

from __future__ import annotations

import io
import json
import zipfile

import pytest
from django.core.files.base import ContentFile

from generic.wiki.access import may_open, unreadable_uploads
from generic.wiki.archive import (
    FORMAT,
    MANIFEST,
    ArchiveError,
    import_archive,
)
from generic.wiki.models import Wiki, WikiFile, WikiImage, WikiPage
from tests.factories import UserFactory

pytestmark = pytest.mark.django_db

PAGES = "/wiki/api/pages/"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
PDF = b"%PDF-1.7\n" + b"\x00" * 24


@pytest.fixture(autouse=True)
def media(settings, tmp_path):
    settings.MEDIA_ROOT = str(tmp_path)

    return tmp_path


@pytest.fixture
def secret():
    """A private wiki nobody but its owner reads, with an image and a
    file of its own."""
    owner = UserFactory(username="owner")
    wiki = Wiki.objects.create(
        name="Board", slug="board", access="private", owner=owner
    )
    image = WikiImage(original_name="plan.png", wiki=wiki)
    image.file.save("plan.png", ContentFile(PNG), save=False)
    image.save()
    attachment = WikiFile(original_name="salaries.pdf", size=len(PDF))
    attachment.wiki = wiki
    attachment.file.save("salaries.pdf", ContentFile(PDF), save=False)
    attachment.save()

    return {"wiki": wiki, "image": image, "file": attachment}


@pytest.fixture
def mallory(client):
    """Someone who owns a wiki of their own, and writes in it."""
    user = UserFactory(username="mallory")
    wiki = Wiki.objects.create(
        name="Mine", slug="mine", access="private", owner=user
    )
    page = WikiPage.objects.create(wiki=wiki, title="Notes", slug="notes")
    client.force_login(user)

    return {"user": user, "wiki": wiki, "page": page, "client": client}


def naming(secret) -> str:
    return (
        f'<p><img src="{secret["image"].get_absolute_url()}"></p>'
        f'<p>{secret["file"].get_absolute_url()}</p>'
    )


class TestWriting:
    def test_a_page_cannot_name_an_upload_its_writer_may_not_open(
        self, mallory, secret
    ):
        response = mallory["client"].patch(
            f"{PAGES}{mallory['page'].pk}/",
            {"content": naming(secret)},
            content_type="application/json",
        )

        assert response.status_code == 400
        assert "content" in response.json()
        mallory["page"].refresh_from_db()
        assert "images" not in mallory["page"].content

    def test_nor_a_new_page(self, mallory, secret):
        response = mallory["client"].post(
            PAGES,
            {
                "title": "Loot",
                "wiki": mallory["wiki"].pk,
                "content": naming(secret),
            },
            content_type="application/json",
        )

        assert response.status_code == 400
        assert not WikiPage.objects.filter(title="Loot").exists()

    def test_so_the_upload_stays_shut(self, mallory, secret):
        mallory["client"].patch(
            f"{PAGES}{mallory['page'].pk}/",
            {"content": naming(secret)},
            content_type="application/json",
        )

        for upload in (secret["image"], secret["file"]):
            assert not may_open(mallory["user"], upload)
            response = mallory["client"].get(upload.get_absolute_url())
            assert response.status_code == 404

    def test_a_reader_of_the_wiki_may_show_its_uploads_elsewhere(
        self, client, secret
    ):
        owner = secret["wiki"].owner
        other = Wiki.objects.create(name="Public", slug="public", owner=owner)
        page = WikiPage.objects.create(wiki=other, title="Plan", slug="plan")
        client.force_login(owner)

        response = client.patch(
            f"{PAGES}{page.pk}/",
            {"content": naming(secret)},
            content_type="application/json",
        )

        assert response.status_code == 200

    def test_an_address_of_nothing_is_left_alone(self, mallory):
        assert (
            unreadable_uploads(
                mallory["user"], '<img src="/wiki/images/999999/">'
            )
            == []
        )

    def test_a_page_that_already_shows_one_still_opens_it(
        self, mallory, secret
    ):
        # A copy of a wiki shares its uploads: its readers open them.
        WikiPage.objects.create(
            wiki=mallory["wiki"],
            title="Copied",
            slug="copied",
            content=naming(secret),
        )

        assert may_open(mallory["user"], secret["image"])


class TestImporting:
    def test_an_archive_cannot_name_one_either(self, mallory, secret):
        manifest = {
            "format": FORMAT,
            "version": 1,
            "wiki": {"name": "Imported", "slug": "imported"},
            "pages": [{"id": 1, "title": "Loot", "content": naming(secret)}],
        }
        output = io.BytesIO()

        with zipfile.ZipFile(output, "w") as archive:
            archive.writestr(MANIFEST, json.dumps(manifest))

        output.seek(0)

        with pytest.raises(ArchiveError):
            import_archive(output, user=mallory["user"])

        assert not Wiki.objects.filter(slug="imported").exists()
