__all__ = ["media_block"]

from common.markdown.plugins.utils import parse_classes_and_ids
from common.regexp import ARTICLE_IMAGE_RE

MEDIA_BLOCK_PATTERN = r'\{{3}(?P<media_block_classes>[^\s]+)?(?P<media_block_text>[\s\S]+?)\}{3}'


def photos_only(blocks):
    """Keep image tokens (including captions) only if the entire block is photos."""
    photos = []
    for block in blocks:
        if block["type"] == "blank_line":
            continue
        if block["type"] != "paragraph":
            return []
        for item in block["children"]:
            if item["type"] in ("linebreak", "softbreak"):
                continue
            if item["type"] == "text" and not item["raw"].strip():
                continue
            if item["type"] != "image" or not ARTICLE_IMAGE_RE.match(item["attrs"]["url"]):
                return []
            photos.append(item)
    return photos


def _photo_rows(photos):
    start = 0
    while start < len(photos):
        # Leave four as 2 + 2 rather than ending the gallery with a single photo.
        size = 2 if len(photos) - start in (2, 4) else 3
        # Match manual rows: one paragraph with spaces between photos, no <br>.
        items = [photos[start]]
        for photo in photos[start + 1:start + size]:
            items.extend([{"type": "text", "raw": " "}, photo])
        yield {
            "type": "media_block",
            "attrs": {"classes": f".block-media__{size}"},
            "children": [{"type": "paragraph", "children": items}],
        }
        start += size


def layout_article_media(tokens, *, in_text=False):
    """Apply defaults only to top-level photos and untagged {{{ ... }}} blocks."""
    for token in tokens:
        if token["type"] == "text_block":
            children = list(layout_article_media(token["children"], in_text=True))
            yield {**token, "children": children}
            continue

        if token["type"] == "media_block" and not token["attrs"]["classes"]:
            blocks = token["children"]
        elif token["type"] == "paragraph" and not in_text:
            blocks = [token]
        else:
            yield token
            continue

        photos = photos_only(blocks)
        if len(photos) > 1 and token["type"] == "media_block":
            yield from _photo_rows(photos)
        elif len(photos) == 1 and not in_text:
            yield {"type": "media_block", "attrs": {"classes": ".block-media__full"}, "children": blocks}
        else:
            yield token


def parse_media_block(block, m, state):
    text = m.group("media_block_text")
    classes = m.group("media_block_classes")

    child = state.child_state(text)
    block.parse(child)

    state.append_token({"type": "media_block", "children": child.tokens, "attrs": {"classes": classes}})
    return m.end()


def render_media_block(renderer, text, **attrs):
    text = text.replace("<p>", "").replace("</p>", "")  # dirty hack to fix some browsers
    classes, ids = parse_classes_and_ids(attrs.get("classes") or "")
    return f'<div class="block-media {" ".join(classes)}" id="{" ".join(ids)}">{text}</div>\n'


def media_block(md):
    """
    Custom plugin which supports media-like things:

    {{{
    some text
    }}}

    They are custom to subpolare blog
    """
    md.block.register("media_block", MEDIA_BLOCK_PATTERN, parse_media_block)
    if md.renderer and md.renderer.NAME == "html":
        md.renderer.register("media_block", render_media_block)
