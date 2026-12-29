"""A selection is deleted, or restored, under the same rules as one
record: ``has_delete_permission(request, obj)`` is asked of each.

``tests.testapp.Contract`` is in the trash's care; here only the reader
who wrote a contract may delete it - "Loan" is someone else's.
"""

from __future__ import annotations

import pytest
from rest_framework.test import APIClient

from generic.sites import site
from generic.trash import move_to_trash
from tests.testapp.models import Contract

pytestmark = pytest.mark.django_db

API = "/api/testapp/contract/"


@pytest.fixture
def client(admin_user) -> APIClient:
    client = APIClient()
    client.force_authenticate(user=admin_user)

    return client


@pytest.fixture
def contracts():
    return {
        title: Contract.objects.create(title=title)
        for title in ("Lease", "Loan", "Supply")
    }


@pytest.fixture(autouse=True)
def not_the_loan(monkeypatch):
    resource = site.get_resource(Contract)

    def has_delete_permission(request, obj=None):
        return obj is None or obj.title != "Loan"

    monkeypatch.setattr(
        resource, "has_delete_permission", has_delete_permission
    )


def run(client, action: str, ids: list[int], trash: bool = False):
    return client.post(
        f"{API}actions/" + ("?_trash=1" if trash else ""),
        {"action": action, "ids": ids},
        format="json",
    )


class TestDeleting:
    def test_one_record_refused_is_refused(self, client, contracts):
        response = client.delete(f"{API}{contracts['Loan'].pk}/")

        assert response.status_code == 403

    def test_so_is_a_selection_holding_it(self, client, contracts):
        response = run(
            client,
            "delete_selected",
            [contracts["Lease"].pk, contracts["Loan"].pk],
        )

        assert response.status_code == 200, response.json()
        assert response.json()["level"] == "error"
        assert "1 of the selected" in response.json()["message"]
        # Nothing went, the allowed one included.
        for contract in contracts.values():
            contract.refresh_from_db()
            assert contract.deleted_at is None

    def test_a_selection_without_it_goes(self, client, contracts):
        response = run(
            client,
            "delete_selected",
            [contracts["Lease"].pk, contracts["Supply"].pk],
        )

        assert response.json()["level"] == "success"
        contracts["Lease"].refresh_from_db()
        assert contracts["Lease"].deleted_at is not None


class TestRestoring:
    def test_a_record_its_reader_may_not_delete_stays_in_the_trash(
        self, client, contracts
    ):
        loan = contracts["Loan"]
        move_to_trash(loan)

        response = run(client, "restore_from_trash", [loan.pk], trash=True)

        assert response.json()["level"] == "error"
        loan.refresh_from_db()
        assert loan.deleted_at is not None

    def test_the_others_come_back(self, client, contracts):
        lease = contracts["Lease"]
        move_to_trash(lease)

        response = run(client, "restore_from_trash", [lease.pk], trash=True)

        assert response.json()["level"] == "success"
        lease.refresh_from_db()
        assert lease.deleted_at is None
