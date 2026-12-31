"""Admin-only Markdown preview and the Club's Pepic upload contract."""
from copy import copy
from functools import wraps
from urllib.parse import urlsplit

import requests
from bs4 import BeautifulSoup
from django.conf import settings
from django.http import HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404
from django.template.loader import render_to_string
from django.template import Context
from django.utils.translation import get_language
from django.views.decorators.debug import sensitive_variables
from django.views.decorators.http import require_POST
from django.views.decorators.cache import never_cache

from common.images import image_dimensions, prepare_article_images
from common.markdown.headings import semantic_headings
from common.markdown.markdown import article_markdown, markdown_text
from common.markdown.plugins.media_block import layout_article_media, parse_media_block, photos_only
from common.markdown.plugins.utils import parse_classes
from posts.models import Post
from posts.reading_time import calculate_reading_time
from posts.social_preview import social_preview_response
from subpolare.posts import POST_TYPES
from posts.templatetags.posts import render_post_blocks

IMAGE_TYPES = {"image/jpeg", "image/jpg", "image/png", "image/webp", "image/gif"}
# Leave room for multipart headers below nginx's existing client_max_body_size 15M.
MAX_IMAGE_SIZE = 14 * 1024 * 1024


def admin_only(view):
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated or not request.user.is_superuser:
            return HttpResponseForbidden()
        return view(request, *args, **kwargs)
    return wrapped


def gallery_previews(text):
    # Keep source positions only in this parser instance. A text block starts
    # on its parent's current line, even when the first photo is on the next one.
    blocks = []

    def remember_block(block, match, state):
        end = parse_media_block(block, match, state)
        start = state.src.count("\n", 0, match.start())
        parent = state.parent
        while parent:
            start += parent.src.count("\n", 0, parent.cursor)
            parent = parent.parent
        blocks.append((start, start + match.group().count("\n"), state.parent is not None, state.last_token()))
        return end

    parser = article_markdown()
    parser.block.register("media_block", None, remember_block)
    # Keep the registered caption formatters, but skip HTML for the rest of the draft.
    renderer = parser.renderer
    parser.renderer = None
    _, state = parser.parse(text)
    galleries = []
    for start, end, in_text, token in blocks:
        if not photos_only(token["children"]):
            continue
        rows = []
        for row in layout_article_media([token], in_text=in_text):
            images = []
            for photo in photos_only(row["children"]):
                # Only send plain captions and image URLs to the editor DOM.
                html = renderer.render_token(photo, state)
                caption = BeautifulSoup(html, "html.parser").find("figcaption")
                src = photo["attrs"]["url"]
                image = {"src": src, "caption": caption.get_text() if caption else ""}
                dimensions = image_dimensions(src)
                if dimensions:
                    image["width"], image["height"] = dimensions
                images.append(image)
            classes = parse_classes(row["attrs"]["classes"] or "")
            rows.append({"images": images, "classes": classes})
        galleries.append({"start": start, "end": end, "rows": rows})
    return galleries


@never_cache
@admin_only
@require_POST
def preview_post(request, post_type, post_slug):
    post = get_object_or_404(Post, type=post_type, slug=post_slug, lang=get_language())
    text = request.POST.get("text", "")
    if len(text) > 100000:
        return JsonResponse({"error": "Текст слишком длинный"}, status=400)
    if request.POST.get("mode") == "galleries":
        return JsonResponse({"galleries": [] if post.is_raw_html else gallery_previews(text)})
    # Never call show_post: it writes html_cache, timestamps and view counts.
    draft = copy(post)
    for field in ("title", "subtitle", "image", "author"):
        if field in request.POST:
            setattr(draft, field, request.POST[field].strip()[:Post._meta.get_field(field).max_length])
    if request.POST.get("type") in POST_TYPES:
        draft.type = request.POST["type"]
    if request.POST.get("mode") == "social":
        draft.reading_time = calculate_reading_time(text, draft.is_raw_html)
        return social_preview_response(request, draft)

    # Same body as the public show_post tag, without populating the persistent cache.
    html = prepare_article_images(text) if draft.is_raw_html else semantic_headings(markdown_text(text))
    if request.POST.get("mode") == "covers":
        photos = BeautifulSoup(html, "html.parser").select("img[src]")
        return JsonResponse({"photos": list(dict.fromkeys(img["src"] for img in photos))})
    draft.reading_time = calculate_reading_time(html, is_raw_html=True)
    html = render_post_blocks(Context({
        "post": draft, "clickers": {}, "user_votes": set(),
    }), html)
    document = render_to_string("posts/editor-preview.html", {
        "html": html, "post": draft,
        # Headline partials should show the reader's view, including on an admin session.
        "request": {"scheme": request.scheme, "get_host": request.get_host()},
    }, request=request)
    return JsonResponse({"html": document})


@never_cache
@admin_only
@require_POST
@sensitive_variables()
def upload_post_image(request):
    media = request.FILES.get("media")
    if not media or media.content_type not in IMAGE_TYPES:
        return JsonResponse({"error": "Выберите изображение JPEG, PNG, WebP или GIF"}, status=400)
    if not media.size or media.size > MAX_IMAGE_SIZE:
        return JsonResponse({"error": "Нужен непустой файл размером до 14 МБ"}, status=413)
    url = settings.PEPIC_UPLOAD_URL
    if not url or not settings.PEPIC_UPLOAD_CODE:
        return JsonResponse({"error": "Загрузка не настроена на сервере"}, status=503)
    # Accept a bare host only when it matches the configured HTTPS media origin.
    if f"https://{url}" == settings.PEPIC_MEDIA_ORIGIN:
        url = f"{settings.PEPIC_MEDIA_ORIGIN}/upload/multipart/"
    if urlsplit(url).scheme != "https" or not urlsplit(url).netloc:
        return JsonResponse({"error": "Некорректная настройка хранилища"}, status=503)
    try:
        # No redirects: never forward the server credential to another host.
        with requests.post(
            url,
            files={"media": (media.name, media.file, media.content_type)},
            data={"code": settings.PEPIC_UPLOAD_CODE},
            headers={"Accept": "application/json"},
            timeout=(5, 45), allow_redirects=False,
        ) as response:
            if response.status_code not in (200, 201):
                return JsonResponse({"error": "Хранилище отклонило загрузку"}, status=502)
            result = response.json()
            uploaded = result.get("uploaded") if isinstance(result, dict) else None
            # Pepic returns a list even for the single file sent by the editor.
            if isinstance(uploaded, list) and len(uploaded) == 1:
                uploaded = uploaded[0]
            if not isinstance(uploaded, str):
                raise ValueError("Invalid upload response")
            parsed = urlsplit(uploaded)
            if parsed.scheme not in ("http", "https") or not parsed.netloc or any(
                char.isspace() or ord(char) < 32 or char in "<>\"'()\\" for char in uploaded
            ):
                raise ValueError("Invalid upload URL")
    except (requests.RequestException, ValueError):
        # Do not log upstream bodies/exceptions: they may contain the upload code.
        return JsonResponse({"error": "Не удалось загрузить файл. Попробуйте ещё раз"}, status=502)
    return JsonResponse({"uploaded": uploaded})
