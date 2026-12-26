from datetime import datetime
from uuid import uuid4

from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils.html import strip_tags
from django.utils.translation import get_language

from posts.reading_time import calculate_reading_time
from utils.slug import generate_unique_slug


class Post(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)

    slug = models.CharField(max_length=64, db_index=True)
    type = models.CharField(max_length=32, db_index=True)

    author = models.CharField(max_length=64)
    url = models.URLField(null=True, blank=True)
    title = models.CharField(max_length=512, null=True, blank=True)
    subtitle = models.CharField(max_length=512, null=True, blank=True)
    image = models.URLField(null=True, blank=True)
    social_title_color = models.CharField("Превью ссылки", max_length=7, null=True, blank=True)

    og_title = models.CharField(max_length=512, null=True, blank=True)
    og_image = models.URLField(null=True, blank=True)
    og_description = models.TextField(null=True, blank=True)
    announce_text = models.TextField(null=True, blank=True)

    text = models.TextField(null=True, blank=True)
    html_cache = models.TextField(null=True, blank=True)

    data = models.JSONField(null=True, blank=True)

    css = models.TextField(null=True, blank=True)

    created_at = models.DateTimeField()
    published_at = models.DateTimeField()
    updated_at = models.DateTimeField()

    view_count = models.PositiveIntegerField(default=0)
    word_count = models.PositiveIntegerField(default=0)
    reading_time = models.PositiveIntegerField(default=5, editable=False)

    is_raw_html = models.BooleanField(default=False)
    is_visible = models.BooleanField(default=True)
    is_members_only = models.BooleanField(default=False)
    is_visible_on_home_page = models.BooleanField(default=False)

    lang = models.CharField(max_length=2, default=settings.LANGUAGE_CODE)

    class Meta:
        db_table = "posts"
        ordering = ("-created_at",)
        unique_together = [["slug", "lang"]]

    def __unicode__(self):
        return f"{self.type}/{self.slug}"

    @classmethod
    def visible_objects(cls):
        return cls.objects.filter(
            is_visible=True,
            published_at__lte=datetime.utcnow(),
            lang=get_language()
        ).order_by("-published_at")

    def save(self, flush_cache=True, *args, **kwargs):
        update_fields = kwargs.get("update_fields")
        if update_fields is not None:
            update_fields = set(update_fields)
            kwargs["update_fields"] = update_fields
            if not update_fields:
                return

        if not self.slug:
            self.slug = generate_unique_slug(Post, self.title)

        if not self.published_at and self.is_visible:
            self.published_at = datetime.utcnow()

        if flush_cache:
            self.html_cache = None
            self.word_count = strip_tags(self.text).count(" ") if self.text else 0

        # Cache writes during page rendering must not recalculate reading time.
        if self._state.adding or (
            flush_cache and update_fields is None
        ) or (update_fields is not None and {"text", "is_raw_html"} & update_fields):
            self.reading_time = calculate_reading_time(self.text, self.is_raw_html)
            if update_fields is not None:
                update_fields.add("reading_time")

        self.updated_at = datetime.utcnow()
        return super().save(*args, **kwargs)

    def is_published(self):
        return self.is_visible and self.published_at < datetime.utcnow()

    def get_host(self):
        if self.lang == "ru":
            return "subpolare.com" if settings.SITE_REGION == "com" else "subpolare.ru"
        return next((domain for domain, lang in settings.DOMAIN_LANGUAGES.items() if lang == self.lang), None)

    @property
    def total_view_count(self):
        if self._state.adding:
            return self.view_count
        from mirrors.models import PostViewTotals
        counts = PostViewTotals.objects.filter(post_id=self.pk).values_list("ru_count", "com_count").first()
        return sum(counts) if counts else 0

    @property
    def local_view_count(self):
        if self._state.adding:
            return self.view_count
        from mirrors.models import LocalPostViews
        return LocalPostViews.objects.filter(post_id=self.pk).values_list("count", flat=True).first() or 0

    def get_absolute_url(self):
        if self.url:
            return self.url

        return reverse("show_post", kwargs={"post_type": self.type, "post_slug": self.slug})

    def get_full_language_name(self):
        return dict(settings.LANGUAGES).get(self.lang, self.lang)

    def main_image(self):
        if self.image and not self.image.endswith(".mp4"):
            return self.image
        elif self.og_image:
            return self.og_image
        return None
