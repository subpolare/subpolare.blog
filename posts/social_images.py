"""Render the 1200 × 800 link preview without modifying article images or HTML."""
from functools import lru_cache
from hashlib import sha256
from io import BytesIO
import json
from math import cos, radians, sin

from django.conf import settings
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.views.decorators.http import require_safe
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from common.images import pepic_filename, storage_path
from posts.models import Post
from posts.social_palettes import cover_colors, selected_color

VERSION = "5"
SIZE = (1200, 800)
NO_BREAK_AFTER = frozenset("в с по о на под за от к из и а для во я бы не лишь".split())


def card_fields(post):
    return (
        post.title or post.og_title or "", post.subtitle or "", post.author or "",
        post.main_image() or "", post.reading_time, selected_color(post),
    )


def social_image_url(request, post):
    version = sha256(json.dumps((VERSION, *card_fields(post)), ensure_ascii=False).encode()).hexdigest()[:16]
    path = reverse("post_social_image", kwargs={"post_type": post.type, "post_slug": post.slug})
    return request.build_absolute_uri(f"{path}?v={version}")


def card_domain(request):
    host = request.get_host().split(":")[0]
    return "subpolare.com" if host in ("subpolare.com", "www.subpolare.com") else "subpolare.ru"


def cover_path(url):
    try:
        name = pepic_filename(url)
    except ValueError:
        return None
    return storage_path(name) if name else None


@lru_cache(maxsize=24)
def font(size, weight="Medium"):
    path = settings.BASE_DIR / f"frontend/static/fonts/ubuntu/Ubuntu-{weight}.woff"
    return ImageFont.truetype(str(path), size, layout_engine=ImageFont.Layout.BASIC)


@lru_cache(maxsize=1)
def avatar_badge():
    scale, diameter, border = 4, 53, 2
    size = (diameter + 2 * border) * scale
    badge = Image.new("RGBA", (size, size))
    ImageDraw.Draw(badge).ellipse((0, 0, size - 1, size - 1), fill="white")
    with Image.open(settings.BASE_DIR / "frontend/static/images/logo_128.png") as source:
        icon = ImageOps.fit(source.convert("RGBA"), (diameter * scale,) * 2, method=Image.Resampling.LANCZOS)
    mask = Image.new("L", icon.size)
    ImageDraw.Draw(mask).ellipse((0, 0, icon.width - 1, icon.height - 1), fill=255)
    badge.paste(icon, (border * scale, border * scale), mask)
    return badge.resize((diameter + 2 * border,) * 2, Image.Resampling.BOX)


@lru_cache(maxsize=1)
def shade():
    # The two gradients of design B, at the same combined opacity as the mockup.
    stops = [(0, (24, 18, 13, 252)), (.27, (23, 16, 10, 227)), (.5, (19, 13, 6, 199)),
             (.79, (18, 11, 6, 13)), (1, (18, 11, 6, 0))]
    row = Image.new("RGBA", (SIZE[0], 1))
    for (a, start), (b, end) in zip(stops, stops[1:]):
        for x in range(round(a * SIZE[0]), round(b * SIZE[0])):
            f = (x / SIZE[0] - a) / (b - a)
            row.putpixel((x, 0), tuple(round(u + (v - u) * f) for u, v in zip(start, end)))
    dx, dy = sin(radians(25)), cos(radians(25))
    fade = Image.new("L", (120, 80))
    length = (fade.width * dx + fade.height * dy) * .58
    fade.putdata([max(0, round(201 * (1 - (x * dx + (79 - y) * dy) / length)))
                  for y in range(80) for x in range(120)])
    lower = Image.new("RGBA", SIZE, "#15100b")
    lower.putalpha(fade.resize(SIZE))
    result = Image.alpha_composite(lower, row.resize(SIZE))
    result.putalpha(result.getchannel("A").point(lambda x: x * .91))
    return result


@lru_cache(maxsize=1024)
def advance(char, weight):
    # Fractional advances keep the tightly tracked Cyrillic type stable across font sizes.
    return font(1000, weight).getlength(char) / 1000


def draw_line(draw, text, x, baseline, size, weight, tracking, fill="white"):
    face = font(size, weight)
    for char in text:
        draw.text((round(x), round(baseline)), char, font=face, anchor="ls", fill=fill)
        x += size * (advance(char, weight) + tracking)
    return x


def fit_lines(text, title):
    """Score one- and two-line breaks using the original preview template."""
    words = text.split()
    if not words:
        return [], 0
    weight, tracking, width, base = ("Bold", -.047, 728, 158) if title else ("Medium", -.034, 720, 54)

    def unit(s):
        return sum(max(0, advance(ch, weight) + tracking) for ch in s)

    lengths = [unit(word) for word in words]
    space = unit(" ")
    total = sum(lengths) + space * (len(words) - 1)
    size = min(base, int(width / max(total, .01)))
    best = size + 17 if title else size * 3 + 25
    split = 0
    left = -space
    for i, word in enumerate(words[:-1], 1):
        left += lengths[i - 1] + space
        if word.lower() in NO_BREAK_AFTER or words[i].lower() in ("бы", "же", "ли"):
            continue
        right = total - left - space
        widest = max(left, right, .01)
        candidate = min(base, int(width / widest))
        uneven = 1 - min(left, right) / widest
        if title:
            score = candidate - uneven * 12 - 4 * (left < right) + 48 * word.endswith(":")
        else:
            score = candidate * 3 - uneven * 15 - 2 * (left < right) + 5 * word.endswith((",", ";"))
            if i == len(words) - 1 and words[i].isdigit():
                score -= 8
        if score > best:
            best, size, split = score, candidate, i
    lines = [" ".join(words[:split]), " ".join(words[split:])] if split else [" ".join(words)]
    # Bound very long unbroken titles without drawing over the photograph or footer.
    size = max(28 if title else 24, size)
    for i, line in enumerate(lines):
        remaining = unit(line)
        if remaining * size > width:
            while line and (remaining + unit("…")) * size > width:
                remaining -= unit(line[-1])
                line = line[:-1]
            lines[i] = line.rstrip() + "…"
    return lines, size


def card_layers(title, subtitle, author, domain, cover, reading_time):
    """Both Godmode and the public JPEG use the same background and title mask."""
    canvas = Image.new("RGB", SIZE, "#333333")
    if cover:
        try:
            with Image.open(cover) as source:
                canvas = ImageOps.fit(ImageOps.exif_transpose(source).convert("RGB"), SIZE, method=Image.Resampling.LANCZOS)
        except (OSError, Image.DecompressionBombError):
            pass
    colors = cover_colors(canvas)
    overlay = shade()
    canvas.paste(overlay, mask=overlay.getchannel("A"))
    draw = ImageDraw.Draw(canvas)
    end = draw_line(draw, domain, 67, 154, 36, "Bold", -1.6 / 36)
    x = round(end + 35)
    clock = Image.new("L", (120, 120))
    icon = ImageDraw.Draw(clock)
    icon.ellipse((8, 8, 112, 112), outline=238, width=9)
    icon.line([(60, 28), (60, 64), (80, 72)], fill=238, width=9)
    canvas.paste("white", (x, 126, x + 29, 155), clock.resize((29, 29), Image.Resampling.LANCZOS))
    draw_line(draw, f"{reading_time} минут чтения", x + 40, 151, 27, "Medium", -.4 / 27, "#EEEEEE")
    canvas.paste(avatar_badge(), (67, 623), avatar_badge())
    draw_line(draw, author, 141, 663, 31, "Medium", -.7 / 31)

    titles, size = fit_lines(title, True)
    subtitles, small = fit_lines(subtitle, False)
    gap = 25 if titles and subtitles else 0
    sub_height = small * 1.13 * len(subtitles)
    if titles:
        size = min(size, round((386 - gap - sub_height) / (1.04 * len(titles))))
    y = 392 - (size * 1.04 * len(titles) + gap + sub_height) / 2
    mask = Image.new("L", SIZE)
    ink = ImageDraw.Draw(mask)
    for line in titles:
        draw_line(ink, line, 59, y + size * .892, size, "Bold", -.047, 255)
        y += size * 1.04
    y += gap
    if subtitles:
        caption = Image.new("L", SIZE)
        for line in subtitles:
            draw_line(ImageDraw.Draw(caption), line, 65, y + small * .937, small, "Medium", -.034, 255)
            y += small * 1.13
        shadow = caption.filter(ImageFilter.GaussianBlur(6)).point(lambda alpha: alpha * .7)
        canvas.paste("#1A1008", (0, 2, SIZE[0], SIZE[1] + 2), shadow)
        canvas.paste("white", (0, 0, *SIZE), caption)
    return canvas, mask, colors


def render_card(title, subtitle, author, domain, cover=None, reading_time=5, choice="fog"):
    canvas, mask, colors = card_layers(title, subtitle, author, domain, cover, reading_time)
    canvas.paste(colors.get(choice, choice), (0, 0, *SIZE), mask)
    output = BytesIO()
    canvas.save(output, "JPEG", quality=92, optimize=True)
    return output.getvalue()


@lru_cache(maxsize=128)
def cached_card(fields, domain, path, modified):
    title, subtitle, author, _, reading_time, choice = fields
    return render_card(title, subtitle, author, domain, path, reading_time, choice)


@require_safe
def post_social_image(request, post_type, post_slug):
    post = get_object_or_404(Post.visible_objects(), type=post_type, slug=post_slug)
    fields = card_fields(post)
    path = cover_path(fields[3])
    try:
        modified = path.stat().st_mtime_ns if path else None
    except OSError:
        path, modified = None, None
    content = cached_card(fields, card_domain(request), path, modified)
    response = HttpResponse(content, content_type="image/jpeg")
    response["Cache-Control"] = "public, max-age=3600"
    response["X-Content-Type-Options"] = "nosniff"
    return response
