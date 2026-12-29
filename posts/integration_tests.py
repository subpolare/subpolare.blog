"""Run explicitly with subpolare.integration_test_settings and disposable PostgreSQL."""
from datetime import timedelta
from unittest.mock import patch

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import Client, TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone

from posts.models import Post
from users.models import User


class PostPersistenceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_superuser(
            "Owner", "post-owner@example.test", "post-tests"
        )
        cls.post = Post.objects.create(
            slug="framework-upgrade",
            type="blog",
            title="Original title",
            text="Original text",
            lang="ru",
            created_at=timezone.now() - timedelta(days=1),
            published_at=timezone.now() - timedelta(days=1),
        )

    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)
        self.client.force_login(self.owner)
        self.edit_url = reverse(
            "edit_post", args=[self.post.type, self.post.slug]
        )
        self.assertEqual(self.client.get(self.edit_url).status_code, 200)
        self.csrf = self.client.cookies["csrftoken"].value

    def test_editor_saves_fields_and_renders_fresh_markdown(self):
        Post.objects.filter(pk=self.post.pk).update(html_cache="<p>Old cache</p>")
        response = self.client.post(self.edit_url, {
            "csrfmiddlewaretoken": self.csrf,
            "title": "Updated title",
            "subtitle": "Updated subtitle",
            "image": "https://example.test/cover.jpg",
            "text": "A **fresh** paragraph.",
        })
        self.assertEqual(response.status_code, 302)
        self.post.refresh_from_db()
        self.assertEqual(self.post.title, "Updated title")
        self.assertEqual(self.post.subtitle, "Updated subtitle")
        self.assertEqual(self.post.image, "https://example.test/cover.jpg")
        self.assertEqual(self.post.text, "A **fresh** paragraph.")
        self.assertIsNone(self.post.html_cache)
        self.assertEqual(response["Location"], self.post.get_absolute_url())
        self.assertContains(
            self.client.get(self.post.get_absolute_url()), "<strong>fresh</strong>"
        )

    def test_properties_do_not_rewrite_markdown_or_hidden_fields(self):
        posts = Post.objects.filter(pk=self.post.pk)
        posts.update(text="First\n\nSecond\n", html_cache="<p>Cached</p>", author="Автор",
                     og_title="Резерв", announce_text="Лид", is_visible_on_home_page=True)
        before = posts.values().get()
        data = {
            "csrfmiddlewaretoken": self.csrf, "title": self.post.title, "text": "First\r\n\r\nSecond\r\n",
            "type": "blog", "slug": self.post.slug, "author": "Автор", "is_visible": "on",
            "is_visible_on_home_page": "on", "social_title_color": "fog",
        }
        self.assertEqual(self.client.post(self.edit_url, data).status_code, 302)
        self.assertEqual(posts.values().get(), before)
        changes = {
            "social_title_color": "#aabbcc", "og_description": "Новая подпись",
            "is_visible_on_home_page": "", "announce_text": "Не трогать", "view_count": 77,
        }
        self.assertEqual(self.client.post(self.edit_url, {**data, **changes}).status_code, 302)
        saved = posts.values().get()
        self.assertEqual(saved, {
            **before, "social_title_color": "#AABBCC", "og_description": "Новая подпись",
            "is_visible_on_home_page": False, "updated_at": saved["updated_at"],
        })

    def test_changed_address_updates_redirect_and_unpublishing_stays_in_editor(self):
        data = {
            "csrfmiddlewaretoken": self.csrf, "title": self.post.title, "text": "Source",
            "type": "world", "slug": "quiet-place", "author": "Автор", "is_visible": "on",
            "is_visible_on_home_page": "on", "social_title_color": "moss",
        }
        response = self.client.post(self.edit_url, data)
        self.assertEqual(response["Location"], "/world/quiet-place/")
        self.post.refresh_from_db()
        self.assertEqual(self.post.author, "Автор")
        self.assertEqual(self.post.social_title_color, "moss")
        self.assertTrue(self.post.is_visible_on_home_page)
        url = response["Location"] + "edit/"
        response = self.client.post(url, {**data, "is_visible": ""})
        self.assertEqual(response["Location"], url)
        self.assertEqual(Client().get("/world/quiet-place/").status_code, 404)

    def test_invalid_properties_keep_original_route_and_database_row(self):
        Post.objects.create(type="blog", slug="taken", title="Second", lang="ru", created_at=timezone.now())
        data = {
            "csrfmiddlewaretoken": self.csrf, "title": "Changed", "text": "Changed",
            "type": "world", "slug": "new-path", "social_title_color": "fog",
        }
        posts = Post.objects.filter(pk=self.post.pk)
        before = posts.values().get()
        for invalid in ({"slug": "taken"}, {"slug": "a/b"}, {"type": "private"}, {"social_title_color": "#zzzzzz"}):
            with self.subTest(invalid=invalid):
                response = self.client.post(self.edit_url, {**data, **invalid})
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, self.edit_url + "preview/")
                self.assertContains(response, 'data-unsaved="1"')
                self.assertEqual(posts.values().get(), before)

    def test_live_gallery_preview_is_read_only_until_explicit_save(self):
        preview = reverse("preview_post", args=[self.post.type, self.post.slug])
        photos = [f"![Фото {i}](https://img.test/{i}.webp)" for i in range(5)]
        text = "{{{\n" + "\n".join(photos) + "\n}}}"
        posts = Post.objects.filter(pk=self.post.pk)
        posts.update(html_cache="<p>Old cache</p>")
        before = posts.values().get()
        data = {"text": text, "mode": "galleries"}
        self.assertEqual(self.client.post(preview, data).status_code, 403)
        response = self.client.post(preview, data, HTTP_X_CSRFTOKEN=self.csrf)
        self.assertEqual(response.status_code, 200)
        rows = response.json()["galleries"][0]["rows"]
        self.assertEqual([len(row["images"]) for row in rows], [3, 2])
        self.assertEqual(posts.values().get(), before)

        response = self.client.post(self.edit_url, {
            "csrfmiddlewaretoken": self.csrf, "title": self.post.title, "text": text,
        })
        self.assertEqual(response.status_code, 302)
        self.post.refresh_from_db()
        self.assertEqual(self.post.text, text)
        article = self.client.get(self.post.get_absolute_url())
        self.assertContains(article, 'class="block-media block-media__3"', count=1)
        self.assertContains(article, 'class="block-media block-media__2"', count=1)
        self.assertNotContains(article, "post-editor-gallery")

    def test_invalid_editor_submission_keeps_saved_post(self):
        response = self.client.post(self.edit_url, {
            "csrfmiddlewaretoken": self.csrf,
            "title": "Must not be saved",
            "text": "![Ошибка загрузки файла... 1]()",
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Дождитесь загрузки изображений")
        self.assertContains(response, 'data-unsaved="1"')
        self.post.refresh_from_db()
        self.assertEqual(self.post.title, "Original title")
        self.assertEqual(self.post.text, "Original text")

    def test_reading_time_is_saved_on_creation_and_editor_update(self):
        self.post.refresh_from_db()
        self.assertEqual(self.post.reading_time, 5)
        response = self.client.post(self.edit_url, {
            "csrfmiddlewaretoken": self.csrf,
            "title": "Long article",
            "text": "я" * (23 * 1500),
        })
        self.assertEqual(response.status_code, 302)
        self.post.refresh_from_db()
        self.assertEqual(self.post.reading_time, 25)
        with patch("posts.models.calculate_reading_time", side_effect=AssertionError):
            for _ in range(2):
                self.assertContains(
                    self.client.get(self.post.get_absolute_url()), "~25 минут чтения"
                )
        self.post.refresh_from_db()
        self.assertEqual(self.post.reading_time, 25)
        self.assertEqual(self.post.local_view_count, 2)
        self.assertEqual(self.post.view_count, 0)  # Legacy value is not replicated analytics.

    def test_partial_content_updates_persist_reading_time(self):
        self.post.text = "я" * (17 * 1500)
        self.post.save(update_fields=["text"])
        self.post.refresh_from_db()
        self.assertEqual(self.post.reading_time, 15)

        self.post.text = "[я](https://example.test/" + "x" * 10500 + ")"
        self.post.save(update_fields=["text"])
        self.post.refresh_from_db()
        self.assertEqual(self.post.reading_time, 5)
        self.post.is_raw_html = True
        self.post.save(update_fields=["is_raw_html"])
        self.post.refresh_from_db()
        self.assertEqual(self.post.reading_time, 10)

    def test_long_article_gets_reading_time_on_creation(self):
        post = Post.objects.create(
            slug="long-article", type="blog", text="я" * (17 * 1500),
            created_at=timezone.now(), published_at=timezone.now(),
        )
        post.refresh_from_db()
        self.assertEqual(post.reading_time, 15)



class SocialPreviewAdminTests(TestCase):
    def setUp(self):
        owner = User.objects.create_superuser("Editor", "editor@example.test", None)
        self.client.force_login(owner)
        self.post = Post.objects.create(
            slug="coffee", type="blog", author="Влад", title="Кофе", lang="ru",
            created_at=timezone.now(), text="Первая строка\nВторая строка\n",
        )
        Post.objects.filter(pk=self.post.pk).update(html_cache="<p>Кэш</p>", reading_time=15)
        self.url = reverse("admin:posts_post_change", args=[self.post.pk])
        self.preview = reverse("admin:posts_post_social_preview")

    def submit(self, choice, custom=""):
        self.post.refresh_from_db()
        post = self.post
        data = {
            "slug": post.slug, "type": post.type, "author": post.author, "title": post.title,
            "text": post.text.replace("\n", "\r\n"), "html_cache": post.html_cache, "lang": "ru",
            "word_count": post.word_count, "is_visible": "on", "social_title_color": choice,
            "social_title_color_hex": custom,
        }
        for field in ("created_at", "published_at", "updated_at"):
            data[field + "_0"] = getattr(post, field).strftime("%Y-%m-%d")
            data[field + "_1"] = getattr(post, field).strftime("%H:%M:%S")
        return self.client.post(self.url, data)

    def test_palette_and_custom_color_save_only_one_field(self):
        before = Post.objects.values().get(pk=self.post.pk)
        self.assertContains(self.client.get(self.url), 'value="moss" checked')
        for choice, code, stored in (("tide", "", "tide"), ("custom", "#abc123", "#ABC123"), ("fog", "", "fog")):
            self.assertEqual(self.submit(choice, code).status_code, 302)
            self.assertEqual(Post.objects.values().get(pk=self.post.pk), {**before, "social_title_color": stored})
            self.assertContains(self.client.get(self.url), f'value="{choice}" checked')

    def test_bad_color_and_unknown_palette_do_not_save(self):
        for name, code in (("custom", "red"), ("custom", "#12XX56"), ("custom", ""), ("linen", "")):
            self.assertEqual(self.submit(name, code).status_code, 200)
            self.post.refresh_from_db()
            self.assertIsNone(self.post.social_title_color)

    def test_preview_requires_permission_and_does_not_save_edits(self):
        data = {"post_id": self.post.pk, "title": "Unsaved"}
        self.assertEqual(self.client.get(self.preview).status_code, 405)
        response = self.client.post(self.preview, data)
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response.headers["Cache-Control"])
        self.assertTrue(response.json()["mask"].startswith("data:image/png;base64,"))
        self.post.refresh_from_db()
        self.assertEqual(self.post.title, "Кофе")
        self.client.logout()
        self.assertEqual(self.client.post(self.preview, data).status_code, 302)
        self.client.force_login(User.objects.create_user("Staff", "staff@example.test", is_staff=True))
        self.assertEqual(self.client.post(self.preview, data).status_code, 403)


class ReadingTimeMigrationTests(TransactionTestCase):
    def test_backfills_existing_posts_without_changing_metadata(self):
        previous = [("posts", "0004_alter_post_slug_alter_post_unique_together")]
        current = [("posts", "0005_post_reading_time")]
        executor = MigrationExecutor(connection)
        executor.migrate(previous)
        try:
            OldPost = executor.loader.project_state(previous).apps.get_model("posts", "Post")
            timestamp = timezone.now() - timedelta(days=30)
            cases = [
                ("markdown", "я" * (11 * 1500), False, 10),
                ("html", "<p>" + "я" * (23 * 1500) + "</p>", True, 25),
                ("empty", None, False, 5),
            ]
            for slug, text, is_raw_html, _ in cases:
                OldPost.objects.create(
                    slug=slug, type="blog", text=text, is_raw_html=is_raw_html,
                    created_at=timestamp, published_at=timestamp, updated_at=timestamp,
                    view_count=42, comment_count=3, html_cache="Old cached HTML",
                )
            executor = MigrationExecutor(connection)
            executor.migrate(current)
            for slug, _, _, expected in cases:
                with self.subTest(slug=slug):
                    post = executor.loader.project_state(current).apps.get_model("posts", "Post").objects.get(slug=slug)
                    self.assertEqual(post.reading_time, expected)
                    self.assertEqual(post.created_at, timestamp)
                    self.assertEqual(post.published_at, timestamp)
                    self.assertEqual(post.updated_at, timestamp)
                    self.assertEqual(post.view_count, 42)
                    self.assertEqual(post.comment_count, 3)
                    self.assertEqual(post.html_cache, "Old cached HTML")
        finally:
            executor = MigrationExecutor(connection)
            executor.migrate(executor.loader.graph.leaf_nodes())
