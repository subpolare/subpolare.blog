import mistune
from common.images import prepare_article_images

from common.markdown.club_renderer import Vas3kRenderer
from common.markdown.plugins.cite_block import cite_block
from common.markdown.plugins.club_spoilers import club_spoilers
from common.markdown.plugins.media_block import media_block
from common.markdown.plugins.spoiler import spoiler
from common.markdown.plugins.spotify import spotify
from common.markdown.plugins.text_block import text_block


def article_markdown(renderer=Vas3kRenderer):
    return mistune.create_markdown(
        escape=False,
        hard_wrap=True,
        renderer=renderer(escape=False) if renderer else None,
        plugins=[
            "strikethrough",
            "url",
            "table",
            "speedup",
            text_block,
            spotify,
            media_block,
            spoiler,
            club_spoilers,
            cite_block,
        ]
    )


def markdown_text(text, renderer=Vas3kRenderer):
    html = article_markdown(renderer)(text)
    return prepare_article_images(html) if renderer is Vas3kRenderer else html


def markdown_snippet(text, renderer=Vas3kRenderer):
    markdown = mistune.create_markdown(
        escape=True,
        hard_wrap=True,
        renderer=renderer(escape=True) if renderer else None,
        plugins=[
            "strikethrough",
            "url",
            "speedup",
        ]
    )
    return markdown(text)
