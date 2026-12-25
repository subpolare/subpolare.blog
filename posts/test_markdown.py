import os
from pathlib import Path
import subprocess
import sys
import textwrap

from django.test import SimpleTestCase

from common.markdown.markdown import markdown_snippet, markdown_text


class MarkdownRegressionTests(SimpleTestCase):
    def test_unclosed_link_titles_finish_without_exponential_backtracking(self):
        # CVE-2026-33079: both quote styles and reference definitions reach
        # the vulnerable title parser. A subprocess bounds regressions safely.
        code = textwrap.dedent(r'''
            import django
            django.setup()
            from common.markdown.markdown import (
                markdown_snippet, markdown_text,
            )

            for render in (markdown_text, markdown_snippet):
                for quote in ('"', "'"):
                    title = quote + '\\!' * 40
                    for source in ('[x](y ' + title + ')', '[x]: y ' + title):
                        assert isinstance(render(source), str)
            print('ok')
        ''')
        result = subprocess.run(
            [sys.executable, "-c", code],
            cwd=Path(__file__).resolve().parents[1],
            env={**os.environ, "DJANGO_SETTINGS_MODULE": "subpolare.test_settings"},
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "ok")

    def test_valid_quoted_link_titles_still_render(self):
        for render in (markdown_text, markdown_snippet):
            for quote in ('"', "'"):
                title = quote + r'escaped\! title' + quote
                for source in (
                    '[x](https://example.test ' + title + ')',
                    '[x][ref]\n\n[ref]: https://example.test ' + title,
                ):
                    with self.subTest(renderer=render.__name__, source=source):
                        self.assertEqual(
                            render(source),
                            '<p><a href="https://example.test">x</a></p>\n',
                        )

    def test_custom_article_plugins_preserve_nested_markdown(self):
        cases = (
            ('[[[note\n**Text**\n]]]',
             '<div class="block-text note" id=""><p><strong>Text</strong></p>\n</div>\n'),
            ('{{{wide\n**Media**\n}}}',
             '<div class="block-media wide" id=""><strong>Media</strong>\n</div>\n'),
            ('% **Quote**',
             '<div class="block-cite"><p><strong>Quote</strong></p>\n</div>\n'),
            ('[? **Secret** ?]',
             '<p><span class="block-spoiler"><span class="block-spoiler-button">?</span>'
             '<span class="block-spoiler-text"> <strong>Secret</strong> </span></span>\n\n</p>\n'),
        )
        for source, expected in cases:
            with self.subTest(source=source):
                self.assertEqual(markdown_text(source), expected)

    def test_snippets_escape_html_and_keep_markdown_formatting(self):
        html = markdown_snippet('<script>alert(1)</script>\n\n**Bold** and ~~gone~~')
        self.assertNotIn('<script>', html)
        self.assertIn('&lt;script&gt;', html)
        self.assertIn('<strong>Bold</strong> and <del>gone</del>', html)


class ArticleCiteTests(SimpleTestCase):
    def test_explicit_separator_builds_one_citation_with_formatted_paragraphs(self):
        source = "% **Один**\n%\n% Второй абзац на 50%\n%  \n% [Три](/test/)"
        expected = (
            '<div class="block-cite block-cite-multi"><p><strong>Один</strong></p>\n'
            '<p>Второй абзац на 50%</p>\n<p><a href="/test/">Три</a></p>\n</div>\n'
        )
        self.assertEqual(markdown_text(source), expected)
        self.assertEqual(markdown_text(source.replace("\n", "\r\n")), expected)
        self.assertIn(expected, markdown_text(f"[[[\n{source}\n]]]"))

    def test_legacy_citations_stay_separate_without_a_percent_separator(self):
        for separator in ("\n", "\n\n"):
            with self.subTest(separator=separator):
                self.assertEqual(
                    markdown_text("% One" + separator + "% Two"),
                    '<div class="block-cite"><p>One</p>\n</div>\n'
                    '<div class="block-cite"><p>Two</p>\n</div>\n',
                )

    def test_citation_ends_before_unrelated_text_quotes_and_other_citations(self):
        source = "% One\n%\n% Two\n% Three\nOutside\n\n> Center\n>\n> Still centered"
        self.assertEqual(
            markdown_text(source),
            '<div class="block-cite block-cite-multi"><p>One</p>\n<p>Two</p>\n</div>\n'
            '<div class="block-cite"><p>Three</p>\n</div>\n<p>Outside</p>\n'
            '<blockquote>\n<p>Center</p>\n<p>Still centered</p>\n</blockquote>\n',
        )

    def test_pending_paragraph_does_not_consume_text_or_show_a_marker(self):
        self.assertEqual(markdown_text("% One\n%\n% \nOutside"), markdown_text("% One\nOutside"))
        self.assertEqual(markdown_text("% One\n%\n% "), markdown_text("% One"))
        self.assertEqual(markdown_text("% One\n%\nOutside"), markdown_text("% One\n\n%\nOutside"))

    def test_literal_percent_signs_and_fenced_code(self):
        source = "50% скидки\n\n~~~\n% One\n%\n% Two\n~~~"
        self.assertEqual(markdown_text(source), '<p>50% скидки</p>\n<pre><code>% One\n%\n% Two\n</code></pre>\n')


class ArticleSpoilerTests(SimpleTestCase):
    def test_inline_at_line_start_and_in_text_keeps_legacy_markup(self):
        html = markdown_text(">!one!<\n>!two!< then >!**three**!< and [? old ?]")
        self.assertEqual(html.count('<span class="spoiler" tabindex="0">'), 3)
        self.assertNotIn("<details", html)
        self.assertNotIn("<blockquote", html)
        self.assertIn("<strong>three</strong></span>", html)
        self.assertIn('<span class="block-spoiler-button">?</span>', html)
        self.assertIn('<span class="block-spoiler-text"> old </span>', html)

    def test_block_with_plain_title_and_formatted_body_inside_article(self):
        block = ">! # <b> & ответ\n>!\n>! **42**\n>!\n>! - [Ссылка](/test/)\n>! - >!секрет!<"
        for source in (block, f"[[[\n{block}\n]]]", f"[[[.note\nВступление\n\n{block}\n]]]"):
            with self.subTest(source=source):
                html = markdown_text(source)
                self.assertIn('<details class="spoiler"><summary>&lt;b&gt; &amp; ответ</summary>', html)
                self.assertNotIn("<h1", html)
                self.assertIn('<p><strong>42</strong></p>', html)
                self.assertIn('<li><a href="/test/">Ссылка</a></li>', html)
                self.assertIn('<span class="spoiler" tabindex="0">секрет</span>', html)

    def test_only_a_leading_level_one_heading_sets_the_title(self):
        for source in (">! Просто текст", ">! ## Глава", ">! текст\n>! # Позже", ">! #\n>! текст"):
            with self.subTest(source=source):
                self.assertIn("<summary>Спойлер</summary>", markdown_text(source))

    def test_block_ends_before_next_paragraph_and_preserves_quotes_and_code(self):
        html = markdown_text(">! Secret\n\nOutside\n\n> Quote\n\n~~~\n>! literal\n~~~\n\n`>!literal!<`")
        self.assertEqual(html.count('class="spoiler"'), 1)
        self.assertIn("</details>\n<p>Outside</p>", html)
        self.assertIn("<blockquote>", html)
        self.assertIn("<code>&gt;!literal!&lt;</code>", html)


class ArticleButtonTests(SimpleTestCase):
    def test_button_classes_are_composable_and_restricted(self):
        for name in ("small", "big", "inverted", "red", "blue"):
            with self.subTest(name=name):
                html = markdown_text(f"[.button.button-{name}.other Go](/path/)")
                self.assertIn(f'class="button button-{name}" data-markdown-button href="/path/">Go</a>', html)
        html = markdown_text("[.button.button-small.button-blue Телеграм](t.me/subpolare_blog)")
        self.assertIn('class="button button-small button-blue"', html)
        self.assertIn('href="https://t.me/subpolare_blog">Телеграм</a>', html)

    def test_plain_labels_and_safe_targets(self):
        html = markdown_text("[.button <b> & текст](#top)")
        self.assertIn('href="#top">&lt;b&gt; &amp; текст</a>', html)
        self.assertIn('href="#harmful-link"', markdown_text("[.button Go](javascript:bad)"))
        self.assertIn('href="mailto:hello@example.org"', markdown_text("[.button Mail](mailto:hello@example.org)"))

    def test_other_links_and_snippets_do_not_opt_in(self):
        for label in (".NET", ".buttoned foo", "plain", "text .button"):
            with self.subTest(label=label):
                self.assertEqual(markdown_text(f"[{label}](/)"), f'<p><a href="/">{label}</a></p>\n')
        html = markdown_snippet("[.button Text](/) >!inline!<")
        self.assertIn('<a href="/">.button Text</a>', html)
        self.assertNotIn('class="spoiler"', html)
