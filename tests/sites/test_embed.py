"""A resource's features in a class-based view of the project's own
(``generic.sites.ResourceMixin``) and anywhere in a template
(``{% generic_table %}``, ``{% generic_related %}``).

The example's ``CustomerDeskView`` - ``/example/customers/<pk>/desk/``
in the test URLconf - shows a customer's tickets and hours, and every
ticket of the desk.
"""

from __future__ import annotations

import pytest
from django.contrib.auth.models import Permission
from django.core.exceptions import ImproperlyConfigured
from django.template import Context, Template
from django.test import RequestFactory
from django.views.generic import TemplateView

from example.models import Customer, Ticket
from generic.sites import ModelResource, ResourceMixin, site
from tests.factories import UserFactory

pytestmark = pytest.mark.django_db


def person(*codenames):
    user = UserFactory()
    user.user_permissions.set(
        Permission.objects.filter(
            content_type__app_label="example", codename__in=codenames
        )
    )

    return user


@pytest.fixture
def customer(support_desk):
    customer = Customer.objects.create(name="Ville de Grenoble", code="VDG")
    Ticket.objects.filter(pk=support_desk["login"].pk).update(
        customer=customer
    )

    return customer


def desk(customer) -> str:
    return f"/example/customers/{customer.pk}/desk/"


class TestTheView:
    def test_a_reader_of_the_resource_opens_it(self, client, customer):
        client.force_login(
            person("view_customer", "view_ticket", "view_timeentry")
        )

        response = client.get(desk(customer))

        assert response.status_code == 200
        assert response.context["object"] == customer
        assert response.context["resource"].model is Customer
        assert response.context["page_title"] == ("Desk for Ville de Grenoble")
        html = response.content.decode()
        # The customer's tickets, its hours, the desk's tickets.
        assert html.count("js-generic-datatable") == 3
        assert "/api/example/ticket/" in html

    def test_without_the_resource_s_permission_it_is_refused(
        self, client, customer
    ):
        client.force_login(person("view_ticket"))

        assert client.get(desk(customer)).status_code == 403

    def test_signed_out_it_asks_to_sign_in(self, client, customer):
        response = client.get(desk(customer))

        assert response.status_code == 302
        assert "login" in response["Location"]

    def test_a_record_that_is_not_there_is_not_found(self, client, db):
        client.force_login(person("view_customer"))

        assert client.get("/example/customers/999999/desk/").status_code == (
            404
        )

    def test_a_record_its_queryset_hides_is_not_found(
        self, client, customer, monkeypatch
    ):
        resource = site.get_resource(Customer)
        monkeypatch.setattr(
            resource,
            "get_queryset",
            lambda request: Customer.objects.none(),
        )
        client.force_login(person("view_customer"))

        assert client.get(desk(customer)).status_code == 404

    def test_what_the_reader_may_not_see_is_not_drawn(self, client, customer):
        # The customer, but neither its tickets nor its hours.
        client.force_login(person("view_customer"))

        response = client.get(desk(customer))

        assert response.status_code == 200
        assert "js-generic-datatable" not in response.content.decode()


class TestDeclaring:
    def view(self, declared, user):
        class Page(ResourceMixin, TemplateView):
            resource = declared
            template_name = "generic/datatable.html"

        request = RequestFactory().get("/")
        request.user = user
        request.session = {}

        return Page.as_view()(request)

    @pytest.mark.parametrize(
        "declared", ["example.customer", "EXAMPLE.Customer", Customer]
    )
    def test_a_label_or_a_model_names_it(self, declared):
        response = self.view(declared, person("view_customer"))

        assert response.status_code == 200

    def test_the_resource_class_names_it(self):
        declared = type(site.get_resource(Customer))

        assert issubclass(declared, ModelResource)
        assert self.view(declared, person("view_customer")).status_code == (
            200
        )

    def test_a_name_of_nothing_says_so(self):
        with pytest.raises(ImproperlyConfigured, match="names no registered"):
            self.view("example.nothing", person("view_customer"))


class TestTheTags:
    def render(self, text: str, user, **context) -> str:
        request = RequestFactory().get("/")
        request.user = user

        return Template("{% load generic_ui %}" + text).render(
            Context({"request": request, **context})
        )

    def test_a_table_by_its_label(self, db):
        html = self.render(
            '{% generic_table "example.ticket" key="mine" %}',
            person("view_ticket"),
        )

        assert 'id="table-mine"' in html
        assert "/api/example/ticket/" in html
        # A layout of its own on this page.
        assert ".in.mine" in html

    def test_nothing_for_a_reader_who_may_not_see_it(self, db):
        html = self.render(
            '{% generic_table "example.ticket" %}', person("view_customer")
        )

        assert html.strip() == ""

    def test_a_label_of_nothing_says_so(self, db):
        with pytest.raises(ImproperlyConfigured):
            self.render(
                '{% generic_table "example.nothing" %}', person("view_ticket")
            )

    def test_a_related_table_of_a_record(self, customer):
        html = self.render(
            '{% generic_related customer "tickets" %}',
            person("view_customer", "view_ticket"),
            customer=customer,
        )

        assert f'id="related-customer-{customer.pk}-tickets"' in html
        assert "_related" in html

    def test_a_related_table_needs_its_rows_permission(self, customer):
        html = self.render(
            '{% generic_related customer "tickets" %}',
            person("view_customer"),
            customer=customer,
        )

        assert html.strip() == ""

    def test_a_related_table_of_nothing_says_so(self, customer):
        with pytest.raises(ImproperlyConfigured, match="no related table"):
            self.render(
                '{% generic_related customer "nothing" %}',
                person("view_customer", "view_ticket"),
                customer=customer,
            )
