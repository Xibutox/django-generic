"""Deferred messages (``generic.sites.deferred``, ``generic.views.deferred``).

The example declares one of each: a message on each ticket's page and
form (the customer's other open tickets), one on the tickets' list (how
many are overdue), and one of the ticket timeline's own, worked out in
the background. Below them, what a declaration allows and refuses, on a
site of the test's own, and the mixin on views of a project's own.
"""

from __future__ import annotations

import dataclasses
import datetime

import pytest
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import ImproperlyConfigured
from django.http import Http404
from django.test import RequestFactory, override_settings
from django.utils import timezone
from django.views.generic import DetailView, TemplateView

from example.models import Customer, Ticket
from generic.reports import Report
from generic.sites import ModelResource, deferred_message, page, site
from generic.sites.deferred import TASK, to_payload
from generic.sites.site import GenericSite
from generic.tasks.models import TaskRun
from generic.views.deferred import DeferredMessagesMixin
from tests.sites.test_resource_api import user_with
from tests.testapp.models import Author

pytestmark = pytest.mark.django_db


def placeholders(response):
    return {
        item["name"]: item for item in response.context["deferred_messages"]
    }


@pytest.fixture
def customer_tickets(support_desk):
    """The login ticket and the invoice one for the same customer, the
    invoice one open and overdue."""
    customer = Customer.objects.create(name="Northwind", code="NW")
    login, invoice = support_desk["login"], support_desk["invoice"]
    Ticket.objects.filter(pk__in=[login.pk, invoice.pk]).update(
        customer=customer
    )
    Ticket.objects.filter(pk=invoice.pk).update(
        status=Ticket.Status.OPEN,
        due_on=timezone.localdate() - datetime.timedelta(days=3),
    )

    return login, invoice


# ---------------------------------------------------------------------
# The example's messages
# ---------------------------------------------------------------------


class TestOnTheGeneratedPages:
    def test_a_records_page_and_form_draw_its_placeholder(
        self, admin_client, customer_tickets
    ):
        login, _invoice = customer_tickets
        url = f"/api/example/ticket/{login.pk}/messages/other-open/"

        for page_url in (
            f"/example/ticket/{login.pk}/",
            f"/example/ticket/{login.pk}/change/",
        ):
            response = admin_client.get(page_url)

            assert placeholders(response)["other-open"]["url"] == url
            assert b'data-deferred-url="' + url.encode() in response.content
            assert b"generic/js/deferred.js" in response.content

    def test_the_message_is_the_methods_report(
        self, admin_client, customer_tickets
    ):
        login, invoice = customer_tickets
        body = admin_client.get(
            f"/api/example/ticket/{login.pk}/messages/other-open/"
        ).json()

        assert body["message"] == "Northwind has 1 other open ticket."
        assert body["level"] == "warning"
        [line] = body["report"]
        assert line["title"].startswith(invoice.reference)
        assert line["level"] == "warning"
        assert line["url"] == f"/example/ticket/{invoice.pk}/"

    def test_nothing_to_say_is_answered_as_no_message(
        self, admin_client, support_desk
    ):
        login = support_desk["login"]
        body = admin_client.get(
            f"/api/example/ticket/{login.pk}/messages/other-open/"
        ).json()

        assert body == {"empty": True}

    def test_a_message_on_demand_waits_for_its_button(
        self, admin_client, support_desk
    ):
        login = support_desk["login"]
        response = admin_client.get(f"/example/ticket/{login.pk}/")
        compare = placeholders(response)["compare-time"]
        html = response.content.decode()

        assert compare["trigger"] == "click"
        assert compare["button"] == "Compare"
        assert 'data-deferred-trigger="click"' in html
        assert "deferred-message__button" in html
        # Asked for, it answers like any other.
        body = admin_client.get(compare["url"]).json()

        assert body["level"] == "info"
        assert body["message"] == (
            "The team has no closed ticket to compare with."
        )

    def test_the_list_draws_the_resources_message(
        self, admin_client, customer_tickets
    ):
        response = admin_client.get("/example/ticket/")

        assert list(placeholders(response)) == ["overdue"]
        assert admin_client.get(
            "/api/example/ticket/messages/overdue/"
        ).json() == {
            "message": "1 ticket is overdue.",
            "level": "warning",
            "report": [],
            "counts": {},
        }

    def test_a_record_message_is_not_on_the_list_and_back(
        self, admin_client, support_desk
    ):
        login = support_desk["login"]

        assert (
            admin_client.get(
                f"/api/example/ticket/{login.pk}/messages/overdue/"
            ).status_code
            == 404
        )
        assert (
            admin_client.get(
                "/api/example/ticket/messages/other-open/"
            ).status_code
            == 404
        )
        assert (
            admin_client.get(
                "/api/example/ticket/messages/no-such-message/"
            ).status_code
            == 404
        )

    def test_the_resources_permission_and_queryset_guard_it(
        self, client, customer_tickets
    ):
        login, _invoice = customer_tickets
        client.force_login(user_with("view_customer"))

        assert (
            client.get(
                f"/api/example/ticket/{login.pk}/messages/other-open/"
            ).status_code
            == 403
        )
        client.logout()
        assert (
            client.get("/api/example/ticket/messages/overdue/").status_code
            == 403
        )

    def test_a_failing_method_says_so_and_is_logged(
        self, admin_client, support_desk, monkeypatch, caplog
    ):
        resource = site.get_resource(Ticket)

        def broken(request):
            raise RuntimeError("the warehouse is down")

        monkeypatch.setattr(resource, "overdue", broken)
        body = admin_client.get("/api/example/ticket/messages/overdue/").json()

        assert body["level"] == "error"
        assert body["message"] == "This message could not be worked out."
        assert "the warehouse is down" not in str(body)
        assert "the warehouse is down" in caplog.text


class TestInTheBackground:
    def test_a_pages_own_message_runs_as_an_operation(
        self, admin_client, support_desk
    ):
        login = support_desk["login"]
        page_url = f"/example/ticket/{login.pk}/timeline/"
        response = admin_client.get(page_url)
        workload = placeholders(response)["workload"]

        assert workload["url"] == f"{page_url}?_deferred=workload"

        with override_settings(GENERIC={"OPERATION_FALLBACK": "thread"}):
            pending = admin_client.get(workload["url"])

        body = pending.json()
        run = TaskRun.objects.get(task=TASK)

        assert pending.status_code == 202
        assert body["pending"] is True
        assert body["message"] == "Adding up the time logged..."
        assert body["operation"]["id"] == run.pk
        assert run.arguments == {
            "path": page_url,
            "query": "_deferred=workload",
            "name": "workload",
        }

    def test_the_run_finds_the_view_again_and_keeps_the_message(
        self, admin_client, support_desk
    ):
        from example.models import TimeEntry

        login = support_desk["login"]
        TimeEntry.objects.create(
            ticket=login,
            agent=support_desk["camille"],
            spent_on=timezone.localdate(),
            hours="1.50",
        )

        # Worked out here and now: the answer is the message itself.
        with override_settings(GENERIC={"OPERATION_FALLBACK": "inline"}):
            body = admin_client.get(
                f"/example/ticket/{login.pk}/timeline/?_deferred=workload"
            ).json()

        run = TaskRun.objects.get(task=TASK)

        assert body["message"] == "Time logged, by agent"
        assert body["report"][0]["title"] == "Camille Rousseau"
        assert run.status == TaskRun.Status.SUCCESS
        assert run.results == [{"deferred": body}]
        assert run.tree == body["report"]

    def test_a_resources_message_runs_from_its_endpoint(
        self, admin_client, customer_tickets, monkeypatch
    ):
        login, _invoice = customer_tickets
        resource = site.get_resource(Ticket)
        declared = resource.get_deferred_message("other-open")
        monkeypatch.setitem(
            resource.__dict__,
            "_deferred_message_declarations",
            {
                **resource.get_deferred_message_declarations(),
                "other-open": dataclasses.replace(declared, background=True),
            },
        )

        with override_settings(GENERIC={"OPERATION_FALLBACK": "inline"}):
            body = admin_client.get(
                f"/api/example/ticket/{login.pk}/messages/other-open/"
            ).json()

        assert body["message"] == "Northwind has 1 other open ticket."
        assert TaskRun.objects.get(task=TASK).triggered_by.username == (
            "admin"
        )


# ---------------------------------------------------------------------
# Declaring
# ---------------------------------------------------------------------


@pytest.fixture
def other_site():
    created = GenericSite(name="deferred_test")

    yield created

    for resource in created.get_resources():
        created.unregister(resource.model)


def register(other_site, **attributes):
    resource_class = type("AuthorMessages", (ModelResource,), attributes)
    other_site.register(Author, resource_class)

    return other_site.get_resource(Author)


def request_for(user):
    request = RequestFactory().get("/somewhere/")
    request.user = user

    return request


class TestDeclaring:
    def test_names_places_and_order(self, other_site):
        @deferred_message
        def first_one(self, request, author):
            return "ok"

        @deferred_message("Counting...", detail=False, name="count")
        def counting(self, request):
            return "ok"

        resource = register(other_site, first_one=first_one, counting=counting)
        declared = resource.get_deferred_message_declarations()

        assert list(declared) == ["first-one", "count"]
        assert declared["first-one"].places() == ("summary",)
        assert declared["first-one"].get_placeholder() == "Working..."
        assert declared["count"].places() == ("list",)

    @pytest.mark.parametrize(
        ("options", "error"),
        [
            ({"name": "Bad Name"}, "lower case"),
            ({"on": ("list",)}, "may show on change, summary"),
            ({"on": "nowhere"}, "not on 'nowhere'"),
            ({"when": "no_such_method"}, "no such method"),
            ({"trigger": "hover"}, "'load' or 'click'"),
        ],
    )
    def test_a_declaration_that_cannot_work_is_refused(
        self, other_site, options, error
    ):
        @deferred_message(**options)
        def message(self, request, author):
            return "ok"

        with pytest.raises(ImproperlyConfigured, match=error):
            register(other_site, message=message)

    def test_a_record_message_may_show_on_a_records_page(self, other_site):
        @page(detail=True, template="x.html")
        def letters(self, request, author):
            return {}

        @deferred_message(on=("letters",))
        def message(self, request, author):
            return "ok"

        resource = register(other_site, letters=letters, message=message)

        assert resource.get_deferred_message("message").places() == (
            "letters",
        )

    def test_when_and_permission_choose_who_sees_it(
        self, other_site, admin_user, django_user_model
    ):
        @deferred_message(when=lambda request, author: author.name == "Ada")
        def for_ada(self, request, author):
            return "ok"

        @deferred_message(permission="change")
        def for_editors(self, request, author):
            return "ok"

        resource = register(
            other_site, for_ada=for_ada, for_editors=for_editors
        )
        ada = Author.objects.create(name="Ada")
        ursula = Author.objects.create(name="Ursula")
        names = [
            declared.name
            for declared in resource.get_deferred_messages(
                request_for(admin_user), "summary", ada
            )
        ]

        assert names == ["for-ada", "for-editors"]
        assert [
            declared.name
            for declared in resource.get_deferred_messages(
                request_for(admin_user), "summary", ursula
            )
        ] == ["for-editors"]
        # Hidden: answered as no message, nothing worked out.
        assert resource.answer_deferred_message(
            request_for(admin_user), "for-ada", ursula
        ) == ({"empty": True}, 200)

        with pytest.raises(Exception) as refused:
            resource.answer_deferred_message(
                request_for(AnonymousUser()), "for-ada", ada
            )

        assert refused.type.__name__ == "PermissionDenied"


class TestPayload:
    @pytest.mark.parametrize(
        ("result", "expected"),
        [
            (None, {"empty": True}),
            ("Done", {"message": "Done", "level": "success"}),
            (
                ("Careful", "warning"),
                {"message": "Careful", "level": "warning"},
            ),
            ({"message": "Hi"}, {"message": "Hi", "level": "info"}),
        ],
    )
    def test_what_a_method_may_return(self, result, expected):
        payload = to_payload(result)

        for key, value in expected.items():
            assert payload[key] == value

    def test_a_report_keeps_its_tree(self):
        report = Report(title="Checked")
        report.warning("No address")

        payload = to_payload(report)

        assert payload["message"] == "Checked"
        assert payload["level"] == "warning"
        assert payload["report"][0]["title"] == "No address"

    def test_an_unknown_level_is_refused(self):
        with pytest.raises(ValueError, match="level"):
            to_payload(("Hm", "loud"))


# ---------------------------------------------------------------------
# On a view of the project's own
# ---------------------------------------------------------------------


class TestTheMixin:
    def test_the_view_answers_its_message_at_its_own_address(self, admin_user):
        class Planning(DeferredMessagesMixin, TemplateView):
            template_name = "generic/base.html"

            @deferred_message("Checking the load...")
            def load(self):
                return ("Two teams are over 100%.", "warning")

            @deferred_message(when=lambda view: False)
            def hidden(self):
                raise AssertionError("never worked out")

            def get(self, request, *args, **kwargs):
                # A get() of the view's own does not hide the messages.
                return super().get(request, *args, **kwargs)

        page_response = Planning.as_view()(request_for(admin_user))
        page_response.render()

        assert page_response.context_data["deferred_messages"] == [
            {
                "name": "load",
                "url": "/somewhere/?_deferred=load",
                "placeholder": "Checking the load...",
                "trigger": "load",
                "button": "",
            }
        ]
        assert b'data-deferred-url="/somewhere/?_deferred=load"' in (
            page_response.content
        )

        factory = RequestFactory()

        def ask(name):
            request = factory.get("/somewhere/", {"_deferred": name})
            request.user = admin_user

            return Planning.as_view()(request)

        assert ask("load").status_code == 200
        assert b"Two teams are over 100%." in ask("load").content
        assert ask("hidden").content == b'{"empty": true}'

        with pytest.raises(Http404):
            ask("nothing")

    def test_the_record_is_found_first(self, admin_user):
        author = Author.objects.create(name="Ada")

        class AuthorView(DeferredMessagesMixin, DetailView):
            model = Author
            template_name = "generic/base.html"

            @deferred_message
            def greeting(self):
                return f"Hello {self.object.name}"

        request = RequestFactory().get("/a/", {"_deferred": "greeting"})
        request.user = admin_user
        response = AuthorView.as_view()(request, pk=author.pk)

        assert b"Hello Ada" in response.content

    def test_the_wrong_order_is_refused(self):
        with pytest.raises(ImproperlyConfigured, match="before the Django"):

            class Wrong(TemplateView, DeferredMessagesMixin):
                pass

    def test_a_page_may_place_one_message_itself(self):
        from django.template import Context, Template

        rendered = Template(
            '{% load generic_ui %}{% deferred_message "b" %}'
        ).render(
            Context(
                {
                    "deferred_messages": [
                        {"name": "a", "url": "/a/", "placeholder": "A"},
                        {"name": "b", "url": "/b/", "placeholder": "B"},
                    ]
                }
            )
        )

        assert 'data-deferred-url="/b/"' in rendered
        assert "/a/" not in rendered


def test_the_operation_is_registered():
    from generic.tasks.registry import registry

    definition = registry.get(TASK)

    assert definition is not None
    assert definition.catalogue is False
    assert definition.report == ("page",)
