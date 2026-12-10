"""The wiki: generated pages up to date, links and figures resolve, the renderer is
safe, and the workspace serves it."""

import re
from pathlib import Path

import pytest

from bowsim import explain, mdlite, wikigen
from bowsim.metrics import DYNAMIC_KEYS
from bowsim.sweep import DEFAULT_OUTPUTS

WIKI = wikigen.WIKI
PAGES = sorted(WIKI.glob("*.md"))


def test_generated_pages_are_up_to_date():
    for name, fn in wikigen.GENERATED.items():
        assert (WIKI / name).read_text(encoding="utf-8") == fn(), \
            f"wiki/{name} is stale: run `bowsim wiki`"


def test_every_metric_is_explained():
    missing = [k for k in list(DEFAULT_OUTPUTS) + list(DYNAMIC_KEYS) if k not in explain.M]
    assert not missing
    for k, e in explain.M.items():
        assert e["group"] in [g for g, _ in explain.GROUPS], k
        assert e["label"] and e["short"], k


def test_pages_have_title_and_licence_footer():
    assert len(PAGES) >= 15
    for p in PAGES:
        md = p.read_text(encoding="utf-8")
        assert md.startswith("# "), p.name
        assert "CC BY-SA 4.0" in md.strip().splitlines()[-1], p.name


def _ids(md):
    html = mdlite.render(md)
    return set(re.findall(r'id="([^"]+)"', html))


def test_links_and_images_resolve():
    ids = {p.name: _ids(p.read_text(encoding="utf-8")) for p in PAGES}
    for p in PAGES:
        md = p.read_text(encoding="utf-8")
        for img in re.findall(r"!\[[^\]]*\]\(([^)\s]+)\)", md):
            assert (WIKI / img).is_file(), f"{p.name}: missing image {img}"
        for url in re.findall(r"(?<!!)\[[^\]]+\]\(([^)\s]+)\)", md):
            if url.startswith(("http:", "https:", "mailto:")):
                continue
            path, _, anchor = url.partition("#")
            target = path or p.name
            assert target in ids, f"{p.name}: broken link {url}"
            assert not anchor or anchor in ids[target], f"{p.name}: no anchor {url}"


def test_results_reference_has_an_anchor_per_metric():
    ids = _ids((WIKI / "results-reference.md").read_text(encoding="utf-8"))
    assert set(explain.M) <= ids


def test_page_order_lists_every_page():
    slugs = [p["slug"] for p in wikigen.pages()]
    assert slugs[0] == "Home" and sorted(slugs) == sorted(p.stem for p in PAGES)
    assert all(s in slugs for s in wikigen.ORDER)


def test_renderer_escapes_and_restricts():
    h = mdlite.render('<script>x</script> <img src=x onerror=y> [a](javascript:alert(1)) '
                      '<a id="ok"></a> <a href="x">no</a> `<b>`')
    assert "<script" not in h and "<img src=x" not in h and "javascript:" not in h
    assert '<a id="ok"></a>' in h and '<a href="x">' not in h
    assert "<code>&lt;b&gt;</code>" in h


def test_renderer_blocks():
    md = ("# T\n\nPara *em* **strong** [l](p.md#a) ![i](img/a.svg)\n\n"
          "* one\n* two\n  * nested\n\n  more\n* three\n\n1. a\n2. b\n\n"
          "| x | y |\n|---|--:|\n| 1 | 2 |\n\n> q\n\n```\n<raw>\n```\n\n---\n\n## T\n")
    h = mdlite.render(md, link=lambda u: "L:" + u, image=lambda u: "I:" + u)
    assert '<h1 id="t">' in h and '<h2 id="t-1">' in h
    assert "<em>em</em>" in h and "<strong>strong</strong>" in h
    assert 'href="L:p.md#a"' in h and 'src="I:img/a.svg"' in h
    assert h.count("<ul>") == 2 and "<ol>" in h and h.count("<li>") == 6
    assert "<p>more</p>" in h
    assert 'style="text-align:right"' in h and "<blockquote>" in h and "&lt;raw&gt;" in h
    assert "<hr>" in h


def test_app_links():
    r = wikigen.render_page("Home")
    assert 'href="#learn/how-a-bow-works"' in r["html"]
    r = wikigen.render_page("the-shot")
    assert 'src="/wiki/img/shot-frames.svg"' in r["html"]
    with pytest.raises(KeyError):
        wikigen.render_page("../server")


def test_wiki_endpoints():
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient
    from bowsim.server import create_app
    c = TestClient(create_app(Path(__file__).resolve().parents[1] / "examples", processes=1))
    pages = c.get("/api/wiki").json()
    assert pages[0]["slug"] == "Home"
    page = c.get("/api/wiki/materials").json()
    assert page["title"] == "Materials" and "<h1" in page["html"]
    assert c.get("/api/wiki/nope").status_code == 404
    assert c.get("/wiki/img/anatomy.svg").status_code == 200
    info = c.get("/api/info").json()
    assert info["explain"]["draw_weight_lbf"]["short"]
