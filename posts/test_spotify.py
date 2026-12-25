from bs4 import BeautifulSoup
from django.test import SimpleTestCase

from common.markdown.markdown import markdown_snippet, markdown_text


class SpotifyPlayerTests(SimpleTestCase):
    resource_id = "0123456789ABCDEFGHIJKL"
    url = f"https://open.spotify.com/track/{resource_id}"

    def render(self, source):
        return BeautifulSoup(markdown_text(f"[[[\n{source}\n]]]"), "html.parser")

    def test_club_links_and_localized_share_urls(self):
        for kind in ("track", "album", "artist", "playlist", "show", "episode"):
            for prefix in ("", "intl-de/"):
                url = f"https://open.spotify.com/{prefix}{kind}/{self.resource_id}?si=x&extra=y#fragment"
                for source in (url, f"  {url}  "):
                    with self.subTest(source=source):
                        doc = self.render(source)
                        self.assertEqual(len(doc.select(".block-text > figure.spotify-player iframe")), 1)
                        player = doc.iframe
                        self.assertEqual(player["src"], f"https://open.spotify.com/embed/{kind}/{self.resource_id}")
                        self.assertEqual(player["loading"], "lazy")
                        self.assertEqual(player["referrerpolicy"], "strict-origin-when-cross-origin")
                        self.assertIn("encrypted-media", player["allow"])
                        self.assertIsNone(doc.find(["br", "p", "a", "figcaption"]))

    def test_players_in_separate_paragraphs(self):
        doc = self.render(f"До\n\n{self.url}\n\n{self.url}\n\nПосле\nещё")
        self.assertEqual([x.name for x in doc.div.find_all(recursive=False)], ["p", "figure", "figure", "p"])
        self.assertEqual(len(doc.select("br")), 1)
        self.assertIn("После<br/>\nещё", str(doc))

    def test_named_links_buttons_code_and_legacy_album_link(self):
        album = self.url.replace("/track/", "/album/") + "?si=test"
        doc = self.render(f"🎧 На фон: [Spotify]({album}), [Apple Music](https://music.apple.com/)")
        self.assertEqual(doc.a.get_text(), "Spotify")
        self.assertEqual(doc.a["href"], album)
        self.assertIsNone(doc.iframe)
        for source in (f"[.button Слушать]({self.url})", f"`{self.url}`", f"~~~\n{self.url}\n~~~",
                       f"[![](https://example.test/cover.jpg)]({self.url})", "{{{\n" + self.url + "\n}}}"):
            with self.subTest(source=source):
                self.assertIsNone(self.render(source).iframe)

    def test_stays_in_text_blocks_only(self):
        for source in (self.url, f"<{self.url}>", f"![]({self.url})", "{{{\n" + self.url + "\n}}}"):
            self.assertNotIn("<iframe", markdown_text(source))
            self.assertNotIn("<iframe", markdown_snippet(source))
        html = markdown_text(f"{self.url}\n\n[[[.note\n{self.url}\n]]]\n\n{self.url}")
        doc = BeautifulSoup(html, "html.parser")
        self.assertEqual(len(doc.select("a")), 2)
        self.assertEqual(len(doc.select(".block-text.note > figure iframe")), 1)

    def test_only_known_spotify_resources(self):
        for url in (self.url + "X", self.url[:-1], self.url + "/more", self.url.replace("track", "user"),
                    self.url.replace(".com", ".com.example.test"), self.url.replace(".com", ".com@other.test"),
                    self.url.replace("open.", "someone@open."), "https://spotify.link/short"):
            with self.subTest(url=url):
                self.assertIsNone(self.render(url).iframe)
                self.assertIsNone(self.render(f"![]({url})").iframe)

    def test_only_a_bare_url_can_fill_the_whole_paragraph(self):
        url = self.url
        for source in (
            f"До {url}", f"{url} после", f"До\n{url}", f"{url}\nПосле", f"До\n{url}\nПосле",
            f"{url}\n{url}", f"{url} {url}", f"{url}.", f"{url}?si=test.", f"{url} — альбом",
            f"<{url}>", f"[{url}]({url})", f"[Spotify]({url})", f"![]({url})",
            f'![Обложка]({url} "Подпись")', f"**{url}**", f"*{url}*", f"> {url}", f"% {url}",
            f">! {url}", f"- {url}", f"# {url}", f"    {url}", f"[? {url} ?]",
        ):
            with self.subTest(source=source):
                self.assertIsNone(self.render(source).iframe)

    def test_mixed_paragraphs_keep_their_own_links(self):
        url = self.url
        doc = self.render(f"До\n{url}\n\n{url}\n\n{url}\nПосле")
        self.assertEqual(len(doc.select(".block-text > figure iframe")), 1)
        self.assertEqual([a["href"] for a in doc.select("p a")], [url, url])
        self.assertEqual(len(doc.select("p br")), 2)
