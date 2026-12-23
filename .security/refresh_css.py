"""Run after reviewing site.css to update both version and integrity in one step."""
import re
from check import PAGES, ROOT, check_css, check_html, integrity, style_url


def main():
    css = (ROOT / "site.css").read_bytes()
    check_css(css)
    tag = f'<link rel="stylesheet" href="{style_url(css)}" integrity="{integrity(css)}">'
    changes = {}
    for name in PAGES:
        path = ROOT / name
        text, count = re.subn(r'<link rel="stylesheet" [^>]*>', tag, path.read_text(encoding="utf-8"))
        if count != 1:
            raise ValueError("Expected one stylesheet per page")
        check_html(text, css, name == "index.html")
        changes[path] = text
    for path, text in changes.items():
        path.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
