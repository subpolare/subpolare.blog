"""Spotify players in article text blocks. Adapted from vas3k.club (MIT)."""
import re


SPOTIFY_URL = re.compile(
    r"(?i:https?://(?:www\.)?open\.spotify\.com)/(?:intl-[a-zA-Z0-9-]+/)?"
    r"(track|album|playlist|artist|episode|show)/([a-zA-Z0-9]{22})/?"
    r"(?:[?#][a-zA-Z0-9._~%+:&=?#/-]*[a-zA-Z0-9_=-])?"
)


def _spotify_paragraphs(md, state):
    # Before inline parsing we can distinguish a bare URL from <url> and [url](url).
    for block in state.tokens:
        if block["type"] != "text_block":
            continue
        for index, token in enumerate(block["children"]):
            if token["type"] != "paragraph":
                continue
            match = SPOTIFY_URL.fullmatch(token.get("text", "").strip(" \r\n\t\f"))
            if match:
                kind, identifier = match.groups()
                block["children"][index] = {
                    "type": "spotify",
                    "attrs": {"kind": kind, "identifier": identifier},
                }


def spotify(md):
    if md.renderer and md.renderer.NAME == "html":
        md.before_render_hooks.append(_spotify_paragraphs)
