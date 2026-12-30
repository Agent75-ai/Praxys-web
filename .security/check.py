"""Guardrails for the static Praxys website. Uses only Python's standard library."""
import base64
import hashlib
import os
import re
import sys
import time
import urllib.error
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOST = "praxys-consulting.com"
SITE = "https://" + HOST
CONTACT = "https://wa.me/5492944770005?text=Hola%20Praxys%2C%20quisiera%20agendar%20una%20conversaci%C3%B3n"
PAGES = ("index.html", "404.html")
ARCHIVED = {"content.js", "main.js", "professional-site.js", "language.js",
            "styles.css", "content.json", "papers/README.md"}
POLICY = {
    "default-src": "'none'", "script-src": "'none'", "style-src": "'self'",
    "img-src": "'self'", "connect-src": "'none'", "font-src": "'none'",
    "object-src": "'none'", "base-uri": "'none'", "form-action": "'none'",
    "frame-src": "'none'", "worker-src": "'none'", "upgrade-insecure-requests": "",
}
PHOTO = re.compile(r"assets/[a-z-]+-([0-9a-f]{12})\.webp")
CONTAINERS = set("html head title body main header footer nav section article div ul li "
                 "h1 h2 h3 p span b strong small details summary".split())
EXTRA = {
    "meta": {"name", "charset", "content", "http-equiv"},
    "link": {"rel", "href", "integrity"},
    "a": {"href", "rel"},
    "img": {"src", "alt", "width", "height", "loading", "decoding"},
}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def directives(policy):
    result = {}
    for item in policy.split(";"):
        words = item.split()
        if words:
            key = words[0].lower()
            require(key not in result, "Duplicate CSP directive")
            result[key] = " ".join(words[1:])
    return result


def digest(data):
    return hashlib.sha256(data).hexdigest()[:12]


def style_url(css):
    return "/site.css?v=" + digest(css)


def integrity(css):
    return "sha384-" + base64.b64encode(hashlib.sha384(css).digest()).decode("ascii")


class Page(HTMLParser):
    """Validate this site's small HTML vocabulary, including navigation destinations."""
    def __init__(self, css):
        super().__init__()
        self.css = css
        self.head = self.policy = self.referrer = False
        self.styles = self.contacts = 0
        self.images, self.ids, self.anchors = [], set(), set()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        require(len(a) == len(attrs), "Duplicate HTML attribute")
        require(tag in CONTAINERS or tag in EXTRA, "Unexpected HTML element")
        require(set(a) <= EXTRA.get(tag, set()) | {"id", "class", "lang", "role", "aria-label"},
                "Unexpected HTML attribute")
        if "id" in a:
            require(a["id"] not in self.ids, "Duplicate anchor")
            self.ids.add(a["id"])
        if tag == "head":
            self.head = True
        if tag == "meta":
            require(self.head, "Metadata outside head")
            kind = a.get("http-equiv", "").lower()
            if kind == "content-security-policy":
                require(not self.policy and directives(a["content"]) == POLICY, "Unexpected CSP")
                self.policy = True
            elif kind:
                require(kind == "x-dns-prefetch-control" and a["content"] == "off",
                        "Unexpected http-equiv")
            if a.get("name", "").lower() == "referrer":
                require(a["content"] == "no-referrer", "Unexpected referrer setting")
                self.referrer = True
        if tag in {"link", "img", "body"}:
            require(self.policy and self.referrer, "Protection must precede resources and body")
        if tag == "link":
            require(self.head, "Unexpected link placement")
            if a["rel"] == "stylesheet":
                self.styles += 1
                require(a["href"] == style_url(self.css) and a.get("integrity") == integrity(self.css),
                        "CSS version/integrity mismatch")
            else:
                require(a["rel"] == "canonical" and a["href"] == SITE + "/", "Unexpected resource link")
        if tag == "img":
            require(a["src"].startswith("/") and PHOTO.fullmatch(a["src"][1:]), "Non-local image")
            self.images.append(a["src"][1:])
        if tag == "a":
            dest = a["href"]
            if dest == CONTACT:
                require({"noopener", "noreferrer"} <= set(a.get("rel", "").split()), "Unprotected contact")
                self.contacts += 1
            elif dest.startswith("#"):
                self.anchors.add(dest[1:])
            else:
                require(dest == "/", "Unexpected destination")

    def handle_endtag(self, tag):
        if tag == "head":
            self.head = False


def check_html(html, css, home=True):
    page = Page(css)
    page.feed(html)
    page.close()
    require(page.policy and page.referrer and page.styles == 1, "Missing security metadata or CSS")
    require(page.anchors <= page.ids, "Broken navigation")
    if home:
        require(page.contacts and page.images, "Homepage missing contact or images")
    return page.images


def check_css(css):
    text = css.decode("utf-8")
    require(not re.search(r"@import|image-set\s*\(|https?:|//|\\", text, re.I), "Unexpected CSS reference")
    urls = re.findall(r"""url\(\s*['"]?([^'")\s]+)['"]?\s*\)""", text, re.I)
    require(len(urls) == 1 and text.lower().count("url(") == 1 and PHOTO.fullmatch(urls[0]),
            "Expected a single local cover")
    return urls


def check_photo(path, data):
    match = PHOTO.fullmatch(path)
    require(match and match[1] == digest(data), "Unexpected image contents")
    require(data[:4] == b"RIFF" and data[8:12] == b"WEBP"
            and int.from_bytes(data[4:8], "little") + 8 == len(data), "Invalid WebP")


def local():
    require((ROOT / "CNAME").read_text().strip() == HOST, "Unexpected custom domain")
    cfg = (ROOT / "_config.yml").read_text()
    exclusions = set(re.findall(r"^  - (\S+)$", cfg, re.M))
    require(cfg.startswith("exclude:\n") and exclusions == ARCHIVED | {".security", ".github"},
            "Check Pages exclusions")
    css = (ROOT / "site.css").read_bytes()
    photos = check_css(css)
    for name in PAGES:
        photos += check_html((ROOT / name).read_text(encoding="utf-8"), css, name == PAGES[0])
    require(len(photos) == len(set(photos)), "Duplicate photo")
    for path in photos:
        check_photo(path, (ROOT / path).read_bytes())
    files = set(PAGES) | set(photos) | ARCHIVED | {"CNAME", "site.css", "_config.yml"}
    for path in ROOT.rglob("*"):
        rel = path.relative_to(ROOT)
        if rel.parts[0] in {".git", ".github", ".security"}:
            continue
        require(not path.is_symlink(), "Unexpected symlink")
        if path.is_file():
            paper = rel.parent == Path("papers") and path.suffix == ".pdf"
            require(str(rel) in files or paper, "Unexpected file in publication tree")
            if path.suffix == ".js":
                require(not re.search(rb"\bADMIN_PASSWORD\s*=", path.read_bytes()), "Legacy password pattern")
    print(f"Static checks passed. Two HTML pages, CSS integrity, {len(photos)} local images and contact verified.")
    return css, photos


class CanonicalRedirect(urllib.request.HTTPRedirectHandler):
    """Only the known homepage redirects may be followed."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        require(req.full_url in {"http://" + HOST + "/", "https://www." + HOST + "/"}
                and newurl == SITE + "/", "Unexpected redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def verify_file(opener, url, mime, expected):
    request = urllib.request.Request(url, headers={"Cache-Control": "no-cache"})
    with opener.open(request, timeout=15) as r:
        require(r.status == 200 and r.headers.get_content_type() == mime, "Unexpected status or MIME type")
        require(r.url == (url if url.startswith(SITE + "/") else SITE + "/"), "Unexpected final URL")
        require(r.read(len(expected) + 1) == expected, "Published file differs from approved revision")
        return r.headers


def verify_removed(opener, path):
    request = urllib.request.Request(SITE + "/" + path, method="HEAD")
    try:
        with opener.open(request, timeout=15):
            raise ValueError("Retired file is still published")
    except urllib.error.HTTPError as e:
        e.close()
        require(e.code in {404, 410}, "Unexpected response for retired file")


def perimeter(headers, page="index.html"):
    hsts = headers.get("Strict-Transport-Security", "")
    age = re.search(r"(?:^|;)\s*max-age\s*=\s*(\d+)\s*(?:;|$)", hsts, re.I)
    require(age and int(age[1]) > 0, "HTTPS transport policy missing or disabled")
    print(f"Verified HSTS, max-age {int(age[1])} seconds on {page}")
    pending = []
    for name, value in {"X-Frame-Options": "deny", "X-Content-Type-Options": "nosniff",
                        "Referrer-Policy": "no-referrer"}.items():
        if headers.get(name, "").lower().strip() != value:
            pending.append(name)
    if directives(headers.get("Content-Security-Policy", "")).get("frame-ancestors") != "'none'":
        pending.append("CSP frame-ancestors")
    permissions = headers.get("Permissions-Policy", "").lower().replace(" ", "").split(",")
    if not all(feature + "=()" in permissions for feature in ("camera", "microphone", "geolocation", "payment", "usb")):
        pending.append("Permissions-Policy")
    for name in pending:
        print(f"::warning::Pending server setting: {name} ({page})")
    return pending


def production(css, photos):
    # Use normal system certificate validation. Never request an origin from HTML or response data.
    opener = urllib.request.build_opener(CanonicalRedirect())
    home = (ROOT / "index.html").read_bytes()
    # Pages publishes separately. Allow it a bounded window to finish after a push.
    deadline = time.monotonic() + (240 if os.getenv("GITHUB_EVENT_NAME") == "push" else 0)
    while True:
        try:
            headers = verify_file(opener, SITE + "/", "text/html", home)
            break
        except (ValueError, urllib.error.URLError, TimeoutError):
            if time.monotonic() >= deadline:
                raise
            print("Waiting for Pages to serve this revision...", flush=True)
            time.sleep(15)
    for alias in ("http://" + HOST + "/", "https://www." + HOST + "/"):
        verify_file(opener, alias, "text/html", home)
    print("HTTPS, canonical redirects and live homepage bytes verified.")
    error_headers = verify_file(opener, SITE + "/404.html", "text/html", (ROOT / "404.html").read_bytes())
    verify_file(opener, SITE + style_url(css), "text/css", css)
    for path in photos:
        verify_file(opener, SITE + "/" + path, "image/webp", (ROOT / path).read_bytes())
    print(f"Published error page, stylesheet and {len(photos)} images match this revision.")
    for path in sorted({"admin.js"} | {p for p in ARCHIVED if p.endswith(".js")}):
        verify_removed(opener, path)
    print("Retired JS files are not served.")
    if headers.get("cf-ray"):
        print("HTTPS response handled by Cloudflare.")
    elif headers.get("Server", "").lower() == "github.com":
        print("HTTPS response identifies GitHub Pages.")
    else:
        print("HTTPS response provider not identified.")
    pending = sorted(set(perimeter(headers)) | set(perimeter(error_headers, "404.html")))
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as out:
            out.write("### Verificación del sitio publicado\n\n")
            out.write("HTTPS, HSTS, redirecciones, HTML, CSS, imágenes y exclusiones verificados.\n\n")
            out.write("Cabeceras pendientes de configuración en el servidor: "
                      + (", ".join(pending) or "ninguna") + ".\n")
    print("Verified live files. Pending server settings:", len(pending))


if __name__ == "__main__":
    assets = local()
    if "--production" in sys.argv:
        production(*assets)
