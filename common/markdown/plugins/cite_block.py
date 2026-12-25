import re

__all__ = ["cite_block"]

CITE_BLOCK_PATTERN = r'^\% (?P<cite_block_text>[\s\S]+?)$'
# Only an explicit percent-only line joins two citations. Adjacent legacy
# citations and ordinary blank lines must keep their original boundaries.
# The form strips the last space of an empty "% " at the end of the post.
CITE_CONTINUATION = re.compile(r'\n%[ \t]*\n%(?: ([^\n]*)|(?=\n?\Z))')


def parse_cite_block(block, m, state):
    paragraphs = [m.group("cite_block_text")]
    end = m.end()
    while continuation := CITE_CONTINUATION.match(state.src, end):
        end = continuation.end()
        text = continuation.group(1)
        if not text or not text.strip():
            break  # Empty paragraph just inserted by Enter in the editor.
        paragraphs.append(text)

    child = state.child_state("\n\n".join(paragraphs))
    block.parse(child)

    token = {"type": "cite_block", "children": child.tokens}
    if len(paragraphs) > 1:
        token["attrs"] = {"multi": True}
    state.append_token(token)
    return end


def render_cite_block(renderer, text, multi=False):
    classes = "block-cite block-cite-multi" if multi else "block-cite"
    return f'<div class="{classes}">{text}</div>\n'


def cite_block(md):
    """Render the blog's left-aligned % citations, including multiple paragraphs."""
    md.block.register("cite_block", CITE_BLOCK_PATTERN, parse_cite_block)
    if md.renderer and md.renderer.NAME == "html":
        md.renderer.register("cite_block", render_cite_block)
