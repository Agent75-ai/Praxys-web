"""Offline regression fixtures. Nothing is sent over the network."""
import unittest
from email.message import Message
from urllib.request import Request

import check


class SecurityTests(unittest.TestCase):
    css = (check.ROOT / "site.css").read_bytes()
    html = (check.ROOT / "index.html").read_text(encoding="utf-8")

    def reject(self, old, new):
        self.assertIn(old, self.html)
        with self.assertRaises(ValueError):
            check.check_html(self.html.replace(old, new, 1), self.css)

    def test_wrong_whatsapp(self):
        self.reject("wa.me/5492944770005", "wa.me/0000000000")

    def test_referrer(self):
        self.reject('name="referrer"', 'name="other"')

    def test_css_integrity(self):
        with self.assertRaises(ValueError):
            check.check_html(self.html, self.css + b" /* modified */")

    def test_duplicate_policy(self):
        self.reject("img-src 'self'", "img-src 'self'; img-src 'self'")

    def test_script(self):
        self.reject("<main>", "<main><script></script>")

    def test_extra_attribute(self):
        self.reject("<main>", '<main style="">')

    def test_early_request(self):
        self.reject("<head>", '<head><link rel="preload" href="/site.css">')

    def test_unapproved_image(self):
        self.reject('src="/assets/', 'src="https://example.org/assets/')

    def test_extra_stylesheet(self):
        with self.assertRaises(ValueError):
            check.check_css(self.css + b' @import "other.css";')

    def test_altered_image(self):
        path = next((check.ROOT / "assets").glob("*.webp"))
        with self.assertRaises(ValueError):
            check.check_photo("assets/" + path.name, path.read_bytes()[:-1] + b"xtra")

    def test_redirect(self):
        handler = check.CanonicalRedirect()
        origin = Request("http://" + check.HOST + "/")
        for other in ("http://" + check.HOST + "/", "https://example.org/"):
            with self.assertRaises(ValueError):
                handler.redirect_request(origin, None, 301, "", {}, other)
        self.assertEqual(handler.redirect_request(origin, None, 301, "", {}, check.SITE + "/").full_url,
                         check.SITE + "/")

    def test_missing_hsts(self):
        with self.assertRaises(ValueError):
            check.perimeter(Message())

    def test_disabled_hsts(self):
        headers = Message()
        headers["Strict-Transport-Security"] = "max-age=0"
        with self.assertRaises(ValueError):
            check.perimeter(headers)


if __name__ == "__main__":
    unittest.main()
