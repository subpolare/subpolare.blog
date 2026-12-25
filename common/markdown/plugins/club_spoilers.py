"""Club spoilers for article Markdown, including the blog's [[[text blocks]]]."""
import re

from mistune.plugins.spoiler import INLINE_SPOILER_PATTERN, parse_inline_spoiler


def parse_block_spoiler(block, match, state):
    # Mistune's built-in block spoiler only works at depth zero. Read explicitly
    # prefixed lines here so the same block also works inside a text block.
    text = re.sub(r"^ {0,3}>! ?", "", match.group(), flags=re.MULTILINE)
    child = state.child_state(text)
    block.parse(child, block.block_quote_rules)
    title = ""
    if child.tokens:
        first = child.tokens[0]
        if first.get("style") == "atx" and first["attrs"]["level"] == 1:
            title = child.tokens.pop(0)["text"]
    state.append_token({
        "type": "block_spoiler",
        "attrs": {"title": title},
        "children": child.tokens,
    })
    return match.end()


def club_spoilers(md):
    # A closed >!phrase!< at the start of a line is neither a quote nor a block.
    not_inline = r"^(?! {0,3}>!.+?!<)"
    md.block.specification["block_quote"] = not_inline + md.block.specification["block_quote"]
    md.block.register("block_spoiler", not_inline + r"(?: {0,3}>![^\n]*(?:\n|$))+",
                      parse_block_spoiler, before="block_quote")
    md.inline.register("inline_spoiler", INLINE_SPOILER_PATTERN, parse_inline_spoiler)
