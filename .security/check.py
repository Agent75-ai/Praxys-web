"""Defensive checks for Praxys's static public website. No third-party dependencies."""
import pathlib
import re
import ssl
import sys
import urllib.error
import urllib.request
from html.parser import HTMLParser
from urllib.parse import urlsplit

ROOT = pathlib.Path(__file__).resolve().parents[1]
SITE = "https://praxys-consulting.com"
REQUIRED = {
    "default-src": "'none'", "script-src": "'none'",
    "style-src": "'self'", "object-src": "'none'",
    "base-uri": "'none'", "form-action": "'none'",
    "connect-src": "'none'", "img-src": "'self' https://images.unsplash.com",
}

class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.policy = None
        self.referrer = None
        self.unsafe = []
        self.styles = []
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "meta" and a.get("http-equiv", "").lower() == "content-security-policy":
            self.policy = a.get("content", "")
        if tag == "meta" and a.get("name", "").lower() == "referrer":
            self.referrer = a.get("content")
        if tag in {"script", "iframe", "object", "embed", "form", "style", "base"}:
            self.unsafe.append(tag)
        if tag == "link" and a.get("rel") == "stylesheet":
            self.styles.append(a.get("href"))
        for key, value in attrs:
            if key.startswith("on") or key == "style":
                self.unsafe.append(key)
            if key in {"src", "href"} and value is not None:
                v = value.strip()
                scheme = urlsplit(v).scheme.lower()
                if scheme and scheme != "https" or v.startswith("//"):
                    self.unsafe.append(key + ": disallowed URL")
    handle_startendtag = handle_starttag

def policy_dict(value):
    return {parts[0]: " ".join(parts[1:]) for directive in value.split(";")
            if (parts := directive.strip().split())}

def check_html(html):
    page = Page()
    page.feed(html)
    assert page.policy, "Missing CSP"
    directives = policy_dict(page.policy)
    for name, value in REQUIRED.items():
        assert directives.get(name) == value, "CSP changed: " + name
    assert "upgrade-insecure-requests" in directives, "Missing HTTPS upgrade"
    assert page.referrer == "no-referrer", "Missing referrer protection"
    assert not page.unsafe, "Unsafe HTML constructs: " + str(page.unsafe)
    assert "site.css" in page.styles, "Expected stylesheet missing"

def local():
    check_html((ROOT / "index.html").read_text(encoding="utf-8"))
    assert (ROOT / "site.css").is_file(), "Missing stylesheet"
    assert not (ROOT / "admin.js").exists(), "Obsolete public admin returned"
    for path in ROOT.glob("*.js"):
        code = path.read_text(encoding="utf-8")
        assert not re.search(r"\bADMIN_PASSWORD\s*=", code), "Hardcoded admin credential pattern"
    print("Static security checks passed.")

def production():
    ctx = ssl.create_default_context()
    for initial in (SITE, "http://praxys-consulting.com", "https://www.praxys-consulting.com"):
        with urllib.request.urlopen(initial + "/", timeout=15, context=ctx) as response:
            assert urlsplit(response.url).scheme == "https", "HTTPS redirect failed"
            assert urlsplit(response.url).hostname == "praxys-consulting.com", "Unexpected canonical host"
            assert response.status == 200, "Homepage unavailable"
            check_html(response.read().decode("utf-8"))
            headers = response.headers
        print("HTTPS and homepage CSP verified:", initial)
    with urllib.request.urlopen(SITE + "/site.css", timeout=15, context=ctx) as response:
        assert response.status == 200 and "text/css" in response.headers.get("Content-Type", ""), "Stylesheet unavailable"
    try:
        with urllib.request.urlopen(SITE + "/admin.js", timeout=15, context=ctx):
            raise AssertionError("Obsolete admin endpoint is accessible")
    except urllib.error.HTTPError as exc:
        assert exc.code in {404, 410}, "Unexpected status for retired endpoint"
    expected = {"X-Frame-Options": "deny", "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "no-referrer"}
    for name, value in expected.items():
        if headers.get(name, "").lower() != value:
            print("::warning::Pending perimeter header: " + name)
    if not headers.get("Strict-Transport-Security"):
        print("::warning::Pending perimeter header: Strict-Transport-Security")
    if policy_dict(headers.get("Content-Security-Policy", "")).get("frame-ancestors") != "'none'":
        print("::warning::Pending perimeter CSP frame-ancestors")
    if not headers.get("Permissions-Policy"):
        print("::warning::Pending perimeter header: Permissions-Policy")
    print("Live checks passed; perimeter warnings remain separate.")

if __name__ == "__main__":
    local()
    if "--production" in sys.argv:
        production()
