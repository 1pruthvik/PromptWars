"""Lightweight regression checks for the dependency-free frontend."""
import re
from html.parser import HTMLParser
from pathlib import Path


STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
INDEX_HTML = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
APP_JS = (STATIC_DIR / "app.js").read_text(encoding="utf-8")
STYLES_CSS = (STATIC_DIR / "styles.css").read_text(encoding="utf-8")


class FrontendAudit(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()
        self.tabs = []
        self.panels = []
        self.symbols = set()
        self.icon_refs = set()
        self.runtime_assets = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.add(attrs["id"])
        if attrs.get("role") == "tab":
            self.tabs.append(attrs)
        if attrs.get("role") == "tabpanel":
            self.panels.append(attrs)
        if tag == "symbol":
            self.symbols.add(attrs.get("id"))
        if tag == "use" and attrs.get("href"):
            self.icon_refs.add(attrs["href"].lstrip("#"))
        if tag == "script" and attrs.get("src"):
            self.runtime_assets.append(attrs["src"])
        if tag == "link" and attrs.get("href") and attrs.get("rel") == "stylesheet":
            self.runtime_assets.append(attrs["href"])


def audit():
    parser = FrontendAudit()
    parser.feed(INDEX_HTML)
    return parser


def test_tabs_have_complete_aria_relationships():
    page = audit()
    assert len(page.tabs) == 6
    assert len(page.panels) == 6

    tab_ids = {tab["id"] for tab in page.tabs}
    panel_ids = {panel["id"] for panel in page.panels}
    assert tab_ids <= page.ids
    assert panel_ids <= page.ids

    for tab in page.tabs:
        assert tab["aria-controls"] in panel_ids
        assert tab["aria-selected"] in {"true", "false"}
        assert tab["tabindex"] in {"0", "-1"}
    for panel in page.panels:
        assert panel["aria-labelledby"] in tab_ids
        assert panel["aria-hidden"] in {"true", "false"}


def test_badge_and_ui_icons_have_svg_definitions():
    page = audit()
    badge_icons = set(re.findall(r'icon: "([a-z]+)"', APP_JS))
    assert len(badge_icons) == 10
    assert {f"i-badge-{name}" for name in badge_icons} <= page.symbols
    assert page.icon_refs <= page.symbols


def test_frontend_has_no_external_runtime_assets():
    page = audit()
    assert page.runtime_assets == ["/styles.css", "/app.js"]
    assert "@import" not in STYLES_CSS
    assert "url(http" not in STYLES_CSS


def test_core_accessibility_hooks_are_present():
    assert '<html lang="en">' in INDEX_HTML
    assert 'class="skip-link" href="#workspace"' in INDEX_HTML
    assert 'id="feed" class="feed" aria-live="polite"' in INDEX_HTML
    assert 'id="savedDialog" class="dialog" aria-labelledby="saved-title"' in INDEX_HTML
    assert 'id="providerBadge" class="status-pill" role="status"' in INDEX_HTML