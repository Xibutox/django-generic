"""Wikis, their members, their pages, and the versions the pages went
through."""

from __future__ import annotations

import re
from datetime import timedelta
from typing import Any

from django.conf import settings
from django.db import models
from django.db.models import Count, Q
from django.urls import reverse
from django.utils import timezone
from django.utils.module_loading import import_string
from django.utils.translation import gettext_lazy as _

from generic.conf import generic_settings
from generic.wiki.sanitize import clean_html


def plain_text(html: str | None) -> str:
    """A page's words, a line per block: what a search matches."""
    from generic.wiki.diff import lines_of

    return "\n".join(lines_of(html))


#: Versions kept per page, unless ``GENERIC["WIKI_MAX_REVISIONS"]``
#: says otherwise; older ones are dropped as new ones come.
MAX_REVISIONS = 50


def max_revisions() -> int | None:
    """Versions kept per page: the setting; None keeps every one."""
    value = generic_settings.WIKI_MAX_REVISIONS

    return None if value is None else max(int(value), 1)


#: Addresses of the wiki's own routes: no wiki may take them.
RESERVED_WIKI_SLUGS = frozenset(
    {"api", "images", "files", "invitations", "shared"}
)

#: The wiki the pages written before there were several land in.
DEFAULT_WIKI_SLUG = "main"

#: Who reads and who writes a wiki (``Wiki.access``).
ACCESS_OPEN = "open"
ACCESS_PROTECTED = "protected"
ACCESS_PRIVATE = "private"

#: What a member may do in a wiki (``WikiMember.role``), least first.
ROLE_READER = "reader"
ROLE_EDITOR = "editor"
ROLE_MANAGER = "manager"
ROLES = (ROLE_READER, ROLE_EDITOR, ROLE_MANAGER)

#: The roles that write pages.
WRITER_ROLES = (ROLE_EDITOR, ROLE_MANAGER)

#: What :func:`generic.wiki.access.role_in` answers for a wiki's owner.
ROLE_OWNER = "owner"


def memberships(user: Any) -> Any:
    """The rows making ``user`` a member of a wiki: their own, and
    those of their groups."""
    return WikiMember.objects.filter(
        Q(user=user) | Q(group__in=user.groups.all())
    )


class WikiQuerySet(models.QuerySet):
    def readable_by(self, user: Any) -> "WikiQuerySet":
        """The wikis ``user`` may read: every one, for anyone signed in,
        unless ``GENERIC["WIKI_ACCESS"]`` narrows them.

        The one place the wikis a reader sees are decided: the menu,
        the pages, the API, the search, the dashboard and the PDF all
        go through it.
        """
        if not getattr(user, "is_authenticated", False):
            return self.none()

        wikis = self

        # A private wiki is its owner's and its members'.
        if not user.is_superuser:
            wikis = wikis.filter(
                ~Q(access=ACCESS_PRIVATE)
                | Q(owner=user)
                | Q(pk__in=memberships(user).values("wiki"))
            )

        access = generic_settings.WIKI_ACCESS

        if not access:
            return wikis

        if isinstance(access, str):
            access = import_string(access)

        return access(user, wikis)

    def writable_by(self, user: Any) -> "WikiQuerySet":
        """The wikis ``user`` may write pages in: the open ones they
        read, those they own and those they are an editor or a manager
        of - unless ``GENERIC["WIKI_EDIT_ACCESS"]`` narrows them further.

        Only *where*: what they may do there - add, change, delete a
        page - is :func:`generic.wiki.access.page_rights`.
        """
        readable = self.readable_by(user)
        access = generic_settings.WIKI_EDIT_ACCESS

        if not getattr(user, "is_authenticated", False):
            return readable

        if not user.is_superuser:
            readable = readable.filter(
                Q(access=ACCESS_OPEN)
                | Q(owner=user)
                | Q(
                    pk__in=memberships(user)
                    .filter(role__in=WRITER_ROLES)
                    .values("wiki")
                )
            )

        if not access:
            return readable

        if isinstance(access, str):
            access = import_string(access)

        return access(user, readable)

    def with_page_count(self) -> "WikiQuerySet":
        """Each wiki with ``page_count``: its pages, those in the trash
        left out."""
        return self.annotate(
            page_count=Count("pages", filter=Q(pages__deleted_at__isnull=True))
        )

    def default(self) -> "Wiki":
        """The first wiki, made when there is none: where a page saved
        without a wiki goes."""
        wiki = self.model.objects.order_by("position", "name", "pk").first()

        if wiki is None:
            slug = DEFAULT_WIKI_SLUG
            index = 2

            # A wiki in the trash keeps its address.
            while Wiki.all_objects.filter(slug=slug).exists():
                slug = f"{DEFAULT_WIKI_SLUG}-{index}"
                index += 1

            wiki = self.model.objects.create(slug=slug, name="Wiki")

        return wiki


class LiveManager(models.Manager):
    """What is not in the trash: what every screen, search and export
    reads. ``all_objects`` holds the rest too."""

    def get_queryset(self) -> Any:
        return super().get_queryset().filter(deleted_at__isnull=True)


class Trashed(models.Model):
    """When a wiki or a page was moved to the trash, and by whom
    (``generic.trash.Trashable``'s two fields)."""

    deleted_at = models.DateTimeField(
        _("deleted at"), null=True, blank=True, editable=False, db_index=True
    )
    deleted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("deleted by"),
        on_delete=models.SET_NULL,
        related_name="+",
        null=True,
        blank=True,
        editable=False,
    )

    class Meta:
        abstract = True


class Wiki(Trashed):
    """A set of pages with a menu of its own: a team's handbook, a
    product's documentation, the procedures of a site."""

    ACCESS = (
        (ACCESS_OPEN, _("Open: everyone signed in reads and writes")),
        (
            ACCESS_PROTECTED,
            _("Protected: everyone signed in reads, its editors write"),
        ),
        (ACCESS_PRIVATE, _("Private: only its members read")),
    )

    name = models.CharField(_("name"), max_length=200)
    slug = models.SlugField(
        _("address"),
        max_length=120,
        unique=True,
        allow_unicode=True,
        help_text=_("The part of the URL naming the wiki."),
    )
    description = models.TextField(_("description"), blank=True, default="")
    position = models.PositiveIntegerField(
        _("position"),
        default=0,
        help_text=_("Order among the wikis."),
    )
    created_at = models.DateTimeField(_("created at"), default=timezone.now)
    #: Who reads it and who writes in it: see ``readable_by`` and
    #: ``writable_by``. Open is what a wiki was before it had members.
    access = models.CharField(
        _("access"), max_length=20, choices=ACCESS, default=ACCESS_OPEN
    )
    #: The secret of its read-only link for anyone, signed in or not
    #: (generic.wiki.sharing); none: not shared.
    share_token = models.CharField(
        _("public link"),
        max_length=64,
        unique=True,
        null=True,
        blank=True,
        editable=False,
    )
    #: Whoever made it: reads it, writes in it, manages its members and
    #: may delete it, whatever the groups say.
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("owner"),
        on_delete=models.SET_NULL,
        related_name="+",
        null=True,
        blank=True,
    )

    objects = LiveManager.from_queryset(WikiQuerySet)()
    all_objects = WikiQuerySet.as_manager()

    class Meta:
        ordering = ("position", "name")
        verbose_name = _("wiki")
        verbose_name_plural = _("wikis")

    def __str__(self) -> str:
        return self.name

    def get_absolute_url(self) -> str:
        return reverse("generic_wiki:wiki", kwargs={"wiki": self.slug})

    def get_pdf_url(self) -> str:
        return reverse("generic_wiki:pdf", kwargs={"wiki": self.slug})

    def get_archive_url(self) -> str:
        """The wiki as an archive to import elsewhere."""
        return reverse("generic_wiki:archive", kwargs={"wiki": self.slug})


class WikiMember(models.Model):
    """A person - or a group, each of its people - given a role in a
    wiki: a reader reads it, an editor writes its pages, a manager also
    renames it and says who its members are."""

    ROLE_CHOICES = (
        (ROLE_READER, _("Reader")),
        (ROLE_EDITOR, _("Editor")),
        (ROLE_MANAGER, _("Manager")),
    )

    wiki = models.ForeignKey(
        Wiki,
        verbose_name=_("wiki"),
        on_delete=models.CASCADE,
        related_name="members",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("user"),
        on_delete=models.CASCADE,
        related_name="+",
        null=True,
        blank=True,
    )
    group = models.ForeignKey(
        "auth.Group",
        verbose_name=_("group"),
        on_delete=models.CASCADE,
        related_name="+",
        null=True,
        blank=True,
    )
    role = models.CharField(
        _("role"), max_length=20, choices=ROLE_CHOICES, default=ROLE_READER
    )

    class Meta:
        ordering = ("wiki", "pk")
        verbose_name = _("wiki member")
        verbose_name_plural = _("wiki members")
        constraints = [
            models.UniqueConstraint(
                fields=("wiki", "user"), name="generic_wiki_member_user"
            ),
            models.UniqueConstraint(
                fields=("wiki", "group"), name="generic_wiki_member_group"
            ),
            # A person or a group: one of the two, never both.
            models.CheckConstraint(
                condition=(
                    Q(user__isnull=False, group__isnull=True)
                    | Q(user__isnull=True, group__isnull=False)
                ),
                name="generic_wiki_member_one",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.user or self.group} ({self.role})"


class WikiPage(Trashed):
    #: Left empty, the first wiki: what code written before there were
    #: several wikis keeps doing.
    wiki = models.ForeignKey(
        Wiki,
        verbose_name=_("wiki"),
        on_delete=models.CASCADE,
        related_name="pages",
    )
    title = models.CharField(_("title"), max_length=200)
    #: Unique within its wiki.
    slug = models.SlugField(
        _("address"),
        max_length=120,
        allow_unicode=True,
        help_text=_("The end of the page's URL."),
    )
    parent = models.ForeignKey(
        "self",
        verbose_name=_("parent page"),
        on_delete=models.SET_NULL,
        related_name="children",
        null=True,
        blank=True,
    )
    position = models.PositiveIntegerField(
        _("position"),
        default=0,
        help_text=_("Order among its sibling pages in the menu."),
    )
    #: Clean HTML: see sanitize.py.
    content = models.TextField(_("content"), blank=True, default="")
    #: The content's words, without its HTML: what a search reads, and
    #: where an excerpt is cut from. Written by ``save``.
    text = models.TextField(_("text"), blank=True, default="", editable=False)
    #: Offered as the start of a new page of its wiki.
    is_template = models.BooleanField(
        _("template"),
        default=False,
        help_text=_("Offered as the start of a new page of its wiki."),
    )
    show_on_dashboard = models.BooleanField(
        _("show on the dashboard"),
        default=False,
    )
    created_at = models.DateTimeField(_("created at"), default=timezone.now)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("created by"),
        on_delete=models.SET_NULL,
        related_name="+",
        null=True,
        blank=True,
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("updated by"),
        on_delete=models.SET_NULL,
        related_name="+",
        null=True,
        blank=True,
    )

    objects = LiveManager()
    all_objects = models.Manager()

    class Meta:
        ordering = ("position", "title")
        verbose_name = _("wiki page")
        verbose_name_plural = _("wiki pages")
        constraints = [
            models.UniqueConstraint(
                fields=("wiki", "slug"), name="generic_wiki_page_slug"
            )
        ]

    def __str__(self) -> str:
        return self.title

    def get_absolute_url(self) -> str:
        return reverse(
            "generic_wiki:page",
            kwargs={"wiki": self.wiki.slug, "slug": self.slug},
        )

    def save(self, *args, **kwargs) -> None:
        if self.wiki_id is None:
            # A subpage lives in its parent's wiki.
            self.wiki = (
                self.parent.wiki
                if self.parent is not None
                else Wiki.objects.default()
            )

        # Whatever the way in - the API, the admin, a script - only
        # clean HTML is stored.
        self.content = clean_html(self.content)
        self.text = plain_text(self.content)

        update_fields = kwargs.get("update_fields")

        if update_fields is not None and "content" in update_fields:
            kwargs["update_fields"] = {*update_fields, "text"}

        super().save(*args, **kwargs)

    def get_ancestors(self) -> list["WikiPage"]:
        """From the top of the menu down to this page's parent."""
        chain = []
        seen = {self.pk}
        node = self.parent

        # A loop in the data must not hang a page.
        while node is not None and node.pk not in seen:
            chain.append(node)
            seen.add(node.pk)
            node = node.parent

        return list(reversed(chain))

    def attachments(self) -> list[dict[str, Any]]:
        """The images and files this page shows, in the page's order.

        Read from the text itself - an upload belongs to whichever page
        links to it - once each, and only those still stored in the
        database: ``{"kind", "id", "name", "size", "url"}``.
        """
        return attachments_in(self.content)

    def backlinks(self) -> Any:
        """The live pages of the wikis linking to this one - by its
        address, with or without an anchor after it."""
        address = self.get_absolute_url()

        return (
            WikiPage.objects.filter(content__contains=f'href="{address}')
            .exclude(pk=self.pk)
            .select_related("wiki")
            .order_by("wiki__position", "wiki__name", "title")
        )

    def current_revision(self) -> "WikiRevision | None":
        """The version in the history holding the page's text as it
        stands - the one a restore brought back - if any."""
        return self.revisions.filter(
            title=self.title, content=self.content
        ).first()


class WikiInvitationQuerySet(models.QuerySet):
    def pending(self) -> "WikiInvitationQuerySet":
        """Neither accepted nor too old to be."""
        days = generic_settings.WIKI_INVITATION_DAYS
        since = timezone.now() - timedelta(days=days)

        return self.filter(accepted_at__isnull=True, created_at__gte=since)


class WikiInvitation(models.Model):
    """Someone asked by e-mail to join a wiki, with a role.

    The e-mail holds a link with a secret; only its digest is kept
    (``token``). Whoever opens the link, signed in with that e-mail
    address, becomes a member - once, and within
    ``GENERIC["WIKI_INVITATION_DAYS"]``.
    """

    wiki = models.ForeignKey(
        Wiki,
        verbose_name=_("wiki"),
        on_delete=models.CASCADE,
        related_name="invitations",
    )
    email = models.EmailField(_("e-mail address"))
    role = models.CharField(
        _("role"),
        max_length=20,
        choices=WikiMember.ROLE_CHOICES,
        default=ROLE_READER,
    )
    token = models.CharField(_("token"), max_length=64, unique=True)
    invited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("invited by"),
        on_delete=models.SET_NULL,
        related_name="+",
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(_("created at"), default=timezone.now)
    accepted_at = models.DateTimeField(_("accepted at"), null=True, blank=True)
    accepted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("accepted by"),
        on_delete=models.SET_NULL,
        related_name="+",
        null=True,
        blank=True,
    )

    objects = WikiInvitationQuerySet.as_manager()

    class Meta:
        ordering = ("-created_at", "-pk")
        verbose_name = _("wiki invitation")
        verbose_name_plural = _("wiki invitations")

    def __str__(self) -> str:
        return f"{self.email} -> {self.wiki_id} ({self.role})"

    @property
    def expires_at(self) -> Any:
        return self.created_at + timedelta(
            days=generic_settings.WIKI_INVITATION_DAYS
        )


class WikiRedirect(models.Model):
    """An address a page had: kept when the page takes another, so
    that links, bookmarks and e-mails keep leading to it. A page at
    that address again takes precedence."""

    wiki = models.ForeignKey(
        Wiki,
        verbose_name=_("wiki"),
        on_delete=models.CASCADE,
        related_name="+",
    )
    slug = models.SlugField(_("address"), max_length=120, allow_unicode=True)
    page = models.ForeignKey(
        "WikiPage",
        verbose_name=_("page"),
        on_delete=models.CASCADE,
        related_name="redirects",
    )
    created_at = models.DateTimeField(_("created at"), default=timezone.now)

    class Meta:
        verbose_name = _("wiki redirect")
        verbose_name_plural = _("wiki redirects")
        constraints = [
            models.UniqueConstraint(
                fields=("wiki", "slug"), name="generic_wiki_redirect_slug"
            )
        ]

    def __str__(self) -> str:
        return f"{self.slug} -> {self.page_id}"


class WikiComment(models.Model):
    """A word on a page, below it: plain text, by whoever reads it."""

    page = models.ForeignKey(
        "WikiPage",
        verbose_name=_("page"),
        on_delete=models.CASCADE,
        related_name="comments",
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("author"),
        on_delete=models.SET_NULL,
        related_name="+",
        null=True,
        blank=True,
    )
    body = models.TextField(_("comment"))
    created_at = models.DateTimeField(_("created at"), default=timezone.now)

    class Meta:
        ordering = ("created_at", "pk")
        verbose_name = _("wiki comment")
        verbose_name_plural = _("wiki comments")

    def __str__(self) -> str:
        return self.body[:50]


class WikiRevision(models.Model):
    """A version of a page: kept to read it again and to restore it.

    A text is in the history once: restoring a version brings that
    entry back as the page's text rather than writing it again.
    """

    page = models.ForeignKey(
        WikiPage,
        verbose_name=_("page"),
        on_delete=models.CASCADE,
        related_name="revisions",
    )
    title = models.CharField(_("title"), max_length=200)
    content = models.TextField(_("content"), blank=True, default="")
    #: When this version was written, and by whom.
    created_at = models.DateTimeField(_("written at"), default=timezone.now)
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("author"),
        on_delete=models.SET_NULL,
        related_name="+",
        null=True,
        blank=True,
    )

    class Meta:
        ordering = ("-created_at", "-pk")
        verbose_name = _("wiki revision")
        verbose_name_plural = _("wiki revisions")

    def __str__(self) -> str:
        return f"{self.title} ({self.created_at:%Y-%m-%d %H:%M})"

    def get_absolute_url(self) -> str:
        return reverse(
            "generic_wiki:revision",
            kwargs={
                "wiki": self.page.wiki.slug,
                "slug": self.page.slug,
                "revision": self.pk,
            },
        )

    @classmethod
    def keep(cls, page: WikiPage) -> "WikiRevision":
        """Record ``page`` as it stands, and drop the oldest versions.

        A text already in the history - the page was restored to it -
        is not recorded twice: its entry is returned.
        """
        existing = cls.objects.filter(
            page=page, title=page.title, content=page.content
        ).first()

        if existing is not None:
            return existing

        revision = cls.objects.create(
            page=page,
            title=page.title,
            content=page.content,
            created_at=page.updated_at or timezone.now(),
            author_id=page.updated_by_id,
        )
        limit = max_revisions()
        stale = (
            list(
                cls.objects.filter(page=page).values_list("pk", flat=True)[
                    limit:
                ]
            )
            if limit is not None
            else []
        )

        if stale:
            cls.objects.filter(pk__in=stale).delete()

        return revision


class WikiImage(models.Model):
    """An image uploaded from the editor, shown in a page by its address.

    Not attached to a page: a page holds ``<img src="/wiki/images/7/">``
    like any other image, and an image may be shown by several pages -
    or by an earlier version of one, which is why nothing deletes it
    when a page stops showing it.
    """

    file = models.FileField(_("file"), upload_to="wiki/images/%Y/%m/")
    #: The wiki it was uploaded into: whoever reads that wiki opens it.
    #: Empty for an upload from before wikis had readers of their own -
    #: then whoever reads a page showing it does (``access.may_open``).
    wiki = models.ForeignKey(
        Wiki,
        verbose_name=_("wiki"),
        on_delete=models.SET_NULL,
        related_name="+",
        null=True,
        blank=True,
    )
    original_name = models.CharField(
        _("original name"), max_length=255, blank=True, default=""
    )
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("uploaded by"),
        on_delete=models.SET_NULL,
        related_name="+",
        null=True,
        blank=True,
    )
    uploaded_at = models.DateTimeField(_("uploaded at"), default=timezone.now)

    class Meta:
        ordering = ("-uploaded_at", "-pk")
        verbose_name = _("wiki image")
        verbose_name_plural = _("wiki images")

    def __str__(self) -> str:
        return self.original_name or self.file.name

    def get_absolute_url(self) -> str:
        return reverse("generic_wiki:image", kwargs={"pk": self.pk})


class WikiFile(models.Model):
    """A file attached from the editor - a PDF, a spreadsheet, an
    archive - shown in a page as a block linking to its address.

    Like :class:`WikiImage`, not attached to a page: a page holds
    ``<p class="wiki-file"><a href="/wiki/files/7/">plan.pdf</a></p>``,
    and the file stays while any version of any page may link to it.
    """

    file = models.FileField(_("file"), upload_to="wiki/files/%Y/%m/")
    #: The wiki it was uploaded into: whoever reads that wiki opens it.
    #: Empty for an upload from before wikis had readers of their own -
    #: then whoever reads a page showing it does (``access.may_open``).
    wiki = models.ForeignKey(
        Wiki,
        verbose_name=_("wiki"),
        on_delete=models.SET_NULL,
        related_name="+",
        null=True,
        blank=True,
    )
    original_name = models.CharField(
        _("original name"), max_length=255, blank=True, default=""
    )
    #: Bytes, kept so that a page lists its files without opening them.
    size = models.PositiveBigIntegerField(_("size"), default=0)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("uploaded by"),
        on_delete=models.SET_NULL,
        related_name="+",
        null=True,
        blank=True,
    )
    uploaded_at = models.DateTimeField(_("uploaded at"), default=timezone.now)

    class Meta:
        ordering = ("-uploaded_at", "-pk")
        verbose_name = _("wiki file")
        verbose_name_plural = _("wiki files")

    def __str__(self) -> str:
        return self.original_name or self.file.name

    def get_absolute_url(self) -> str:
        return reverse("generic_wiki:file", kwargs={"pk": self.pk})


def _address_pattern(kind: str) -> str:
    """The address of a ``kind`` upload, wherever the wiki is mounted, as
    a pattern whose group ``<kind>`` is its id."""
    sample = reverse(f"generic_wiki:{kind}", kwargs={"pk": 4242})

    return re.escape(sample).replace("4242", rf"(?P<{kind}>\d+)")


def uploads_named_in(text: str | None) -> list[tuple[str, int]]:
    """Every upload whose address ``text`` holds, anywhere - in an
    attribute or as plain words - as ``(kind, id)``, once each.

    Wider than :func:`attachments_in` on purpose: a page grants reading
    whatever address it holds (:func:`generic.wiki.access.may_open`).
    """
    if not text:
        return []

    addresses = "|".join(_address_pattern(kind) for kind in ("image", "file"))
    found: list[tuple[str, int]] = []

    for match in re.finditer(addresses, text):
        kind = "image" if match.group("image") else "file"
        key = (kind, int(match.group(kind)))

        if key not in found:
            found.append(key)

    return found


def attachments_in(html: str | None) -> list[dict[str, Any]]:
    """The uploads ``html`` links to or shows, in order, once each."""
    if not html:
        return []

    kinds = {"image": WikiImage, "file": WikiFile}
    addresses = "|".join(_address_pattern(kind) for kind in kinds)
    pattern = re.compile(rf"""(?:src|href)=["'](?:{addresses})["']""")
    found: list[tuple[str, int]] = []

    for match in pattern.finditer(html):
        kind = "image" if match.group("image") else "file"
        key = (kind, int(match.group(kind)))

        if key not in found:
            found.append(key)

    stored = {
        kind: model.objects.in_bulk(
            [pk for found_kind, pk in found if found_kind == kind]
        )
        for kind, model in kinds.items()
    }
    attachments = []

    for kind, pk in found:
        upload = stored[kind].get(pk)

        if upload is not None:
            attachments.append(
                {
                    "kind": kind,
                    "id": pk,
                    "name": str(upload),
                    "size": upload.size if kind == "file" else None,
                    "url": upload.get_absolute_url(),
                }
            )

    return attachments
