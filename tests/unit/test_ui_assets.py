"""The redesigned page ships its own font and 3D scene: nothing may come from another site."""

from __future__ import annotations

import re
from pathlib import Path

STATIC = Path(__file__).resolve().parents[2] / "src" / "scamurai" / "web" / "static"


def test_page_assets_exist_and_are_local() -> None:
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    for ref in re.findall(r'(?:src|href)="(/static/[^"]+)"', html):
        assert (STATIC / ref.removeprefix("/static/")).is_file(), ref
    assert not re.findall(r'(?:src|href)="https?://(?!cybercrime\.gov\.in)', html)
    assert "style=" not in html  # the content security policy blocks inline styles


def test_styles_and_scripts_load_nothing_from_outside() -> None:
    for name in ("app.css", "app.js", "scene.js"):
        text = (STATIC / name).read_text(encoding="utf-8")
        assert not re.search(r"""(?:url\(|import\s*\(?|from\s+)["']?https?://""", text), name
    css = (STATIC / "app.css").read_text(encoding="utf-8")
    for ref in re.findall(r'url\("(/static/[^"]+)"\)', css):
        assert (STATIC / ref.removeprefix("/static/")).is_file(), ref
    for font in (STATIC / "fonts").glob("*.woff2"):  # every font ships with its licence
        assert (STATIC / "fonts" / (font.name.split("-latin")[0].split("-devanagari-4")[0] + ".LICENSE.txt")).is_file(), font.name


def test_page_works_without_motion_or_webgl() -> None:
    css = (STATIC / "app.css").read_text(encoding="utf-8")
    js = (STATIC / "app.js").read_text(encoding="utf-8")
    assert "prefers-reduced-motion: reduce" in css and "no-3d" in css
    assert 'classList.add("no-3d")' in js and "saveData" in js


def test_every_translated_label_has_hindi() -> None:
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    js = (STATIC / "app.js").read_text(encoding="utf-8")
    page = js[js.index("page: {"):js.index("const PAGE_EN")]
    missing = [k for k in set(re.findall(r'data-i18n="(\w+)"', html)) if not re.search(rf"\b{k}: ", page)]
    assert not missing, missing
