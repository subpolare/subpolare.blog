import json
from datetime import datetime
from unittest.mock import Mock, PropertyMock, patch

import requests
from bs4 import BeautifulSoup
from django.contrib.auth.models import AnonymousUser
from django.contrib.staticfiles import finders
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.paginator import Paginator
from django.db.models import Model
from django.http import Http404, JsonResponse
from django.middleware.csrf import CsrfViewMiddleware, get_token
from django.template import Context
from django.template.loader import render_to_string
from django.test import RequestFactory, SimpleTestCase, override_settings
from django.urls import resolve, reverse

from common.markdown.markdown import markdown_snippet, markdown_text
from posts.editor import MAX_IMAGE_SIZE, preview_post, upload_post_image
from posts.forms import PostEditForm
from posts.models import Post
from posts.templatetags.posts import show_post as render_post
from posts.views import edit_post, show_post
from rss.feeds import FullFeed
from subpolare.posts import POST_TYPES, PostTypeConfig
from users.models import User


class HeaderAdminLinkTests(SimpleTestCase):
    def render_header(self, user):
        request = RequestFactory().get("/")
        request.user = user
        return render_to_string("common/header.html", request=request)

    def test_superuser_gets_full_page_link_to_admin_posts(self):
        html = self.render_header(User(is_superuser=True, is_staff=True))
        self.assertIn(
            f'href="{reverse("admin:posts_post_changelist")}" '
            'class="button button-inverted header-menu-item" hx-boost="false"',
            html,
        )
        self.assertIn("🔏", html)

    def test_admin_link_is_hidden_from_visitors_members_and_staff(self):
        for user in (AnonymousUser(), User(), User(is_staff=True)):
            with self.subTest(user=type(user).__name__, is_staff=user.is_staff):
                html = self.render_header(user)
                self.assertNotIn(reverse("admin:posts_post_changelist"), html)
                self.assertNotIn("🔏", html)


class ViewCountVisibilityTests(SimpleTestCase):
    templates = (
        "posts/cards/aspect.html",
        "posts/cards/horizontal.html",
        "posts/cards/vertical.html",
        "posts/full/headlines/headline-cover.html",
    )

    def setUp(self):
        self.post = Post(
            type="blog", slug="view-count", title="Title", data={},
            image="https://example.test/cover.jpg", view_count=427,
            reading_time=15, published_at=datetime(2026, 9, 21),
        )

    def render_template(self, template, user):
        request = RequestFactory().get("/")
        request.user = user
        return render_to_string(template, {"post": self.post}, request=request)

    def test_superuser_sees_counts_on_all_cards_and_both_cover_layouts(self):
        for template in self.templates:
            with self.subTest(template=template):
                html = self.render_template(template, User(is_superuser=True, is_staff=True))
                soup = BeautifulSoup(html, "html.parser")
                counters = soup.select(".fa-eye")
                self.assertEqual(len(counters), 2 if "headline-cover" in template else 1)
                for counter in counters:
                    self.assertIn("427", counter.parent.get_text())

    def test_all_templates_use_ru_total_instead_of_local_or_legacy_count(self):
        with patch.object(Post, "total_view_count", new_callable=PropertyMock, return_value=731):
            for template in self.templates:
                with self.subTest(template=template):
                    html = self.render_template(template, User(is_superuser=True, is_staff=True))
                    for counter in BeautifulSoup(html, "html.parser").select(".fa-eye"):
                        self.assertIn("731", counter.parent.get_text())
                        self.assertNotIn("427", counter.parent.get_text())

    def test_counts_are_absent_from_html_for_visitors_members_and_staff(self):
        for user in (AnonymousUser(), User(), User(is_staff=True)):
            for template in self.templates:
                with self.subTest(template=template, user=type(user).__name__, is_staff=user.is_staff):
                    html = self.render_template(template, user)
                    self.assertNotIn("fa-eye", html)
                    self.assertNotIn("card-views", html)
                    self.assertNotIn("427", html)
                    if "headline-cover" in template:
                        self.assertIn("~15 минут чтения", html)
                        self.assertIn("21 сентября 2026", html)

    def test_counts_are_hidden_when_request_is_missing(self):
        for template in self.templates:
            with self.subTest(template=template):
                html = render_to_string(template, {"post": self.post})
                self.assertNotIn("fa-eye", html)
                self.assertNotIn("427", html)


class SocialMetadataTests(SimpleTestCase):
    def request(self, path, host="testserver"):
        request = RequestFactory().get(path, secure=True, HTTP_HOST=host)
        request.user = AnonymousUser()
        return request

    def assert_single_document(self, html):
        self.assertEqual(html.lower().count("<!doctype html>"), 1)
        soup = BeautifulSoup(html, "lxml")
        for tag in ("html", "head", "body", "title"):
            self.assertEqual(len(soup.find_all(tag)), 1, tag)
        self.assertIs(soup.title.parent, soup.head)
        for tag in soup.find_all("meta"):
            self.assertIs(tag.parent, soup.head)
        return soup

    def test_post_metadata_is_unique_and_uses_saved_fields(self):
        for post_type, config in POST_TYPES.items():
            with self.subTest(post_type=post_type):
                post = Post(
                    type=post_type, slug="teriberka", title="Териберка",
                    subtitle='Морошка, "ромашки" & крабы.',
                    og_title='Териберка: "Морошка" & море',
                    og_description='Полевой дневник: "пять дней" & ягоды',
                    og_image="https://media.example.test/cover.jpg",
                    html_cache="<p>Article</p>", data={},
                    published_at=datetime(2026, 9, 21),
                )
                path = post.get_absolute_url()
                html = render_to_string(config.show_template, {
                    "post": post, "translations": [], "related": [],
                }, request=self.request(path))
                soup = self.assert_single_document(html)
                from posts.social_images import social_image_url
                image_url = social_image_url(self.request(path), post)
                expected = {
                    "og:type": "article", "og:title": 'Териберка. Морошка, "ромашки" & крабы',
                    "og:site_name": "subpolare",
                    "og:description": post.og_description, "og:image": image_url,
                    "og:url": f"https://testserver{path}",
                    "twitter:card": "summary_large_image", "twitter:title": 'Териберка. Морошка, "ромашки" & крабы',
                    "twitter:description": post.og_description, "twitter:image": image_url,
                    "twitter:image:src": image_url,
                }
                for name, value in expected.items():
                    attribute = "property" if name.startswith("og:") else "name"
                    tags = soup.find_all("meta", attrs={attribute: name})
                    self.assertEqual(len(tags), 1, name)
                    self.assertEqual(tags[0]["content"], value, name)

    def test_default_layout_keeps_site_metadata_and_shared_assets_once(self):
        html = render_to_string("layout.html", request=self.request("/"))
        soup = self.assert_single_document(html)
        for name in ("og:title", "og:site_name", "og:description", "og:image", "og:url", "og:type"):
            self.assertEqual(len(soup.find_all("meta", property=name)), 1, name)
        self.assertEqual(soup.find("meta", property="og:type")["content"], "website")
        for name in ("theme-switcher.js", "vendor/htmx.min.js", "main.js"):
            scripts = [tag for tag in soup.find_all("script", src=True) if name in tag["src"]]
            self.assertEqual(len(scripts), 1, name)
        self.assertEqual(len(soup.select(".header.h-card")), 1)

    @override_settings(ALLOWED_HOSTS=["subpolare.ru", "subpolare.com"])
    def test_homepage_identifies_same_site_on_both_mirrors(self):
        for host in ("subpolare.ru", "subpolare.com"):
            with self.subTest(host=host):
                request = self.request("/", host=host)
                html = render_to_string("index.html", {"blocks": []}, request=request)
                soup = self.assert_single_document(html)
                scripts = soup.find_all("script", type="application/ld+json")
                self.assertEqual(len(scripts), 1)
                self.assertEqual(json.loads(scripts[0].string), {
                    "@context": "https://schema.org",
                    "@type": "WebSite",
                    "name": "subpolare",
                    "url": soup.find("link", rel="canonical")["href"],
                })
                site_names = soup.find_all("meta", property="og:site_name")
                self.assertEqual(len(site_names), 1)
                self.assertEqual(site_names[0]["content"], "subpolare")

    @override_settings(ALLOWED_HOSTS=["subpolare.ru", "subpolare.com"])
    def test_post_list_metadata_identifies_page_and_excludes_footer_from_snippets(self):
        for host in ("subpolare.ru", "subpolare.com"):
            with self.subTest(host=host):
                html = render_to_string("posts/lists/all.html", {
                    "post_type_config": PostTypeConfig(),
                    "post_blocks": [],
                    "posts": Paginator([], 30).page(1),
                }, request=self.request("/all/", host=host))
                soup = self.assert_single_document(html)
                self.assertEqual(soup.title.get_text().strip(), "Посты — subpolare")
                for name, value in {
                    "og:title": "Посты — subpolare",
                    "og:site_name": "subpolare",
                    "og:url": f"https://{host}/all/",
                }.items():
                    tags = soup.find_all("meta", property=name)
                    self.assertEqual(len(tags), 1, name)
                    self.assertEqual(tags[0]["content"], value, name)
                self.assertIsNone(soup.find("script", type="application/ld+json"))
                for selector in (".contacts", ".footer-warning"):
                    self.assertTrue(soup.select_one(selector).has_attr("data-nosnippet"))
                self.assertIsNotNone(soup.select_one('.footer-warning a[href="https://vas3k.blog"]'))


class EditorTests(SimpleTestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.admin = User(is_superuser=True, is_staff=True)
        self.reader = User(is_superuser=False, is_staff=True)
        self.post = Post(
            type="blog", slug="editor-test", title="Title", text="Original",
            html_cache="Cached", lang="ru", data={}, is_visible=False,
            created_at=datetime(2020, 1, 1), updated_at=datetime(2020, 1, 1),
            published_at=datetime(2020, 1, 1), view_count=7,
        )
        self.post._state.adding = False
        self.edit_url = reverse("edit_post", args=[self.post.type, self.post.slug])
        self.preview_url = reverse("preview_post", args=[self.post.type, self.post.slug])
        self.upload_url = reverse("upload_post_image")

    def request(self, method, url, data=None, user=None):
        request = getattr(self.factory, method)(url, data or {})
        request.user = self.admin if user is None else user
        return request

    def dispatch(self, request):
        match = resolve(request.path)
        return match.func(request, **match.kwargs)

    def image(self, content=b"fake-image", content_type="image/png"):
        return SimpleUploadedFile("example.png", content, content_type=content_type)

    def test_non_admin_cannot_read_or_write_editor_endpoints(self):
        with patch("posts.editor.get_object_or_404") as lookup, patch("posts.editor.requests.post") as upload:
            for user in (AnonymousUser(), self.reader):
                for url in (self.edit_url, self.preview_url, self.upload_url):
                    for method in ("get", "post"):
                        with self.subTest(url=url, method=method, user=type(user).__name__):
                            response = self.dispatch(self.request(method, url, user=user))
                            self.assertEqual(response.status_code, 403)
                            self.assertNotIn(b"Original", response.content)
            lookup.assert_not_called()
            upload.assert_not_called()

    def test_preview_and_upload_require_post(self):
        for url in (self.preview_url, self.upload_url):
            self.assertEqual(self.dispatch(self.request("get", url)).status_code, 405)

    def test_all_editor_posts_require_csrf(self):
        middleware = CsrfViewMiddleware(lambda request: None)
        for url in (self.edit_url, self.preview_url, self.upload_url):
            request = self.request("post", url)
            match = resolve(url)
            self.assertEqual(middleware.process_view(request, match.func, (), match.kwargs).status_code, 403)
            request = self.request("post", url)
            request.META["HTTP_X_CSRFTOKEN"] = get_token(request)
            request.COOKIES["csrftoken"] = request.META["CSRF_COOKIE"]
            self.assertIsNone(middleware.process_view(request, match.func, (), match.kwargs))

    @override_settings(PEPIC_UPLOAD_CODE="test-credential-never-render")
    def test_form_assets_and_no_credential_in_html(self):
        with patch("posts.views.get_object_or_404", return_value=self.post):
            response = self.dispatch(self.request("get", self.edit_url))
        self.assertContains(response, "post-editor.js")
        self.assertContains(response, "post-editor.css")
        self.assertContains(response, "easymde.min.js")
        self.assertContains(response, self.preview_url)
        self.assertNotContains(response, "test-credential-never-render")
        self.assertNotContains(response, "simplemde.min.js")
        self.assertIn("no-store", response["Cache-Control"])
        for path in ("js/post-editor.js", "css/post-editor.css", "js/vendor/easymde/easymde.min.js",
                     "js/vendor/easymde/easymde.min.css", "js/vendor/inline-attachment/core.js",
                     "js/vendor/inline-attachment/codemirror4.js"):
            self.assertIsNotNone(finders.find(path), path)

    def preview(self, text, **options):
        with patch("posts.editor.get_object_or_404", return_value=self.post) as lookup:
            response = self.dispatch(self.request("post", self.preview_url, {"text": text, **options}))
        lookup.assert_called_once_with(Post, type="blog", slug="editor-test", lang="ru")
        return response

    def test_gallery_preview_tracks_lines_and_captions_without_saving(self):
        photos = [f"![Фото **{i}**](https://img.test/{i}.webp)" for i in range(5)]
        block = "{{{\n" + "\n".join(photos) + "\n}}}"
        source = "[[[.note\nДо\n" + block + "\n]]]\n\n{{{.width-75.#photo\n" + photos[0] + "\n}}}"
        before = self.post.__dict__.copy()
        with patch.object(Post, "save") as save:
            response = self.preview(source.replace("\n", "\r\n"), mode="galleries")
        save.assert_not_called()
        self.assertEqual(self.post.__dict__, before)
        self.assertIn("no-store", response["Cache-Control"])
        first, second = json.loads(response.content)["galleries"]
        self.assertEqual((first["start"], first["end"], second["start"], second["end"]), (2, 8, 11, 13))
        rows = first["rows"]
        self.assertEqual([row["classes"] for row in rows], [["block-media__3"], ["block-media__2"]])
        self.assertEqual([len(row["images"]) for row in rows], [3, 2])
        self.assertEqual([img for row in rows for img in row["images"]], [
            {"src": f"https://img.test/{i}.webp", "caption": f"Фото {i}"} for i in range(5)
        ])
        self.assertEqual(second["rows"][0]["classes"], ["width-75"])
        with patch("posts.editor.image_dimensions", return_value=(600, 900)):
            data = json.loads(self.preview(block, mode="galleries").content)
            image = data["galleries"][0]["rows"][0]["images"][0]
            self.assertEqual((image["width"], image["height"]), (600, 900))

    def test_gallery_preview_handles_text_blocks_and_skips_non_galleries(self):
        photo = '![Подпись](https://img.test/1.jpg "Свой заголовок")'
        block = "{{{\n" + photo + "\n}}}"
        text = f"[[[\n{block}\n]]]\n\n{block}"
        inside, outside = json.loads(self.preview(text, mode="galleries").content)["galleries"]
        self.assertEqual(inside["rows"][0]["classes"], [])
        self.assertEqual(outside["rows"][0]["classes"], ["block-media__full"])
        self.assertEqual(outside["rows"][0]["images"][0]["caption"], "Свой заголовок")
        for source in (photo, "{{{\n" + photo, "{{{\n" + photo + "\nТекст\n}}}", "~~~\n" + block + "\n~~~",
                       "{{{\n![](https://img.test/video.mp4)\n}}}"):
            with self.subTest(source=source):
                self.assertEqual(json.loads(self.preview(source, mode="galleries").content), {"galleries": []})
        self.assertEqual(self.preview("x" * 100001, mode="galleries").status_code, 400)
        self.post.is_raw_html = True
        self.assertEqual(json.loads(self.preview(text, mode="galleries").content), {"galleries": []})

    def test_properties_are_private_and_use_the_working_address(self):
        with patch("posts.views.get_object_or_404", return_value=self.post):
            response = self.dispatch(self.request("get", self.edit_url))
        doc = BeautifulSoup(response.content, "html.parser")
        self.assertIsNotNone(doc.select_one("form.post-editor-page #post-editor"))
        for name in ("slug", "type", "author", "og_description", "is_visible", "is_visible_on_home_page"):
            self.assertIsNotNone(doc.select_one(f'#properties [name="{name}"]'))
        for name in ("announce_text", "og_title", "og_image", "view_count", "published_at", "updated_at", "html_cache"):
            self.assertIsNone(doc.select_one(f'[name="{name}"]'))
        self.assertEqual(len(doc.select("#properties [data-tone]")), 5)
        self.assertNotContains(response, "Если нет заголовка или обложки")
        self.assertContains(response, "post-properties.js")
        self.assertIsNotNone(finders.find("js/post-properties.js"))

    def test_preview_renders_reader_headline_and_both_quotes_from_unsaved_values(self):
        before = self.post.__dict__.copy()
        source = "[[[\n> **А чем я хуже?**\n\n% Текст\n%\n% Под чертой\n]]]"
        html = json.loads(self.preview(
            source, title="Кофе", subtitle="Обжарка", image="https://example.test/coffee.jpg"
        ).content)["html"]
        doc = BeautifulSoup(html, "html.parser")
        self.assertEqual(doc.select_one(".headline .the-title").get_text(strip=True), "Кофе")
        self.assertEqual(doc.select_one(".the-subtitle").get_text(strip=True), "Обжарка")
        self.assertEqual(doc.select_one(".the-cover")["src"], "https://example.test/coffee.jpg")
        self.assertIsNone(doc.select_one(".headline a[href$='/edit/']"))
        self.assertIsNone(doc.select_one("script"))
        body = doc.select_one(".post-container > .post.e-content")
        self.assertEqual(body.select_one("blockquote strong").text, "А чем я хуже?")
        self.assertEqual([p.text for p in body.select(".block-cite p")], ["Текст", "Под чертой"])
        self.assertEqual(self.post.__dict__, before)

    def test_cover_candidates_are_from_draft_and_social_preview_is_read_only(self):
        source = "![раз](https://img.test/1.jpg)\n\n![два](https://img.test/1.jpg)"
        before = self.post.__dict__.copy()
        with patch.object(Post, "save") as save, patch("posts.editor.requests.get") as fetch:
            covers = self.preview(source, mode="covers")
            self.assertEqual(json.loads(covers.content)["photos"], ["https://img.test/1.jpg"])
            with patch("posts.editor.social_preview_response", return_value=JsonResponse({})) as render:
                self.preview("Черновик", mode="social", title="Заголовок", author="Автор")
            draft = render.call_args.args[1]
            self.assertEqual((draft.title, draft.author), ("Заголовок", "Автор"))
            self.assertEqual(self.post.__dict__, before)
            save.assert_not_called()
            fetch.assert_not_called()

    def test_preview_uses_blog_plugins_without_mutating_post(self):
        text = "# Heading\n\n[[[.wide\n**Bold**\n]]]\n\n{{{\n![](https://example.test/a.png)\n}}}\n\n[? secret ?]\n\n% citation\n\n<div>raw html</div>"
        before = self.post.__dict__.copy()
        with patch.object(Post, "save") as save:
            response = self.preview(text)
        self.assertEqual(response.status_code, 200)
        self.assertIn(markdown_text(text), json.loads(response.content)["html"])
        self.assertEqual(before, self.post.__dict__)
        save.assert_not_called()
        self.assertIn("no-store", response["Cache-Control"])

    def test_preview_uses_article_photo_layout_without_saving(self):
        photo = "![Photo](https://example.test/image.jpg)"
        source = "[[[\n{{{\n" + "\n".join([photo] * 5) + "\n}}}\n]]]\n" + photo
        with patch.object(Post, "save") as save:
            html = json.loads(self.preview(source).content)["html"]
        self.assertIn(markdown_text(source), html)
        soup = BeautifulSoup(html, "html.parser")
        rows = soup.select(".block-text > .block-media")
        self.assertEqual([len(row.select("figure")) for row in rows], [3, 2])
        self.assertIn("block-media__3", rows[0]["class"])
        self.assertIn("block-media__2", rows[1]["class"])
        self.assertEqual(len(soup.select(".post > .block-media__full img")), 1)
        save.assert_not_called()

    def test_spotify_preview_uses_the_same_text_block_without_saving(self):
        url = "https://open.spotify.com/playlist/0123456789ABCDEFGHIJKL"
        source = f"[[[\nДо\n{url}\n\n{url}\n\n[Spotify]({url})\n]]]\n\n{url}"
        with patch.object(Post, "save") as save:
            html = json.loads(self.preview(source).content)["html"]
        self.assertIn(markdown_text(source), html)
        self.assertEqual(html.count("https://open.spotify.com/embed/playlist/"), 1)
        save.assert_not_called()

    def test_preview_preserves_percent_citations_and_centered_quotes(self):
        source = "[[[\n% Один\n%\n% Два\n\n> Три\n>\n> Четыре\n]]]"
        html = json.loads(self.preview(source).content)["html"]
        self.assertIn(markdown_text(source), html)
        self.assertIn('<div class="block-cite block-cite-multi"><p>Один</p>\n<p>Два</p>', html)
        self.assertIn('<blockquote>\n<p>Три</p>\n<p>Четыре</p>\n</blockquote>', html)

    def test_saving_after_enter_does_not_leave_empty_citation_markers(self):
        for source in ("% Один", "% Один\n%\n% Два"):
            pending = source + "\n%\n% "
            form = PostEditForm({"title": "Title", "text": pending}, instance=self.post)
            self.assertTrue(form.is_valid(), form.errors)
            self.assertEqual(markdown_text(form.cleaned_data["text"]), markdown_text(source))
            self.assertEqual(markdown_text(pending), markdown_text(source))

    def test_preview_supports_both_spoiler_syntaxes_and_button_links(self):
        source = "[[[\n[? old ?] >!short!<\n\n>! # Answer\n>! [.button Next](/next/)\n]]]"
        html = json.loads(self.preview(source).content)["html"]
        self.assertIn(markdown_text(source), html)
        self.assertIn('class="block-spoiler"', html)
        self.assertIn('<span class="spoiler" tabindex="0">short</span>', html)
        self.assertIn('<details class="spoiler"><summary>Answer</summary>', html)
        self.assertIn('data-markdown-button href="/next/">Next</a>', html)

    def test_preview_preserves_raw_html_and_post_styles(self):
        self.post.is_raw_html = True
        self.post.css = ".post { color: red; }"
        self.post.data = {"body_class": "custom-post", "background_color": "pink"}
        html = json.loads(self.preview("<div>**literal**</div>").content)["html"]
        self.assertIn("<div>**literal**</div>", html)
        self.assertIn(self.post.css, html)
        self.assertIn('class="custom-post"', html)
        self.assertIn("css/posts.css", html)
        self.assertIn("connect-src 'none'", html)
        self.assertIn("form-action 'none'", html)

    def test_preview_preserves_clickers_and_removes_comment_markers(self):
        html = json.loads(self.preview("[clicker 10]\n\n[commentable 20]").content)["html"]
        self.assertIn('class="clicker ', html)
        self.assertNotIn('id="block-20"', html)
        self.assertNotIn("[commentable", html)
        self.assertNotIn("[clicker", html)
        self.assertNotIn("<form", html)

    def test_preview_rejects_oversized_text_and_missing_post(self):
        self.assertEqual(self.preview("x" * 100001).status_code, 400)
        self.assertEqual(self.preview("").status_code, 200)
        with patch("posts.editor.get_object_or_404", side_effect=Http404):
            with self.assertRaises(Http404):
                self.dispatch(self.request("post", self.preview_url, {"text": "text"}))

    def test_save_keeps_markdown_and_invalidates_only_existing_cache_pipeline(self):
        text = "[[[\n**new text**\n]]]\n\n<div>raw HTML</div>"
        with patch("posts.views.get_object_or_404", return_value=self.post), patch.object(Model, "save") as save:
            response = self.dispatch(self.request("post", self.edit_url, {"title": "New", "text": text}))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.post.text, text)
        self.assertIsNone(self.post.html_cache)
        self.assertFalse(self.post.is_visible)
        save.assert_called_once()

    def test_incomplete_and_failed_uploads_cannot_be_saved(self):
        for marker in ("![Загружаю файл... 1]()", "![Ошибка загрузки файла... 2]()"):
            form = PostEditForm({"title": "Title", "text": "Keep this\n" + marker}, instance=self.post)
            self.assertFalse(form.is_valid())
            self.assertIn("text", form.errors)

    def test_draft_preview_flag_is_not_public(self):
        with patch("posts.views.get_object_or_404", return_value=self.post), patch.object(Post.objects, "filter") as query:
            for user in (AnonymousUser(), self.reader):
                with self.assertRaises(Http404):
                    show_post(self.request("get", "/blog/editor-test/?preview=1", user=user), "blog", "editor-test")
            query.assert_not_called()

    @override_settings(DEBUG=False)
    def test_existing_post_cache_rss_and_comment_rendering_are_unchanged(self):
        context = Context({"post": self.post, "clickers": {}, "user_votes": set()})
        with patch.object(Post, "save") as save:
            self.assertEqual(render_post(context, self.post), "Cached")
            save.assert_not_called()
        self.assertEqual(FullFeed().item_description(self.post), "Cached")
        self.assertNotIn("<script>", markdown_snippet("<script>alert(1)</script>"))

    def test_upload_validates_before_calling_pepic(self):
        with patch("posts.editor.requests.post") as upload:
            cases = ({}, {"media": self.image(content_type="text/html")}, {"media": self.image(b"")})
            for data in cases:
                self.assertIn(self.dispatch(self.request("post", self.upload_url, data)).status_code, (400, 413))
            with patch("posts.editor.MAX_IMAGE_SIZE", 2):
                self.assertEqual(self.dispatch(self.request("post", self.upload_url, {"media": self.image()})).status_code, 413)
            self.assertEqual(self.dispatch(self.request("post", self.upload_url, {"media": self.image()})).status_code, 503)
            upload.assert_not_called()
        self.assertLess(MAX_IMAGE_SIZE, 15 * 1024 * 1024)

    @override_settings(PEPIC_UPLOAD_URL="https://media.example.test/upload/multipart/", PEPIC_UPLOAD_CODE="fake-test-code")
    def test_upload_contract_and_secret_stays_server_side(self):
        upstream = Mock(status_code=200)
        upstream.json.return_value = {"uploaded": "https://media.example.test/image.png", "ignored": "private"}
        with patch("posts.editor.requests.post") as upload:
            upload.return_value.__enter__.return_value = upstream
            response = self.dispatch(self.request("post", self.upload_url, {"media": self.image(), "code": "browser-value-ignored"}))
        self.assertEqual(json.loads(response.content), {"uploaded": "https://media.example.test/image.png"})
        args, kwargs = upload.call_args
        self.assertEqual(args, ("https://media.example.test/upload/multipart/",))
        self.assertEqual(kwargs["data"], {"code": "fake-test-code"})
        self.assertEqual(kwargs["headers"], {"Accept": "application/json"})
        self.assertEqual(kwargs["files"]["media"][0], "example.png")
        self.assertEqual(kwargs["files"]["media"][2], "image/png")
        self.assertFalse(kwargs["allow_redirects"])
        self.assertEqual(kwargs["timeout"], (5, 45))
        self.assertIn("no-store", response["Cache-Control"])

    @override_settings(PEPIC_MEDIA_ORIGIN="https://media.example.test", PEPIC_UPLOAD_CODE="fake-test-code")
    def test_upload_accepts_pepic_single_file_response(self):
        endpoint = "https://media.example.test/upload/multipart/"
        image = "https://media.example.test/image.png"
        for url in ("media.example.test", endpoint):
            with self.subTest(url=url), self.settings(PEPIC_UPLOAD_URL=url), patch("posts.editor.requests.post") as upload:
                upstream = upload.return_value.__enter__.return_value
                upstream.status_code = 201
                upstream.json.return_value = {"uploaded": [image]}
                response = self.dispatch(self.request("post", self.upload_url, {"media": self.image()}))
                self.assertEqual(response.status_code, 200)
                self.assertEqual(upload.call_args.args, (endpoint,))
                self.assertEqual(json.loads(response.content), {"uploaded": image})

    @override_settings(PEPIC_UPLOAD_URL="https://media.example.test/upload/multipart/", PEPIC_UPLOAD_CODE="fake-test-code")
    def test_upload_errors_are_safe_and_do_not_forward_upstream_body(self):
        responses = [None, [], {}, {"uploaded": 1}, {"uploaded": "javascript:alert(1)"},
                     {"uploaded": []}, {"uploaded": [None]}, {"uploaded": ["javascript:alert(1)"]},
                     {"uploaded": ["https://example.test/a.png", "https://example.test/b.png"]},
                     {"uploaded": "https://example.test/a\n.png"}, {"uploaded": "https://example.test/a)bad.png"}]
        for body in responses:
            with self.subTest(body=body), patch("posts.editor.requests.post") as upload:
                upstream = upload.return_value.__enter__.return_value
                upstream.status_code = 200
                upstream.json.return_value = body
                self.assertEqual(self.dispatch(self.request("post", self.upload_url, {"media": self.image()})).status_code, 502)
        for status in (301, 403, 413, 500):
            with patch("posts.editor.requests.post") as upload:
                upstream = upload.return_value.__enter__.return_value
                upstream.status_code = status
                upstream.text = "fake-test-code"
                response = self.dispatch(self.request("post", self.upload_url, {"media": self.image()}))
                self.assertEqual(response.status_code, 502)
                self.assertNotIn(b"fake-test-code", response.content)
        for error in (requests.Timeout("private upstream body"), ValueError("invalid JSON")):
            with patch("posts.editor.requests.post", side_effect=error):
                response = self.dispatch(self.request("post", self.upload_url, {"media": self.image()}))
                self.assertEqual(response.status_code, 502)
                self.assertNotIn(b"private upstream body", response.content)

    @override_settings(PEPIC_MEDIA_ORIGIN="https://media.example.test", PEPIC_UPLOAD_CODE="fake-test-code")
    def test_upload_rejects_plain_http_and_unrelated_bare_hosts(self):
        for url in ("http://media.example.test/upload/multipart/", "other.example.test"):
            with self.subTest(url=url), self.settings(PEPIC_UPLOAD_URL=url), patch("posts.editor.requests.post") as upload:
                response = self.dispatch(self.request("post", self.upload_url, {"media": self.image()}))
                self.assertEqual(response.status_code, 503)
                upload.assert_not_called()
