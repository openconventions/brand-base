"""Tests of tools/brand.py with the fictional fixture brands in tests/fixtures/."""

import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from jsonschema import Draft202012Validator
from referencing import Registry, Resource

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures"
XHTML = 'xmlns:h="http://www.w3.org/1999/xhtml"'
XLINK = 'xmlns:xlink="http://www.w3.org/1999/xlink"'
SVG_NS = "http://www.w3.org/2000/svg"
ALERT = "<img src=x onerror=alert(1)>"
# An editor file: a prefix bound to SVG but unused, editor elements and attributes, RDF, a comment
# and CDATA without markup; check accepts it, build ships it without any of that.
EDITOR_SVG = f"""<?xml version="1.0" encoding="UTF-8"?>
<!-- Created with an editor -->
<svg xmlns="{SVG_NS}" xmlns:svg="{SVG_NS}" {XLINK}
     xmlns:sodipodi="http://sodipodi.sourceforge.net/DTD/sodipodi-0.dtd"
     xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape"
     xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"
     viewBox="0 0 64 64" width="64" height="64" role="img" sodipodi:docname="symbol.svg">
  <title>Example Co &amp; friends</title>
  <sodipodi:namedview id="view" pagecolor="#ffffff" inkscape:zoom="1"/>
  <metadata><rdf:RDF><rdf:Description rdf:about=""/></rdf:RDF></metadata>
  <style><![CDATA[ rect {{ fill: #0f766e }} ]]></style>
  <defs><circle id="dot" cx="32" cy="32" r="14"/></defs>
  <g inkscape:label="Layer 1" inkscape:groupmode="layer">
    <rect x="4" y="4" width="56" height="56" rx="12"/>
    <use xlink:href="#dot" fill="#fafaf7"/>
  </g>
</svg>
"""
sys.path.insert(0, str(ROOT / "tools"))
import brand  # noqa: E402
import oc_release  # noqa: E402


def png_size(data):
    return struct.unpack(">II", data[16:24])


def edit_json(path, change):
    data = json.loads(path.read_text(encoding="utf-8"))
    change(data)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def run(*argv):
    with contextlib.redirect_stdout(io.StringIO()) as out:
        code = brand.main([str(a) for a in argv])
    return code, out.getvalue()


class Case(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def fixture(self, name="example-co"):
        return Path(shutil.copytree(FIXTURES / name, self.tmp / name))

    def problems(self, root):
        return brand.check(root)[1]

    def assertProblem(self, root, text):
        problems = self.problems(root)
        self.assertTrue(any(text in p for p in problems), f"{text!r} not in {problems}")


class CheckTest(Case):
    def test_the_fixtures_are_clean(self):
        self.assertEqual(self.problems(FIXTURES / "example-co"), [])

    def test_profile_and_fixture_tokens_follow_their_schemas(self):
        problems = brand.Problems()
        for path in sorted((ROOT / "profiles").glob("*.json")):
            brand.schema_problems(brand.read_json(path), "profile.schema.json", path.name, problems)
            self.assertEqual(brand.read_json(path)["name"], path.stem)
        self.assertEqual(problems, [])

    def test_a_name_outside_the_vocabulary_fails(self):
        root = self.fixture()
        identity = root / "src/identity.json"
        edit_json(identity, lambda d: d["assets"][4].update(kind="mascot"))
        self.assertProblem(root, "assets/4/kind")
        edit_json(identity, lambda d: d["assets"][4].update(kind="x-robot"))
        self.assertProblem(root, "kind 'x-robot' is not declared in vocabulary.kind")

    def test_two_assets_with_one_name_fail(self):
        root = self.fixture()
        edit_json(root / "src/identity.json", lambda d: d["assets"].append(dict(d["assets"][0])))
        self.assertProblem(root, "gives the same file name as assets[0]")

    def test_a_surface_must_name_a_palette_colour(self):
        root = self.fixture()
        edit_json(root / "src/identity.json", lambda d: d["assets"][3].update(surface="brand-plum"))
        self.assertProblem(root, "surface 'brand-plum' names no colour of color.palette")

    def test_svg_hygiene(self):
        cases = {
            "has no <title>": ("<title>Example Co</title>", ""),
            'has no role="img"': (' role="img"', ""),
            "contains a <script>": ("</svg>", "<script>alert(1)</script></svg>"),
            "event attribute onload": ('role="img"', 'role="img" onload="alert(1)"'),
            "references 'https://example.com/a.png'": (
                "</svg>", '<image href="https://example.com/a.png" width="1" height="1"/></svg>'),
            "references 'https://example.com/f.svg#g'": (
                'fill="#0f766e"', 'fill="url(https://example.com/f.svg#g)"'),
        }
        self.assertSvgProblems(cases.items())

    def assertSvgProblems(self, cases):
        for message, (old, new) in cases:
            with self.subTest(message):
                root = self.fixture()
                try:
                    svg = root / "src/logo/symbol.svg"
                    text = svg.read_text()
                    self.assertIn(old, text)
                    svg.write_text(text.replace(old, new, 1))
                    self.assertProblem(root, message)
                finally:
                    shutil.rmtree(root)

    def test_svg_hygiene_is_an_allowlist(self):
        end, fill = "</svg>", 'fill="#0f766e"'
        ext = "references 'https://example.com/a.png'"
        cases = {
            # declarations, processing instructions, comments that an HTML parser ends early
            "contains <!DOCTYPE": ("<svg", '<!DOCTYPE svg [<!ENTITY x "y">]><svg'),
            "contains <!ENTITY": ("<svg", '<!ENTITY x "y"><svg'),
            "processing instruction <?xml-stylesheet": (
                "<svg", '<?xml-stylesheet href="https://example.com/a.css"?><svg'),
            "has a comment with < or >": (end, "<!--><image href=x onerror=alert(1)>--></svg>"),
            # elements: case, foreignObject, other namespaces, text
            "contains a <script>": (end, "<SCRIPT>alert(1)</SCRIPT></svg>"),
            "contains a <script> ": (end, "<Script>alert(1)</Script></svg>"),
            "contains a <foreignObject>": (end, '<foreignObject width="1" height="1"/></svg>'),
            "HTML and MathML are not allowed": (end, f'<h:iframe {XHTML} src="#a"/></svg>'),
            "HTML and MathML are not allowed ": (
                end, '<metadata><m:math xmlns:m="http://www.w3.org/1998/Math/MathML"/></metadata></svg>'),
            # what an HTML parser reads differently: prefixed SVG, CDATA, elements in title and desc
            "writes <s:desc> with a prefix": (
                end, f'<s:desc xmlns:s="{SVG_NS}">Example</s:desc></svg>'),
            "has a CDATA section with < or >": (end, f"<desc><![CDATA[>{ALERT}]]></desc></svg>"),
            "<desc> holds an element": (end, f"<desc><style><![CDATA[</style>{ALERT}]]></style></desc></svg>"),
            "<desc> holds an element ": (end, f"<desc><title><![CDATA[</title>{ALERT}]]></title></desc></svg>"),
            "<title> holds an element": ("</title>", "<desc>x</desc></title>"),
            "declares the default namespace 'http://www.w3.org/1999/xhtml'": (
                end, '<foreignObject><img xmlns="http://www.w3.org/1999/xhtml" src="#a"/></foreignObject></svg>'),
            "contains <iframe>, which is not an SVG element": (end, '<iframe src="#a"/></svg>'),
            "contains <text>; convert text to paths": (end, '<text x="0" y="10">Example</text></svg>'),
            # references in attributes other than href, animated references
            "references 'https://example.com/' in src": (end, f'<image src="https://example.com/" {fill}/></svg>'),
            "references 'https://example.com/' in xml:base": (
                end, '<g xml:base="https://example.com/"><use href="#a"/></g></svg>'),
            "references 'https://example.com/a.svg#x' in xlink:href": (
                end, f'<use {XLINK} xlink:href="https://example.com/a.svg#x"/></svg>'),
            "references 'other.svg#x' in href": (end, '<use href="other.svg#x"/></svg>'),
            "<set> animates href": (end, '<a href="#a"><set attributeName="href" to="javascript:alert(1)"/></a></svg>'),
            "<animate> animates xlink:href": (
                end, f'<a {XLINK} xlink:href="#a"><animate attributeName="xlink:href" values="javascript:alert(1)"/></a></svg>'),
            # CSS: case, imports, escapes, string URLs in functions
            "references 'https://example.com/f.svg#g'": (fill, 'fill="URL(https://example.com/f.svg#g)"'),
            "references 'https://example.com/f.svg#g' ": (fill, 'style="fill: Url(https://example.com/f.svg#g)"'),
            "imports an external style sheet": (end, '<style>@IMPORT "https://example.com/a.css";</style></svg>'),
            "uses a backslash escape in CSS": (end, '<style>@\\69mport "https://example.com/a.css";</style></svg>'),
            "uses a backslash escape in CSS ": (fill, 'style="fill: u\\72l(https://example.com/f.svg#g)"'),
            "uses image-set()": (end, '<style>rect { fill: image-set("https://example.com/a.png" 1x) }</style></svg>'),
            "uses image-set() ": (end, '<style>svg { --x: "https://example.com/a.png";'
                                              ' background: image-set(var(--x) 1x) }</style></svg>'),
            # a comment marker inside a CSS string starts no comment
            "imports an external style sheet ": (end, '<style>@charset "/*"; @import url(https://example.com/'
                                                 'a.css); a { content: "*/" }</style></svg>'),
            "references 'https://example.com/f.svg#g'  ": (
                fill, """style='content: "/*"; fill: url(https://example.com/f.svg#g); content: "*/"'"""),
            "references 'https://example.com/f.svg#g'   ": (
                end, '<style>a { content: "x\n" /*" ; fill: url(https://example.com/f.svg#g); */ }</style></svg>'),
            # a string may hold the other quote, and the next string is still read as one
            "uses image-set()  ": (
                end, """<style>div { background-image: image-set("https://example.com/a.png'x" 1x) }</style></svg>"""),
            "uses image-set()   ": (end, """<style>x { b: "'" } div { background-image: image-set("https://example.com/a.png" 1x) }</style></svg>"""),
            "uses -webkit-image-set()": (fill, """style='b: "&apos;"; cursor: -webkit-image-set("https://example.com/a.png" 1x)'"""),
            # url() only for a local #id or embedded data, read in the raw text: comment markers,
            # quotes and parentheses inside url() or around it hide nothing
            "uses image-set()    ": (end, '<style>a { b: url(#/*) } div { background-image:'
                                    ' image-set("https://example.com/a.png" 1x) }</style></svg>'),
            ext: (end, '<style>a { b: url(#/*) } div { background: url(https://example.com/a.png) }</style></svg>'),
            "uses image-set()     ": (end, """<style>a { b: url(#"#) } div { background-image:"""
                                     """ image-set('https://example.com/a.png' 1x) }</style></svg>"""),
            "uses image-set()      ": (end, '<style>a { b: image-set("#a" calc((1 + 1) * 1x),'
                                      ' "https://example.com/a.png" 1x) }</style></svg>'),
            "references '#/*'": (end, '<style>a { b: url(#/*) }</style></svg>'),
            # url(#id) only where it names an SVG element; elsewhere a page's <base href> fetches it
            "uses url(#…) outside": (end, '<style>svg { background-image: url(#a) }</style></svg>'),
            "uses url(#…) outside ": (end, '<style>@font-face { font-family: x; src: url(#c) }</style></svg>'),
            "uses url(#…) outside  ": (fill, 'style="cursor: url(#a), auto"'),
            "<image> takes only an embedded data: image": (end, '<image href="#a" width="1" height="1"/></svg>'),
            "references 'https://example.com/p' in ping": (end, '<a href="#a" ping="https://example.com/p"><rect/></a></svg>'),
            # data: URIs only for raster images and fonts
            "references 'data:text/html,x' in href": (end, '<a href="data:text/html,x"><rect/></a></svg>'),
            "references 'data:image/svg+xml,x' in href": (end, '<image href="data:image/svg+xml,x"/></svg>'),
            "references 'data:text/css,x'": (fill, 'fill="url(data:text/css,x)"'),
        }
        for attribute in ("srcset", "srcdoc", "data", "action"):
            cases[f"references 'https://example.com/' in {attribute}"] = (
                end, f'<g {attribute}="https://example.com/"/></svg>')
        self.assertSvgProblems((message.strip(), change) for message, change in cases.items())

    def test_deep_nesting_is_refused_before_the_build(self):
        root = self.fixture()
        svg = root / "src/logo/symbol.svg"
        svg.write_text(svg.read_text().replace("</svg>", "<g>" * 150 + "</g>" * 150 + "</svg>"))
        self.assertTrue(any("levels are allowed" in p for p in self.problems(root)))

    def test_svg_metadata_and_embedded_resources_stay_allowed(self):
        root = self.fixture()
        svg = root / "src/logo/symbol.svg"
        svg.write_text(svg.read_text().replace("</svg>", (
            '<metadata><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
            '<rdf:Description rdf:about=""/></rdf:RDF></metadata>'
            '<g data-name="C:\\Logos\\Final"/>'
            '<style>rect { font-family: var(--font, "Example Sans"), "Bauer\'s Sans"; fill: url(#g) }'
            ' @font-face { src: url(data:font/woff2;base64,AA) format("woff2") }</style>'
            '<image href="data:image/png;base64,AA" width="1" height="1"/></svg>')))
        self.assertEqual(self.problems(root), [])

    def test_editor_metadata_is_allowed(self):
        root = self.fixture()
        (root / "src/logo/symbol.svg").write_text(EDITOR_SVG)
        self.assertEqual(self.problems(root), [])

    def test_a_prefixed_svg_root_fails(self):
        root = self.fixture()
        (root / "src/logo/symbol.svg").write_text(
            f'<s:svg xmlns:s="{SVG_NS}" viewBox="0 0 64 64" role="img"><s:title>Example Co</s:title>'
            f"<s:desc><![CDATA[>{ALERT}]]></s:desc></s:svg>")
        self.assertProblem(root, "writes <s:svg> with a prefix; SVG elements are unprefixed")
        self.assertProblem(root, "has a CDATA section with < or >")

    def test_sanitise_writes_a_canonical_svg(self):
        svg = brand.sanitise_svg(EDITOR_SVG.encode()).decode()
        self.assertTrue(svg.startswith(f'<svg xmlns="{SVG_NS}" {XLINK} height="64" role="img"'), svg)
        for absent in ("<![CDATA[", "<!--", "<?", "sodipodi", "inkscape", "rdf", "metadata", "xmlns:svg"):
            self.assertNotIn(absent, svg)
        self.assertEqual(set(re.findall(r"<(\w+):", svg)), set())
        self.assertIn("<title>Example Co &amp; friends</title>", svg)
        self.assertIn("<style> rect { fill: #0f766e } </style>", svg)
        self.assertIn('<use fill="#fafaf7" xlink:href="#dot"/>', svg)
        self.assertEqual(brand.sanitise_svg(svg.encode()).decode(), svg)  # a fixed point
        # Without xlink: attributes there is no xlink namespace; text is escaped; events are dropped.
        clean = brand.sanitise_svg(f'<svg xmlns="{SVG_NS}" {XLINK} onload="x"><desc>a &lt; b &gt; c'
                                   "</desc></svg>".encode()).decode()
        self.assertEqual(clean, f'<svg xmlns="{SVG_NS}"><desc>a &lt; b &gt; c</desc></svg>\n')

    def test_build_ships_and_renders_the_sanitised_svg(self):
        root = self.fixture()
        (root / "src/logo/symbol.svg").write_text(EDITOR_SVG)
        (root / "src/web/favicon.svg").write_text(EDITOR_SVG.replace("64", "32"))
        with mock.patch.object(brand, "render", wraps=brand.render) as render:
            code, out = run("build", root, "--out", self.tmp / "dist")
        self.assertEqual(code, 0, out)
        for call in render.call_args_list:
            self.assertFalse(Path(call.args[0]).resolve().is_relative_to(root.resolve()), call)
        for rel in ("logo/svg/example-symbol-color-on-light.svg", "favicon/favicon.svg"):
            svg = (self.tmp / "dist" / rel).read_text()
            self.assertEqual(svg.encode(), brand.sanitise_svg(svg.encode()))
            for absent in ("<![CDATA[", "<!--", "sodipodi", "inkscape", "<metadata"):
                self.assertNotIn(absent, svg)
            self.assertEqual(re.findall(r"<(\w+):", svg), [])

    def test_svg_sources_must_be_utf8(self):
        root = self.fixture()
        svg = root / "src/logo/symbol.svg"
        text = svg.read_text()
        svg.write_bytes(('<?xml-stylesheet href="https://example.com/a.css"?>' + text).encode("utf-16"))
        self.assertProblem(root, "src/logo/symbol.svg: is not UTF-8")
        svg.write_bytes(('<?xml version="1.0" encoding="ISO-8859-1"?>' + text).encode("latin-1"))
        self.assertProblem(root, "declares the encoding ISO-8859-1; only UTF-8 is allowed")

    def test_a_contrast_miss_is_an_error(self):
        root = self.fixture()
        edit_json(root / "src/tokens.json", lambda d: d["color"]["role"]["light"]["brand-text"]
                  .update({"$value": "{color.palette.mint}"}))
        self.assertProblem(root, "contrast: light: brand-text on background is 1.41:1, needs 4.5:1")
        code, out = run("build", root, "--out", self.tmp / "dist")
        self.assertEqual(code, 1)
        self.assertFalse((self.tmp / "dist").exists())

    def test_tokens_need_every_role_and_a_palette_background(self):
        root = self.fixture()

        def change(d):
            del d["color"]["role"]["dark"]["focus"]
            d["color"]["context"]["dark"]["background"]["$value"] = "{color.role.light.text}"

        edit_json(root / "src/tokens.json", change)
        self.assertProblem(root, "color.role.dark.focus is missing")
        self.assertProblem(root, "color.context.dark.background must reference a colour of color.palette")

    def test_token_values_are_checked_once_each(self):
        root = self.fixture()
        tokens = root / "src/tokens.json"

        def change(d):
            d["color"]["palette"]["teal"]["$value"]["hex"] = "#000000"
            d["color"]["palette"]["mint"]["$extensions"] = {"io.github.openconventions.medium": {"cmyk": [1]}}
            d["color"]["role"]["light"]["text"] = {"$value": {
                "colorSpace": "srgb", "components": [0, 0, 0], "alpha": 0.5}}
            d["color"]["role"]["dark"]["text"] = {"$value": {
                "colorSpace": "srgb", "components": [0, 0, 0], "alpha": "1"}}
            d["color"]["role"]["light"]["focus"] = {"$value": "{color.role.dark.focus}"}
            d["color"]["role"]["dark"]["focus"] = {"$value": "{color.role.light.focus}"}

        edit_json(tokens, change)
        problems = self.problems(root)
        mismatch = [p for p in problems if "hex #000000 does not match the components (#0f766e)" in p]
        self.assertEqual(len(mismatch), 1, problems)
        for text in ("color.palette.mint: unknown medium 'cmyk'", "light text is translucent",
                     "color.role.dark.text: alpha must be a number from 0 to 1", "circular reference"):
            self.assertTrue(any(text in p for p in problems), f"{text!r} not in {problems}")

    def test_contrast_uses_the_shipped_hex(self):
        tokens = {"color": {"palette": {"grey": {"$type": "color", "$value": {
            "colorSpace": "srgb", "components": [0.5, 0.5, 0.5], "hex": "#7f8080"}}}}}
        problems = brand.Problems()
        value = brand.colour(tokens, "color.palette.grey", problems)
        self.assertEqual(problems, [])
        self.assertEqual(value, (127 / 255, 128 / 255, 128 / 255, 1, "#7f8080"))

    def test_the_contrast_formula_follows_wcag(self):
        black, white = (0, 0, 0), (1, 1, 1)
        self.assertAlmostEqual(brand.contrast(black, white), 21)
        self.assertAlmostEqual(brand.contrast(white, white), 1)
        self.assertAlmostEqual(brand.contrast((118 / 255,) * 3, white), 4.54, places=2)

    def test_shipped_fonts_need_their_hash_and_licence(self):
        root = self.fixture()
        font = root / "src/fonts/woff2/example-serif.woff2"
        font.parent.mkdir(parents=True)
        font.write_bytes(b"wOF2 not a real font")
        entry = {
            "family": "Example Serif", "style": "italic", "file": "fonts/woff2/example-serif.woff2",
            "source": "https://example.com/fonts/example-serif", "sha256": "0" * 64, "licence": "OFL-1.1",
        }
        edit_json(root / "src/identity.json", lambda d: d["fonts"].append(entry))
        self.assertProblem(root, "the SHA-256 of fonts/woff2/example-serif.woff2 does not match")
        self.assertProblem(root, "the licence text fonts/OFL-1.1.txt is missing")
        entry["sha256"] = hashlib.sha256(font.read_bytes()).hexdigest()
        edit_json(root / "src/identity.json", lambda d: d["fonts"].__setitem__(1, entry))
        (root / "src/fonts/OFL-1.1.txt").write_text("Licence text\n")
        self.assertEqual(self.problems(root), [])
        self.assertEqual(run("build", root, "--out", self.tmp / "dist")[0], 0)
        css = (self.tmp / "dist/fonts/fonts.css").read_text()
        self.assertIn('src: url("woff2/example-serif.woff2") format("woff2");', css)
        self.assertTrue((self.tmp / "dist/fonts/OFL-1.1.txt").is_file())
        for licence in ("../../x", "OFL-1.1 OR MIT"):
            edit_json(root / "src/identity.json", lambda d: d["fonts"][1].update(licence=licence))
            self.assertProblem(root, "fonts/1/licence")

    def test_font_families_are_escaped_in_css(self):
        css = brand.fonts_css([{"family": 'Bad"} body{x:\\', "style": "normal", "file": "fonts/woff2/a.woff2"}])
        self.assertIn('font-family: "Bad\\22 } body{x:\\5c ";', css)

    def test_web_sources_must_fit_the_profile(self):
        root = self.fixture()
        edit_json(root / "src/identity.json", lambda d: d["web"].update(favicon="src/logo/horizontal.svg"))
        self.assertProblem(root, "web.favicon: aspect 4.000 does not fit favicon/favicon.ico")
        edit_json(root / "src/identity.json", lambda d: d["web"].update(favicon="src/web/favicon.svg"))
        profiles = self.tmp / "profiles"
        profiles.mkdir()
        profile = brand.read_json(ROOT / "profiles/web-2026.json")
        profile["outputs"].append({"path": "app/web/mono.png", "source": ["monochrome"], "format": "png",
                                   "width": 16, "height": 16, "required": True})
        (profiles / "web-2026.json").write_text(json.dumps(profile))
        edit_json(root / "src/identity.json", lambda d: d["web"].pop("monochrome"))
        with mock.patch.object(brand, "PROFILES", profiles):
            self.assertProblem(root, "app/web/mono.png needs one of monochrome")

    def test_a_brand_with_only_a_favicon_builds_for_the_web(self):
        root = self.fixture()
        edit_json(root / "src/identity.json", lambda d: d.update(
            web={"profile": "web-2026", "favicon": "src/web/favicon.svg"}))
        self.assertEqual(self.problems(root), [])
        self.assertEqual(run("build", root, "--out", self.tmp / "dist")[0], 0)
        manifest = json.loads((self.tmp / "dist/manifest.json").read_text())
        self.assertIn("app/web/apple-touch-icon.png", manifest["files"])
        self.assertNotIn("openGraph", manifest["usage"])

    def test_an_embedded_brand_lives_in_design_brand(self):
        root = self.fixture()
        (root / "design").mkdir()
        (root / "src").rename(root / "design/brand")
        identity = root / "design/brand/identity.json"
        identity.write_text(identity.read_text().replace('"src/', '"design/brand/'))
        self.assertEqual(self.problems(root), [])

    def test_a_brand_without_a_dark_context(self):
        root = self.fixture()

        def change(d):
            del d["color"]["context"]["dark"], d["color"]["role"]["dark"]

        edit_json(root / "src/tokens.json", change)
        loaded, problems = brand.check(root)
        self.assertEqual(problems, [])
        css = brand.brand_css(loaded["identity"], loaded["palette"], loaded["contexts"])
        self.assertIn(':root,\n[data-theme="light"] {', css)
        self.assertNotIn("dark", css)

    def test_the_pdf_date_ignores_the_environment(self):
        source = FIXTURES / "example-co/src/logo/symbol.svg"
        pdfs = set()
        for epoch in (None, "", "1700000000"):
            env = {k: v for k, v in os.environ.items() if k != "SOURCE_DATE_EPOCH"}
            if epoch is not None:
                env["SOURCE_DATE_EPOCH"] = epoch
            with mock.patch.dict(os.environ, env, clear=True):
                pdfs.add(brand.render(source, "pdf"))
        self.assertEqual(len(pdfs), 1)

    def test_a_source_name_never_reads_as_an_option(self):
        shutil.copy(FIXTURES / "example-co/src/logo/symbol.svg", self.tmp / "-o.svg")
        with contextlib.chdir(self.tmp):
            png = brand.render(Path("-o.svg"), "png", 16, 16)
        self.assertEqual(png_size(png), (16, 16))


class BuildTest(Case):
    @classmethod
    def setUpClass(cls):
        cls._dist = tempfile.TemporaryDirectory()
        cls.dist = Path(cls._dist.name) / "dist"
        code, out = run("build", FIXTURES / "example-co", "--out", cls.dist)
        assert code == 0, out
        cls.manifest = json.loads((cls.dist / "manifest.json").read_text())

    @classmethod
    def tearDownClass(cls):
        cls._dist.cleanup()

    def test_file_names(self):
        files = set(self.manifest["files"])
        for name in ("logo-horizontal-color-on-light", "logo-horizontal-white-on-dark",
                     "symbol-color-on-light", "symbol-white-on-brand-teal", "x-mascot-color-on-light"):
            self.assertIn(f"logo/svg/example-{name}.svg", files)
            self.assertIn(f"logo/pdf/example-{name}.pdf", files)
        self.assertIn("logo/png/example-logo-horizontal-color-on-light-1280.png", files)
        self.assertIn("logo/png/example-symbol-color-on-light-64.png", files)
        for path in ("favicon/favicon.ico", "favicon/favicon.svg", "favicon/favicon-32.png",
                     "app/web/apple-touch-icon.png", "app/web/icon-maskable-512.png",
                     "app/web/icon-monochrome-512.png", "app/web/site.webmanifest",
                     "social/example-og-1200.png", "tokens/tokens.json", "tokens/brand.css",
                     "tokens/contrast.json", "RIGHTS.md"):
            self.assertIn(path, files)
        self.assertFalse(any(p.startswith("fonts/") for p in files), "a font that may not be shipped")
        self.assertEqual(sorted(files), sorted(set(files)))

    def test_png_sizes_in_the_manifest(self):
        files = self.manifest["files"]
        for name, asset in self.manifest["assets"].items():
            series = [640, 1280] if asset["aspect"] >= 2.5 else [256, 512]
            extra = [64] if name == "symbol-color-on-light" else []
            self.assertEqual(sorted(map(int, asset["png"])), sorted(series + extra))
            for width, path in asset["png"].items():
                self.assertEqual(files[path]["width"], int(width))
                self.assertEqual(files[path]["height"], round(int(width) / asset["aspect"]))

        def size(path):
            return files[path]["width"], files[path]["height"]

        self.assertEqual(size("app/web/apple-touch-icon.png"), (180, 180))
        self.assertEqual(size("app/web/icon-maskable-512.png"), (512, 512))
        self.assertEqual(size("social/example-og-1200.png"), (1200, 630))

    def test_ico_frames(self):
        data = (self.dist / "favicon/favicon.ico").read_bytes()
        reserved, kind, count = struct.unpack("<HHH", data[:6])
        self.assertEqual((reserved, kind, count), (0, 1, 3))
        for i, size in enumerate((16, 32, 48)):
            entry = data[6 + 16 * i: 22 + 16 * i]
            width, height, _, _, planes, bits, length, offset = struct.unpack("<BBBBHHII", entry)
            self.assertEqual((width, height, planes, bits), (size, size, 1, 32))
            frame = data[offset: offset + length]
            self.assertEqual(frame[:8], b"\x89PNG\r\n\x1a\n")
            self.assertEqual(png_size(frame), (size, size))

    def test_ico_entries_of_256_pixels_are_zero(self):
        frame = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + struct.pack(">II", 256, 256) + b"rest"
        data = brand.ico([frame])
        self.assertEqual(struct.unpack("<BB", data[6:8]), (0, 0))
        self.assertEqual(data[22:], frame)

    def test_default_width_series(self):
        root = self.fixture()
        edit_json(root / "src/identity.json", lambda d: d.pop("shapes"))
        self.assertEqual(run("build", root, "--out", self.tmp / "dist")[0], 0)
        manifest = json.loads((self.tmp / "dist/manifest.json").read_text())
        assets = manifest["assets"]
        self.assertEqual(sorted(map(int, assets["logo-horizontal-color-on-light"]["png"])), [640, 1280, 2560])
        self.assertEqual(sorted(map(int, assets["symbol-white-on-brand-teal"]["png"])), [256, 512, 1024])
        self.assertEqual(sorted(map(int, assets["symbol-color-on-light"]["png"])), [64, 256, 512, 1024])
        self.assertEqual(manifest["files"]["logo/png/example-logo-horizontal-color-on-light-2560.png"]["width"], 2560)

    def test_manifest_follows_its_schema_offline(self):
        resources = []
        paths = [*(ROOT / "schemas").rglob("*.schema.json"), *(ROOT / "external").glob("*/schemas/*/*.json")]
        for path in paths:
            schema = json.loads(path.read_text())
            resources.append((schema["$id"], Resource.from_contents(schema)))
        schema = json.loads((ROOT / "schemas/v1/manifest.schema.json").read_text())
        validator = Draft202012Validator(schema, registry=Registry().with_resources(resources))
        self.assertEqual([e.message for e in validator.iter_errors(self.manifest)], [])
        self.assertEqual(oc_release.verify(self.dist), [])
        usage = self.manifest["usage"]
        self.assertEqual(usage["onLight"], "logo/svg/example-logo-horizontal-color-on-light.svg")
        self.assertEqual(usage["onDark"], "logo/svg/example-logo-horizontal-white-on-dark.svg")
        self.assertEqual(usage["print"], "logo/pdf/example-logo-horizontal-color-on-light.pdf")
        self.assertEqual(self.manifest["alt"]["social/example-og-1200.png"],
                         "The Example Co logo on a light background")
        self.assertEqual(self.manifest["fonts"][0]["redistribute"], False)

    def test_web_manifest_and_tokens(self):
        webmanifest = json.loads((self.dist / "app/web/site.webmanifest").read_text())
        self.assertEqual(webmanifest["short_name"], "Example")
        self.assertEqual({i["purpose"] for i in webmanifest["icons"]}, {"any", "maskable", "monochrome"})
        self.assertTrue(all((self.dist / "app/web" / i["src"]).is_file() for i in webmanifest["icons"]))
        css = (self.dist / "tokens/brand.css").read_text()
        self.assertIn("--ex-brand: #0f766e;", css)
        self.assertIn("@media (prefers-color-scheme: dark)", css)
        self.assertIn('[data-theme="dark"] {\n  --ex-background: #1c1917;', css)
        contrast = json.loads((self.dist / "tokens/contrast.json").read_text())
        self.assertEqual(sorted(contrast), ["dark", "light"])
        self.assertTrue(all(row["pass"] for rows in contrast.values() for row in rows))

    def test_the_build_is_deterministic_and_check_compares(self):
        again = self.tmp / "again"
        self.assertEqual(run("build", FIXTURES / "example-co", "--out", again)[0], 0)
        self.assertEqual(brand.compare_trees(self.dist, again), [])
        self.assertEqual(run("build", FIXTURES / "example-co", "--out", again, "--check")[0], 0)
        (again / "tokens/brand.css").write_text("changed\n")
        (again / "stray.txt").write_text("stray\n")
        code, out = run("build", FIXTURES / "example-co", "--out", again, "--check")
        self.assertEqual(code, 1)
        self.assertIn("tokens/brand.css: differs from the rebuild", out)
        self.assertIn("stray.txt: stray", out)

    def test_build_refuses_to_replace_a_folder_that_is_no_release(self):
        out = self.tmp / "notes"
        out.mkdir()
        (out / "keep.txt").write_text("keep\n")
        with self.assertRaises(SystemExit):
            run("build", FIXTURES / "example-co", "--out", out)
        self.assertTrue((out / "keep.txt").is_file())
        (out / "manifest.json").write_text('{"name": "example-co/other", "version": "1.0.0", "files": {}}\n')
        with self.assertRaisesRegex(SystemExit, "holds the release 'example-co/other'"):
            run("build", FIXTURES / "example-co", "--out", out)
        self.assertTrue((out / "keep.txt").is_file())
        (self.tmp / "file").write_text("keep\n")
        with self.assertRaisesRegex(SystemExit, "is not a folder"):
            run("build", FIXTURES / "example-co", "--out", self.tmp / "file")
        (self.tmp / "link").symlink_to(out)
        with self.assertRaisesRegex(SystemExit, "symbolic link"):
            run("build", FIXTURES / "example-co", "--out", self.tmp / "link")
        self.assertTrue((out / "keep.txt").is_file())

    def test_build_replaces_an_earlier_release_of_the_same_brand(self):
        out = self.tmp / "dist"
        shutil.copytree(self.dist, out)
        (out / "stale.txt").write_text("stale\n")
        self.assertEqual(run("build", FIXTURES / "example-co", "--out", out)[0], 0)
        self.assertFalse((out / "stale.txt").exists())
        self.assertEqual(brand.compare_trees(self.dist, out), [])

    def test_a_sub_brand_inherits_from_its_vendored_parent(self):
        root = self.fixture("example-pay")
        self.assertProblem(root, "parent external/brand-example: no vendored release")
        shutil.copytree(self.dist, root / "external/brand-example")
        self.assertEqual(self.problems(root), [])
        self.assertEqual(run("build", root, "--out", self.tmp / "dist")[0], 0)
        manifest = json.loads((self.tmp / "dist/manifest.json").read_text())
        self.assertEqual(manifest["brand"]["cssPrefix"], "exp")
        self.assertEqual(manifest["fonts"], self.manifest["fonts"])
        self.assertIn("logo/svg/example-pay-logo-horizontal-color-on-light.svg", manifest["files"])
        css = (self.tmp / "dist/tokens/brand.css").read_text()
        self.assertIn("--exp-palette-teal: #0f766e;", css)
        self.assertIn("--exp-brand-text: #99f6e4;", css)
        edit_json(root / "src/identity.json", lambda d: d["parent"].update(version="2.0.0"))
        self.assertProblem(root, "is version 1.0.0, the identity file pins 2.0.0")
        (root / "external/brand-example/RIGHTS.md").write_text("changed\n")
        self.assertProblem(root, "RIGHTS.md: content differs from the manifest")

    def vendored_child(self):
        root = self.fixture("example-pay")
        shutil.copytree(self.dist, root / "external/brand-example")
        return root

    def test_a_sub_brand_token_replaces_the_parent_token_whole(self):
        root = self.vendored_child()
        teal = {"$type": "color", "$value": {"colorSpace": "srgb", "components": [0.051, 0.478, 0.443]}}
        edit_json(root / "src/tokens.json", lambda d: d["color"]["palette"].update(teal=teal))
        self.assertEqual(self.problems(root), [])
        self.assertEqual(run("build", root, "--out", self.tmp / "dist")[0], 0)
        tokens = json.loads((self.tmp / "dist/tokens/tokens.json").read_text())
        self.assertEqual(tokens["color"]["palette"]["teal"], teal, "no parent hex or CMYK may leak in")
        self.assertIn("paper", tokens["color"]["palette"])
        self.assertIn("--exp-palette-teal: #0d7a71;", (self.tmp / "dist/tokens/brand.css").read_text())

    def test_endorsed_and_co_brands_inherit_only_fonts_or_nothing(self):
        root = self.vendored_child()
        shutil.copy(FIXTURES / "example-co/src/tokens.json", root / "src/tokens.json")
        for relation, fonts in (("endorsed", self.manifest["fonts"]), ("co-brand", [])):
            with self.subTest(relation):
                edit_json(root / "src/identity.json", lambda d: d["parent"].update(relation=relation))
                loaded, problems = brand.check(root)
                self.assertEqual(problems, [])
                self.assertFalse(loaded["tokens_merged"])
                self.assertEqual(loaded["fonts"], fonts)

    def test_a_child_keeps_its_own_slug_and_prefix(self):
        root = self.vendored_child()
        for field, value in (("cssPrefix", "ex"), ("slug", "example")):
            with self.subTest(field):
                edit_json(root / "src/identity.json", lambda d: d.update({field: value}))
                self.assertProblem(root, "a child brand keeps its own slug and cssPrefix")
                edit_json(root / "src/identity.json", lambda d: d.update(cssPrefix="exp", slug="example-pay"))

    def test_a_broken_parent_manifest_is_a_problem_not_a_crash(self):
        root = self.vendored_child()
        manifest = root / "external/brand-example/manifest.json"
        manifest.write_text("{")
        self.assertProblem(root, "no readable manifest.json")
        manifest.write_text('{"name": "example-co/brand", "version": "1.0.0", "files": {}}\n')
        self.assertProblem(root, "manifest.json: (root): 'brand' is a required property")


class BaseReleaseTest(unittest.TestCase):
    def test_the_vendored_pipeline_runs_and_stays_intact(self):
        dist = ROOT / "dist"
        result = subprocess.run([sys.executable, dist / "tools/brand.py", "check", FIXTURES / "example-co"],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(oc_release.verify(dist), [])
        self.assertEqual(json.loads((dist / "manifest.json").read_text())["executable"], ["tools/brand.py"])

    def test_the_release_validates_brand_manifests_offline(self):
        dist = ROOT / "dist"
        shipped = json.loads((dist / "schemas/handbook-base/v1/manifest.schema.json").read_text())
        vendored = json.loads((ROOT / "external/handbook-base/schemas/v1/manifest.schema.json").read_text())
        self.assertEqual(shipped, vendored)
        self.assertEqual(shipped["$id"], "https://openconventions.github.io/handbook-base/schemas/v1/manifest.schema.json")
        with tempfile.TemporaryDirectory() as tmp:  # the build validates the manifest it writes
            result = subprocess.run(
                [sys.executable, dist / "tools/brand.py", "build", FIXTURES / "example-co", "--out", Path(tmp) / "d"],
                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
