"""Tests of tools/brand.py with the fictional fixture brands in tests/fixtures/."""

import contextlib
import hashlib
import importlib.machinery
import importlib.util
import io
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import tomllib
import unittest
import zipfile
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

# The findings format of Open Conventions, vendored from common and resolved offline.
FINDINGS = Draft202012Validator(
    json.loads((ROOT / "external/common/schemas/v1/findings.schema.json").read_text()),
    registry=brand.registry())


def png_size(data):
    return struct.unpack(">II", data[16:24])


def edit_json(path, change):
    data = json.loads(path.read_text(encoding="utf-8"))
    change(data)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def run_json(*argv):
    code, out = run(*argv, "--json")
    result = json.loads(out)
    FINDINGS.validate(result)
    return code, result


def run(*argv):
    """The exit code and the output: stdout with --json, else the findings (stderr) followed by the
    summary (stdout)."""
    code, out, err = run_streams(*argv)
    return code, out if "--json" in argv else err + out


def run_streams(*argv):
    with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
        code = brand.main([str(a) for a in argv])
    return code, out.getvalue(), err.getvalue()


class Case(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def fixture(self, name="example-co"):
        return Path(shutil.copytree(FIXTURES / name, self.tmp / name))

    def problems(self, root):
        problems = brand.check(root)[1]
        for problem in problems:  # every error an adopter can fix says how
            self.assertTrue(getattr(problem, "hint", None), f"no hint: {problem}")
        return problems

    def assertProblem(self, root, text):
        problems = self.problems(root)
        self.assertTrue(any(text in p for p in problems), f"{text!r} not in {problems}")

    def with_font(self, root):
        """Adds a shipped font to the fixture; returns its file and its licence text."""
        font, text = root / "src/fonts/woff2/example-serif.woff2", root / "src/fonts/OFL-1.1.txt"
        font.parent.mkdir(parents=True)
        font.write_bytes(b"wOF2 not a real font")
        text.write_text("Licence text\n")
        edit_json(root / "src/identity.json", lambda d: d["fonts"].append({
            "family": "Example Serif", "style": "normal", "file": "fonts/woff2/example-serif.woff2",
            "source": "https://example.com/fonts/example-serif", "sha256": hashlib.sha256(font.read_bytes()).hexdigest(),
            "licence": "OFL-1.1", "copyright": "2026 Example Type Foundry"}))
        self.assertEqual(self.problems(root), [])
        return font, text

    def assertReuseCompliant(self, folder):
        """reuse lint of the folder on its own, where the REUSE tool is installed (dev shell)."""
        if shutil.which("reuse"):
            result = subprocess.run(["reuse", "--root", folder, "lint"], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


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
            "contains a <script>": ("</svg>", "<script>alert(1)</script></svg>"),
            "event attribute onload": ('role="img"', 'role="img" onload="alert(1)"'),
            "references 'https://example.com/a.png'": (
                "</svg>", '<image href="https://example.com/a.png" width="1" height="1"/></svg>'),
            "references 'https://example.com/f.svg#g'": (
                'fill="#0f766e"', 'fill="url(https://example.com/f.svg#g)"'),
        }
        self.assertSvgProblems(cases.items())

    def test_the_build_adds_a_missing_title_and_role(self):
        root = self.fixture()
        svg = root / "src/logo/symbol.svg"
        svg.write_text(svg.read_text().replace("<title>Example Co</title>", "").replace(' role="img"', ""))
        loaded, problems = brand.check(root)
        self.assertEqual(problems, [])
        self.assertIn('src/logo/symbol.svg: has no <title> or no role="img"', loaded["notes"])
        self.assertEqual([n.level for n in loaded["notes"] if n.where == "src/logo/symbol.svg"], ["warning"])
        shipped = brand.sanitise_svg(svg.read_bytes(), title="Example Co").decode()
        self.assertIn('role="img"', shipped)
        self.assertEqual(shipped.count("<title>Example Co</title>"), 1, shipped)
        self.assertIn('"><title>Example Co</title>', shipped)  # the first child of <svg>
        # A source with its own title keeps it.
        kept = brand.sanitise_svg(f'<svg xmlns="{SVG_NS}"><title>Own</title></svg>'.encode(), title="Brand").decode()
        self.assertEqual(kept, f'<svg xmlns="{SVG_NS}" role="img"><title>Own</title></svg>\n')
        # An untitled SVG of a collection gets no title and no role: it may be decoration.
        icon = brand.sanitise_svg(f'<svg xmlns="{SVG_NS}"><path d="M0 0h1"/></svg>'.encode()).decode()
        self.assertEqual(icon, f'<svg xmlns="{SVG_NS}"><path d="M0 0h1"/></svg>\n')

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

    def test_removing_a_tag_builds_nothing_forbidden(self):
        tag, end, fill = "SPDX-" + "X:", "</svg>", 'fill="#0f766e"'
        self.assertSvgProblems([
            ("<set> animates href", (
                end, f'<a href="#a"><set attributeName="hr{tag}ef" to="javascript:alert(1)"/></a></svg>')),
            ("references 'https://example.com/f.svg#g'", (fill, f'fill="u{tag}rl(https://example.com/f.svg#g)"')),
            ("imports an external style sheet", (
                end, f'<style>@{tag}import "https://example.com/a.css";</style></svg>')),
        ])
        root = self.fixture()  # a tag that hides nothing is removed, as before
        svg = root / "src/logo/symbol.svg"
        svg.write_text(svg.read_text().replace(fill, f'{fill} class="a{tag}b"', 1))
        self.assertEqual(self.problems(root), [])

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

    def test_own_roles_carry_their_contrast_pair(self):
        rule = "io.github.openconventions.contrast"

        def own(value, **pair):
            return {"$value": value, "$extensions": {rule: pair}}

        def roles(change):
            shutil.rmtree(self.tmp / "example-co", ignore_errors=True)
            root = self.fixture()
            edit_json(root / "src/tokens.json", lambda d: change(d["color"]["role"]))
            return root

        # An own role against another own role, in every context; the fixture has x-link.
        root = roles(lambda r: [r[c].update({"x-highlight": {"$value": "{color.palette.mint}"} | own(
            "{color.palette.mint}", against="background", minimum=1),
            "x-on-highlight": own("{color.palette.ink}", against="x-highlight", minimum=7)}) for c in r])
        self.assertEqual(self.problems(root), [])
        loaded = brand.check(root)[0]
        report = brand.contrast_report(loaded["contexts"], loaded["pairs"])
        self.assertIn({"foreground": "x-on-highlight", "background": "x-highlight", "ratio": 11.82,
                       "minimum": 7, "pass": True}, report["light"])
        css = brand.brand_css(loaded["identity"], loaded["palette"], loaded["contexts"])
        self.assertIn("  --ex-x-on-highlight: #1c1917;", css)
        # An own role without a pair is not checked, a warning; half a pair is an error.
        root = roles(lambda r: [r[c]["x-link"].pop("$extensions") for c in r])
        loaded, problems = brand.check(root)
        self.assertEqual(problems, [])
        self.assertIn("src/tokens.json: color.role.light.x-link declares no contrast pair; it is not checked",
                      loaded["notes"])
        self.assertEqual({n.level for n in loaded["notes"] if "declares no contrast pair" in n}, {"warning"})
        cases = {
            "color.role.dark.x-link: an own role needs its contrast pair": lambda r: r["dark"]["x-link"].update(
                own("{color.palette.mint}", against="background")),
            "color.role.light.x-link: against 'x-nothing' is neither the background nor another role":
                lambda r: r["light"].update({"x-link": own("{color.palette.teal}", against="x-nothing", minimum=3)}),
            "color.role.light.x-link: against 'x-link' is neither": lambda r: r["light"].update(
                {"x-link": own("{color.palette.teal}", against="x-link", minimum=3)}),
            "contrast: light: x-link on background is 1.41:1, needs 4.5:1": lambda r: r["light"].update(
                {"x-link": own("{color.palette.mint}", against="background", minimum=4.5)}),
            "contrast: dark: x-link on brand is 1.0:1, needs 3:1": lambda r: r["dark"].update(
                {"x-link": own("{color.palette.teal}", against="brand", minimum=3)}),
            "color.role.dark.x-extra is missing; a role of one context is in every context": lambda r: r["light"].update(
                {"x-extra": own("{color.palette.ink}", against="background", minimum=4.5)}),
            "color.role.light.surface is not a brand role": lambda r: r["light"].update(surface={"$value": "{color.palette.paper}"}),
            "color.role.light.X-link is not a brand role": lambda r: r["light"].update({"X-link": r["light"]["x-link"]}),
        }
        for message, change in cases.items():
            with self.subTest(message):
                self.assertProblem(roles(change), message)

    def test_focus_is_checked_against_what_it_touches(self):
        def tokens(change):
            shutil.rmtree(self.tmp / "example-co", ignore_errors=True)
            root = self.fixture()
            edit_json(root / "src/tokens.json", lambda d: change(d["color"]["role"]))
            return root

        # focus needs 3:1 against the background only; focus-on-brand covers the brand fill.
        root = tokens(lambda r: r["light"]["focus"].update({"$value": "{color.palette.teal}"}))
        self.assertEqual(self.problems(root), [])
        self.assertProblem(tokens(lambda r: r["light"]["focus"].update({"$value": "{color.palette.mint}"})),
                           "contrast: light: focus on background is 1.41:1, needs 3.0:1")
        self.assertProblem(tokens(lambda r: r["light"]["focus-on-brand"].update({"$value": "{color.palette.teal}"})),
                           "contrast: light: focus-on-brand on brand is 1.0:1, needs 3.0:1")
        self.assertProblem(tokens(lambda r: r["dark"].pop("focus-on-brand")),
                           "color.role.dark.focus-on-brand is missing; a role of one context is in every context")
        root = tokens(lambda r: [r[c].pop("focus-on-brand") for c in r])
        loaded, problems = brand.check(root)
        self.assertEqual(problems, [])
        warning = [n for n in loaded["notes"] if "focus-on-brand" in n]
        self.assertEqual([(n.level, n.where) for n in warning], [("warning", "src/tokens.json")], loaded["notes"])
        self.assertIn("no focus-on-brand: focus shown on the brand fill is not checked", warning[0])
        self.assertEqual(self.problems(FIXTURES / "example-co"), [])
        self.assertFalse(any("focus-on-brand" in n for n in brand.check(FIXTURES / "example-co")[0]["notes"]))

    def test_a_brand_may_only_raise_contrast_minima(self):
        rule = "io.github.openconventions.contrast"

        def minimum(role, value, ctx="light"):
            shutil.rmtree(self.tmp / "example-co", ignore_errors=True)
            root = self.fixture()
            edit_json(root / "src/tokens.json", lambda d: d["color"]["role"][ctx][role].update(
                {"$extensions": {rule: value}}))
            return root

        loaded = brand.check(FIXTURES / "example-co")[0]  # the fixture asks 7:1 of light text
        report = brand.contrast_report(loaded["contexts"], loaded["pairs"])
        self.assertEqual(report["light"][0]["minimum"], 7)
        self.assertEqual(report["dark"][0]["minimum"], 4.5)
        cases = [
            ("contrast: light: text on background is 16.72:1, needs 20:1", ("text", {"minimum": 20})),
            ("contrast: dark: on-brand on brand is 5.23:1, needs 7:1", ("on-brand", {"minimum": 7}, "dark")),
            ("color.role.light.text: the minimum 3 is below 4.5; a brand may only raise it", ("text", {"minimum": 3})),
            ("color.role.light.focus: the pair of focus is fixed (focus on background)",
             ("focus", {"against": "brand", "minimum": 3})),
            ("color.role.light.brand: brand has no contrast pair of its own", ("brand", {"minimum": 3})),
            ("color.role.light.text: the contrast minimum must be a number from 1 to 21", ("text", {"minimum": "7"})),
            ("color.role.light.text: the contrast minimum must be a number from 1 to 21", ("text", {"minimum": 22})),
            ("color.role.light.text: io.github.openconventions.contrast has the unknown field 'level'",
             ("text", {"level": "AAA"})),
            ("color.role.light.text: io.github.openconventions.contrast must be an object", ("text", 7)),
        ]
        for message, args in cases:
            with self.subTest(message):
                self.assertProblem(minimum(*args), message)

    def test_a_nested_palette(self):
        root = self.fixture()

        def change(d):
            d["color"]["palette"]["neutral"] = {
                "100": {"$value": {"colorSpace": "srgb", "components": [0.9, 0.9, 0.9]}},
                "50": {"$value": {"colorSpace": "srgb", "components": [1, 1, 1]}},
                "900": {"$value": {"colorSpace": "srgb", "components": [0.1, 0.1, 0.1]},
                        "$extensions": {"io.github.openconventions.medium": {"ral": "9005"}}},
            }
            d["color"]["context"]["light"]["background"]["$value"] = "{color.palette.neutral.50}"

        edit_json(root / "src/tokens.json", change)
        edit_json(root / "src/identity.json", lambda d: d["assets"][3].update(surface="brand-neutral-900"))
        self.assertEqual(self.problems(root), [])
        loaded = brand.check(root)[0]
        self.assertEqual(list(loaded["palette"])[2:5], ["neutral.50", "neutral.100", "neutral.900"])
        css = brand.brand_css(loaded["identity"], loaded["palette"], loaded["contexts"])
        self.assertIn("  --ex-palette-neutral-50: #ffffff;", css)
        self.assertIn("  --ex-background: #ffffff;", css)
        edit_json(root / "src/identity.json", lambda d: d["assets"][3].update(surface="brand-neutral"))
        self.assertProblem(root, "surface 'brand-neutral' names no colour of color.palette")
        edit_json(root / "src/tokens.json", lambda d: d["color"]["palette"].update(
            {"neutral-100": d["color"]["palette"]["teal"], "Grey": {"x": d["color"]["palette"]["teal"]}}))
        self.assertProblem(root, "color.palette.neutral.100 and color.palette.neutral-100 both give the name neutral-100".replace(
            "neutral.100 and color.palette.neutral-100", "neutral-100 and color.palette.neutral.100"))
        self.assertProblem(root, "color.palette.Grey: names are lower-case ASCII with hyphens")
        edit_json(root / "src/tokens.json", lambda d: d["color"]["palette"].update({"empty": {}}))
        self.assertProblem(root, "color.palette.empty is not a token")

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
        self.assertProblem(root, "fonts/1: 'copyright' is a required property")
        entry["copyright"] = "2026 Example Type Foundry"
        edit_json(root / "src/identity.json", lambda d: d["fonts"].__setitem__(1, entry))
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
        self.assertEqual((self.tmp / "dist/LICENSES/OFL-1.1.txt").read_text(), "Licence text\n")
        reuse = tomllib.loads((self.tmp / "dist/REUSE.toml").read_text())
        self.assertEqual(reuse["annotations"][-1], {
            "path": ["fonts/woff2/example-serif.woff2", "fonts/OFL-1.1.txt"],
            "SPDX-FileCopyrightText": "2026 Example Type Foundry",
            "SPDX-License-Identifier": "OFL-1.1"})
        self.assertReuseCompliant(self.tmp / "dist")
        for licence in ("../../x", "OFL-1.1 OR MIT"):
            edit_json(root / "src/identity.json", lambda d: d["fonts"][1].update(licence=licence))
            self.assertProblem(root, "fonts/1/licence")

    def test_font_files_are_fonts_and_listed(self):
        root = self.fixture()
        font, _ = self.with_font(root)
        for name in ("a.otf", "a.woff", "a.TTF"):
            (font.parent / name).write_bytes(b"x")
        loaded, problems = brand.check(root)
        self.assertEqual(problems, [])
        for name in ("a.otf", "a.woff", "a.TTF"):
            self.assertIn(f"fonts: fonts/woff2/{name} is not listed in the identity file and not shipped", loaded["notes"])
        for data in (b"version https://git-lfs.github.com/spec/v1\n", b"<!doctype html>", b""):
            font.write_bytes(data)
            edit_json(root / "src/identity.json", lambda d: d["fonts"][1].update(sha256=hashlib.sha256(data).hexdigest()))
            self.assertProblem(root, "fonts/woff2/example-serif.woff2 is no woff2 file")
        edit_json(root / "src/identity.json", lambda d: d["fonts"][1].update(source="no uri at all"))
        self.assertProblem(root, "fonts/1/source: 'no uri at all' does not match")

    def test_two_fonts_of_one_licence_keep_their_own_texts(self):
        root = self.fixture()
        entries = []
        for name in ("example-serif-normal", "example-mono-normal"):
            font = root / f"src/fonts/woff2/{name}.woff2"
            font.parent.mkdir(parents=True, exist_ok=True)
            font.write_bytes(f"wOF2 {name}".encode())
            entries.append({
                "family": name.rsplit("-", 1)[0].replace("-", " ").title(), "style": "normal",
                "file": f"fonts/woff2/{name}.woff2", "source": "https://example.com/fonts",
                "sha256": hashlib.sha256(font.read_bytes()).hexdigest(), "licence": "OFL-1.1",
                "copyright": "2026 Example Type Foundry"})
        entries[1]["licenceText"] = "fonts/ofl-example-mono.txt"
        (root / "src/fonts/OFL-1.1.txt").write_text("Copyright 2026 Example Serif authors\nLicence text\n")
        (root / "src/fonts/ofl-example-mono.txt").write_text("Copyright 2026 Example Mono authors\nLicence text\n")
        (root / "src/fonts/woff2/stray.woff2").write_bytes(b"wOF2 stray")
        edit_json(root / "src/identity.json", lambda d: d["fonts"].extend(entries))
        loaded, problems = brand.check(root)
        self.assertEqual(problems, [])
        self.assertIn("fonts: fonts/woff2/stray.woff2 is not listed in the identity file and not shipped",
                      loaded["notes"])  # a warning
        differing = [n for n in loaded["notes"] if "have different texts of OFL-1.1" in n]
        self.assertEqual([n.level for n in differing], ["warning"])  # no general text yet
        (root / "src/fonts/woff2/stray.woff2").unlink()
        (root / "LICENSES/OFL-1.1.txt").write_text("Licence text\n")
        self.assertFalse([n for n in brand.check(root)[0]["notes"] if "have different texts" in n])
        out = self.tmp / "dist"
        self.assertEqual(run("build", root, "--out", out)[0], 0)
        self.assertIn("Example Mono", (out / "fonts/ofl-example-mono.txt").read_text())
        self.assertIn("Example Serif", (out / "fonts/OFL-1.1.txt").read_text())
        self.assertEqual((out / "LICENSES/OFL-1.1.txt").read_text(), "Licence text\n")  # names no single holder
        manifest = json.loads((out / "manifest.json").read_text())
        self.assertEqual(manifest["fonts"][2]["licenceText"], "fonts/ofl-example-mono.txt")
        self.assertIn('"fonts/ofl-example-mono.txt"', (out / "REUSE.toml").read_text())
        self.assertReuseCompliant(out)
        edit_json(root / "src/identity.json", lambda d: d["fonts"][2].update(licenceText="fonts/missing.txt"))
        self.assertProblem(root, "the licence text fonts/missing.txt is missing")

    def test_the_web_app_manifest_takes_its_own_colours(self):
        root = self.fixture()
        edit_json(root / "src/identity.json", lambda d: d["web"].update(
            themeColor="{color.palette.paper}", backgroundColor="{color.palette.ink}"))
        self.assertEqual(self.problems(root), [])
        out = self.tmp / "dist"
        self.assertEqual(run("build", root, "--out", out)[0], 0)
        webmanifest = json.loads((out / "app/web/site.webmanifest").read_text())
        self.assertEqual((webmanifest["theme_color"], webmanifest["background_color"]), ("#fafaf7", "#1c1917"))
        edit_json(root / "src/identity.json", lambda d: d["web"].update(themeColor="{color.palette.plum}"))
        self.assertProblem(root, "web.themeColor: {color.palette.plum} names no colour of color.palette")
        edit_json(root / "src/identity.json", lambda d: d["web"].update(themeColor="#ffffff"))
        self.assertProblem(root, "web/themeColor")

    def test_token_groups_of_the_design_system_are_warnings(self):
        root = self.fixture()
        edit_json(root / "src/tokens.json", lambda d: d.update(space={"1": {"$type": "dimension", "$value": {
            "value": 4, "unit": "px"}}}) or d["color"].update(status={"$type": "color"}))
        loaded, problems = brand.check(root)
        self.assertEqual(problems, [])
        for group in ("space", "color.status"):
            self.assertIn(f"src/tokens.json: {group} is no group of a brand; it ships in tokens/tokens.json as it is",
                          loaded["notes"])

    def test_office_fonts_and_subsets(self):
        root = self.fixture()
        faces = []
        for file, extra in (("woff2/example-serif-latin.woff2", {"unicodeRange": "U+0000-00FF, U+0131"}),
                            ("woff2/example-serif-greek.woff2", {"unicodeRange": "U+0370-03FF"}),
                            ("ttf/example-serif.ttf", {})):
            path = root / "src/fonts" / file
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes((b"wOF2 " if file.endswith(".woff2") else b"\x00\x01\x00\x00") + file.encode())
            faces.append({"family": "Example Serif", "style": "normal", "file": f"fonts/{file}", "licence": "OFL-1.1",
                          "source": "https://example.com/fonts", "copyright": "2026 Example Type Foundry",
                          "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), **extra})
        (root / "src/fonts/OFL-1.1.txt").write_text("Licence text\n")
        edit_json(root / "src/identity.json", lambda d: d.update(fonts=[*faces, {**faces[2]}]))
        # The browser takes what one file lacks from the other, so several files of one face are fine.
        self.assertEqual([n for n in brand.check(root)[0]["notes"] if n.where == "fonts"], [])
        faces[2]["web"] = False
        edit_json(root / "src/identity.json", lambda d: d.update(fonts=faces))
        loaded, problems = brand.check(root)
        self.assertEqual((problems, [n for n in loaded["notes"] if n.where == "fonts"]), ([], []))
        out = self.tmp / "dist"
        self.assertEqual(run("build", root, "--out", out)[0], 0)
        css = (out / "fonts/fonts.css").read_text()
        self.assertEqual(css.count("@font-face"), 2)
        self.assertIn("  unicode-range: U+0000-00FF, U+0131;\n}", css)
        self.assertNotIn("ttf", css)
        self.assertTrue((out / "fonts/ttf/example-serif.ttf").is_file())
        manifest = json.loads((out / "manifest.json").read_text())
        self.assertEqual((manifest["fonts"][0]["unicodeRange"], manifest["fonts"][2]["web"]), ("U+0000-00FF, U+0131", False))
        edit_json(root / "src/identity.json", lambda d: d.update(fonts=[faces[2]]))  # only for office programs
        (root / "src/fonts/woff2").rename(root / "woff2")
        self.assertEqual(run("build", root, "--out", self.tmp / "office")[0], 0)
        self.assertFalse((self.tmp / "office/fonts/fonts.css").exists())
        self.assertNotIn("fonts.css", (self.tmp / "office/preview/index.html").read_text())
        for wrong in ("U+0000;} body{}", "latin", ""):
            edit_json(root / "src/identity.json", lambda d: d["fonts"][0].update(unicodeRange=wrong))
            self.assertProblem(root, "fonts/0/unicodeRange")

    def test_the_minimum_width_is_optional(self):
        root = self.fixture()
        edit_json(root / "src/identity.json", lambda d: d["assets"][0].pop("minWidth")
                  and d["assets"][1].update(minWidth={"mm": 25}))
        self.assertEqual(self.problems(root), [])
        out = self.tmp / "dist"
        self.assertEqual(run("build", root, "--out", out)[0], 0)
        assets = list(json.loads((out / "manifest.json").read_text())["assets"].values())
        self.assertEqual(["minWidth" in asset for asset in assets[:3]], [False, False, True])
        self.assertIn("minimum width", (out / "preview/index.html").read_text())
        edit_json(root / "src/identity.json", lambda d: d["assets"][1].update(minWidth={}))
        self.assertProblem(root, "assets/1/minWidth")

    def test_the_colours_of_an_artwork_fit_its_treatment(self):
        def problem(body, treatment):
            return brand.treatment_problem(f'<svg xmlns="{brand.SVG_NS}">{body}</svg>'.encode(), treatment)

        white = '<path fill="#FFF"/><path style="stroke: white; fill:rgb(100%, 100%, 100%)"/><path fill="none"/>'
        cut = '<mask id="m"><path fill="black"/></mask><path fill="url(#g)" color="currentColor"/>'
        self.assertIsNone(problem(white + cut, "white"))
        self.assertEqual(problem(white + '<path fill="#E11D48"/>', "white"), "has the treatment white, but uses #e11d48")
        self.assertIn("uses tomato", problem("<style>.a{opacity:1;fill:tomato !important}</style>", "black"))
        self.assertIsNone(problem('<path fill="#000"/><path stroke="rgba(0,0,0,.5)"/>', "black"))
        self.assertIsNone(problem('<path fill="#1f2328"/><path stroke="#1F2328FF"/>', "mono"))
        self.assertIn("#1f2328, #e11d48", problem('<path fill="#1f2328"/><path stroke="#e11d48"/>', "mono"))
        self.assertIsNone(problem('<path fill="#777"/><path fill="lightgray"/><stop stop-color="black"/>', "grayscale"))
        self.assertIn("slategray", problem('<path fill="slategray"/><path fill="#777"/>', "grayscale"))
        self.assertIsNone(problem('<path fill="#e11d48"/><path fill="#00f"/>', "color"))
        self.assertIsNone(problem('<path fill="#e11d48"/>', "x-neon"))
        for unclear in ("rgb(1.2.3,0,0)", "rgb(1.2.3 0 0)", "rgb(0,0,0.0.1)", "hsl(0 0% 100%)", "initial", "unset", "context-fill",
                        "color(display-p3 1 1 1)", "#12", "rgb(var(--a))", ""):
            self.assertIsNone(problem(f'<path fill="{unclear}" style="fill:{unclear}"/>', "white"), unclear)
        self.assertIsNone(problem("<style>/* once fill:red; */.a{fill:#fff/* stroke:red */}</style>", "white"))
        self.assertIn("#ff0000", problem('<path fill="rgb(255 0 0 / 50%)"/>', "white"))
        root = self.fixture()
        source = root / "src/logo/horizontal.svg"
        source.write_text(source.read_text().replace("</svg>", '<path d="M0 0h1v1z" fill="#e11d48"/></svg>'))
        edit_json(root / "src/identity.json", lambda d: d["assets"][0].update(treatment="mono"))
        loaded, problems = brand.check(root)
        self.assertEqual(problems, [])  # advice: the brand still builds
        [found] = [n for n in loaded["notes"] if "has the treatment mono" in n]
        self.assertEqual((found.level, found.where), ("warning", "src/logo/horizontal.svg"))

    def test_a_shape_without_a_fill_is_black(self):
        def problem(body, treatment="white", root=""):
            return brand.treatment_problem(f'<svg xmlns="{SVG_NS}" {XLINK} {root}>{body}</svg>'.encode(), treatment)

        shape, black = '<path d="M0 0h9v9z"/>', "has the treatment white, but uses #000000 (a shape without a fill is black)"
        for body in (
                shape, '<rect width="9" height="9"/>', '<circle r="4"/>', f'<g fill="inherit">{shape}</g>',
                f'<g stroke="#fff">{shape}</g>', f'<defs><g id="a">{shape}</g></defs><use xlink:href="#a"/>',
                f'<symbol id="a">{shape}</symbol><use href="#a"/>',
                f'<style>.b{{fill:#fff}} .a{{fill-rule:evenodd}}</style><g class="a">{shape}</g>',
                f'<defs><pattern id="p">{shape}</pattern></defs><path d="M0 0h9" fill="url(#p)"/>',
                # no value and the initial one are black as well
                '<path d="M0 0h9v9z" fill=""/>', '<g fill="#fff"><path d="M0 0h9v9z" fill="initial"/></g>',
                f'<g style="display:inline" display="none">{shape}</g>', f'<g opacity="0.5">{shape}</g>',
                '<path d="M0 0L9 0 9 9"/>', '<path d="M1 1h9M0 0q9 9 9 0"/>'):
            with self.subTest(body):
                self.assertEqual(problem(body), black)
        for body in (
                f'<g fill="#fff">{shape}</g>', f'<g style="fill: white">{shape}</g>', '<path/>', '<line x2="9" stroke="#fff"/>',
                f"<defs>{shape}</defs>", f'<mask id="m">{shape}</mask>', f'<clipPath id="m">{shape}</clipPath>',
                f'<defs><g id="a">{shape}</g></defs><use href="#a" fill="#fff"/>',
                f"<style>path{{fill:#fff}}</style>{shape}", f'<style>rect, .a.b {{ fill: #fff }}</style><g class="b a">{shape}</g>',
                f'<style>#a{{fill:#fff}}</style><g id="a">{shape}</g>', f"<style>*{{fill:#fff}}</style>{shape}",
                f'<g fill="#fff"><g fill="">{shape}</g></g>',
                # what is hidden, such as a layer that an editor hides, and what has no area
                f'<g style="display:none">{shape}</g>', f'<g display="none"><g>{shape}</g></g>', f'<g opacity="0">{shape}</g>',
                f'<g style="fill-opacity: .0">{shape}</g>', f"<style>.h{{display:none}}</style><g class='h'>{shape}</g>",
                '<path d="M5 12h14M12 5v14" stroke="#fff"/>', '<circle r="0"/>', '<rect width="9" height="0.0px"/>',
                '<g id="a"><use href="#b"/></g><g id="b"><use href="#a"/></g>'):  # each other, without an end
            with self.subTest(body):
                self.assertIsNone(problem(body))
        self.assertIsNone(problem(shape, root='fill="#fff"'))
        # A style sheet this does not fully read makes it unclear, which the warning says.
        for css in ("g > path{fill:#fff}", "@media screen{path{fill:#fff}}", "path:not(.a){fill:#fff}"):
            with self.subTest(css):
                self.assertIn("it is unclear whether its <style> gives every shape a fill", problem(f"<style>{css}</style>{shape}"))
                self.assertIsNone(problem(f'<style>{css}</style><g fill="#fff">{shape}</g>'))
                self.assertIsNone(problem(f"<style>{css}</style>{shape}", "color"))
        self.assertIsNone(problem(shape, "black"))
        self.assertIsNone(problem(shape, "mono"))
        self.assertIsNone(problem(shape, "grayscale"))
        self.assertIn("uses #000000, #e11d48", problem(f'{shape}<path d="M0 0h9" fill="#e11d48"/>', "mono"))
        root = self.fixture()  # a logo that is black on the dark pages it is made for
        (root / "src/logo/horizontal-white.svg").write_text(
            f'<svg xmlns="{SVG_NS}" viewBox="0 0 200 50" role="img"><title>X</title><rect width="200" height="50"/></svg>')
        [found] = [n for n in brand.check(root)[0]["notes"] if "without a fill" in n]
        self.assertEqual((found.level, found.where), ("warning", "src/logo/horizontal-white.svg"))
        self.assertIn("a fill on every shape", found.hint)

    def test_aspect_ratios_are_finite_and_fit_the_size(self):
        root = self.fixture()
        svg = root / "src/logo/symbol.svg"
        text = svg.read_text()
        for box in ("0 0 1e400 64", "0 0 64 1e-400", "0 0 nan 64", "0 0 1e200 1e-200"):
            with self.subTest(box):
                svg.write_text(text.replace('viewBox="0 0 64 64"', f'viewBox="{box}"'))
                self.assertProblem(root, "src/logo/symbol.svg: has no usable viewBox")
        for size, level in (('width="64" height="16"', ["warning"]), ('width="6.4cm" height="6.4cm"', []),
                            ('width="100%" height="50%"', []), ('width="64"', []), ('width="64" height="0"', [])):
            with self.subTest(size):
                svg.write_text(re.sub(r'width="64" height="64"', size, text, count=1))
                loaded, problems = brand.check(root)
                self.assertEqual(problems, [])
                self.assertEqual([n.level for n in loaded["notes"] if "has width and height of the aspect ratio 4, but" in n], level)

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
        (root / "profiles").rename(root / "design/brand/profiles")
        identity = root / "design/brand/identity.json"
        identity.write_text(identity.read_text().replace('"src/', '"design/brand/'))
        # One version source: design/VERSION, shared with the product's design system.
        self.assertProblem(root, "design/VERSION: missing or not a semantic version")
        (root / "VERSION").rename(root / "design/VERSION")
        self.assertEqual(self.problems(root), [])
        (root / "VERSION").write_text("9.9.9\n")  # the product's own version is not the brand's
        # The changelog lies next to the version source; the product's own is not the brand's.
        code, result = run_json("build", root, "--out", self.tmp / "dist/brand")
        self.assertEqual(code, 1)
        self.assertIn({"level": "error", "where": "design/CHANGELOG.md", "message": "is missing"},
                      [{k: f[k] for k in ("level", "where", "message")} for f in result["findings"]])
        (root / "CHANGELOG.md").rename(root / "design/CHANGELOG.md")
        self.assertEqual(run("build", root, "--out", self.tmp / "dist/brand")[0], 0)
        manifest = json.loads((self.tmp / "dist/brand/manifest.json").read_text())
        self.assertEqual(manifest["version"], "1.0.0")
        self.assertIn("social/example-avatar-400.png", manifest["files"])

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

    def test_the_recommended_variants_are_notes(self):
        root = self.fixture()
        identity = root / "src/identity.json"
        edit_json(identity, lambda d: d["assets"].pop(6))  # the black symbol
        loaded, problems = brand.check(root)
        self.assertEqual(problems, [])
        self.assertEqual(loaded["notes"], ["assets: recommended variants the brand does not have: symbol-black"])
        edit_json(identity, lambda d: d.update(deviations={"symbol-black": "Printed in colour only."}))
        loaded, problems = brand.check(root)
        self.assertEqual(problems, [])
        self.assertEqual(loaded["notes"], ["deviations.symbol-black: Printed in colour only."])
        code, out = run("check", root)
        self.assertEqual(code, 0, out)
        self.assertIn("note: deviations.symbol-black: Printed in colour only.", out)
        # A deviation for a variant the brand has is stale, a warning; one for a kind covers its
        # treatments.
        edit_json(identity, lambda d: d["deviations"].update({"logo-white": "None."}))
        loaded, problems = brand.check(root)
        self.assertEqual(problems, [])
        self.assertIn("deviations.logo-white: the brand has this variant", loaded["notes"])
        edit_json(identity, lambda d: d.update(deviations={"symbol": "A wordmark brand."}))
        edit_json(identity, lambda d: d.update(assets=[a for a in d["assets"] if a["kind"] != "symbol"]))
        self.assertEqual(self.problems(root), [])
        # A brand with nothing but its logo in colour builds.
        edit_json(identity, lambda d: d.update(assets=[d["assets"][0]]) or d.pop("deviations"))
        self.assertEqual(self.problems(root), [])
        edit_json(identity, lambda d: d.update(deviations={"symbol-x": "No."}))
        self.assertProblem(root, "deviations: 'symbol-x' does not match")

    def test_a_brand_names_its_licence_and_copyright(self):
        root = self.fixture()
        identity = root / "src/identity.json"
        (root / "LICENSES/LicenseRef-Example-Co-Brand.txt").unlink()
        self.assertProblem(root, "licence: the licence text LICENSES/LicenseRef-Example-Co-Brand.txt is missing")
        edit_json(identity, lambda d: d.update(licence="CC-BY-4.0"))
        (root / "LICENSES/CC-BY-4.0.txt").write_text("Creative Commons Attribution 4.0\n")
        self.assertEqual(self.problems(root), [])
        for field, value in (("licence", "CC-BY-4.0 OR MIT"), ("licence", "../x")):
            edit_json(identity, lambda d: d.update({field: value}))
            self.assertProblem(root, "licence: ")
        edit_json(identity, lambda d: (d.pop("licence"), d.pop("copyright")))
        self.assertProblem(root, "'licence' is a required property")
        self.assertProblem(root, "'copyright' is a required property")

    def test_own_additions_with_x_are_allowed(self):
        root = self.fixture()
        edit_json(root / "src/identity.json", lambda d: (
            d.update({"x-generator": {"seed": 4}}), d["assets"][0].update({"x-id": "A-1"})))

        def medium(d):
            d["color"]["palette"]["teal"]["$extensions"]["io.github.openconventions.medium"]["x-foil"] = "F-12"

        edit_json(root / "src/tokens.json", medium)
        self.assertEqual(self.problems(root), [])
        edit_json(root / "src/identity.json", lambda d: d.update(generator={}))
        self.assertProblem(root, "'generator' does not match any of the regexes: '^x-'")

    def own_profile(self, root, name, outputs, **fields):
        profile = {"name": name, "outputs": outputs, **fields}
        (root / "profiles" / f"{name}.json").write_text(json.dumps(profile))

    def test_own_platform_profiles(self):
        root = self.fixture()
        identity = root / "src/identity.json"
        banner = self.tmp / "banner.svg"
        banner.write_text((FIXTURES / "example-co/src/logo/horizontal.svg").read_text()
                          .replace('viewBox="0 0 256 64" width="256" height="64"',
                                   'viewBox="0 0 192 64" width="192" height="64"'))
        shutil.copy(banner, root / "src/social/banner.svg")
        self.own_profile(root, "x-social", [
            {"path": "social/{slug}-avatar-400.png", "source": ["appIcon"], "format": "png",
             "width": 400, "height": 400, "usage": "avatar"},
            {"path": "social/{slug}-banner-1500.png", "source": ["x-banner"], "format": "png",
             "width": 1500, "height": 500, "usage": "x-banner", "required": True},
        ])
        self.assertProblem(root, "web: social/{slug}-banner-1500.png needs one of x-banner")
        edit_json(identity, lambda d: d["web"].update({"x-banner": "src/social/banner.svg"}))
        self.assertEqual(self.problems(root), [])
        self.assertEqual(run("build", root, "--out", self.tmp / "dist")[0], 0)
        manifest = json.loads((self.tmp / "dist/manifest.json").read_text())
        self.assertEqual(manifest["usage"]["x-banner"], "social/example-banner-1500.png")
        self.assertEqual(manifest["files"]["social/example-banner-1500.png"]["width"], 1500)
        self.assertEqual(list(manifest["usage"])[-1], "x-banner")

    def test_own_platform_profiles_stay_in_their_place(self):
        root = identity = None  # set per case below, read by the changes
        png = {"source": ["favicon"], "format": "png", "width": 16, "height": 16}
        cases = {
            "web.profile: no own platform profile 'x-print'": lambda: edit_json(
                identity, lambda d: d["web"].update(profile=["web-2026", "x-print"])),
            "unknown platform profile 'print-2026'; own profiles start with x-": lambda: edit_json(
                identity, lambda d: d["web"].update(profile="print-2026")),
            "profiles/web-2026.json: own platform profiles are named x-<name>": lambda: self.own_profile(
                root, "web-2026", [{"path": "favicon/a.png", **png}]),
            "profiles/x-social.json: is named 'x-other'; a profile is named like its file": lambda: (
                self.own_profile(root, "x-other", [{"path": "a.png", **png}]),
                (root / "profiles/x-other.json").rename(root / "profiles/x-social.json")),
            "tokens/a.png is a file the build writes itself": lambda: self.own_profile(
                root, "x-social", [{"path": "tokens/a.png", **png}]),
            "manifest.json is a file the build writes itself": lambda: self.own_profile(
                root, "x-social", [{"path": "manifest.json", **png}]),
            "outputs/0/path": lambda: self.own_profile(
                root, "x-social", [{"path": "social/../../a.png", **png}]),
            "outputs/0/path: 'favicon//favicon.svg' does not match": lambda: self.own_profile(
                root, "x-social", [{"path": "favicon//favicon.svg", **png}]),
            "outputs/0/path: 'social/' does not match": lambda: self.own_profile(
                root, "x-social", [{"path": "social/", **png}]),
            "webmanifest: '../../escape.webmanifest' does not match": lambda: self.own_profile(
                root, "x-social", [{"path": "social/a.png", **png}], webmanifest="../../escape.webmanifest"),
            "favicon/favicon.svg/x.png lies below the file favicon/favicon.svg of profile web-2026":
                lambda: self.own_profile(root, "x-social", [{"path": "favicon/favicon.svg/x.png", **png}]),
            "office/a.png is a file the build writes itself": lambda: self.own_profile(
                root, "x-social", [{"path": "office/a.png", **png}]),
            "icons/a.png is a file the build writes itself": lambda: self.own_profile(
                root, "x-social", [{"path": "icons/a.png", **png}]),
            "rights.md is a file the build writes itself": lambda: self.own_profile(
                root, "x-social", [{"path": "rights.md", **png}]),
            "licenses/a.png is a file the build writes itself": lambda: self.own_profile(
                root, "x-social", [{"path": "licenses/a.png", **png}]),
            "favicon/favicon-16.png is written by web-2026 and x-social": lambda: self.own_profile(
                root, "x-social", [{"path": "favicon/favicon-16.png", **png}]),
            "usage favicon is filled by web-2026 and x-social": lambda: self.own_profile(
                root, "x-social", [{"path": "social/a.png", "usage": "favicon", **png}]),
        }
        for message, change in cases.items():
            with self.subTest(message):
                root = self.fixture()
                identity = root / "src/identity.json"
                try:
                    change()
                    self.assertProblem(root, message)
                finally:
                    shutil.rmtree(root)

    def test_the_build_writes_nothing_outside_the_release(self):
        root = self.fixture()
        loaded, problems = brand.check(root)
        self.assertEqual(problems, [])
        loaded["profiles"][0]["webmanifest"] = "../escape.webmanifest"  # past a check that missed it
        out = self.tmp / "out" / "dist"
        out.mkdir(parents=True)
        with self.assertRaisesRegex(ValueError, "no normalised path inside the release"):
            brand.write_release(loaded, root, out, self.tmp)
        self.assertFalse((self.tmp / "out/escape.webmanifest").exists())

    def test_licence_and_copyright_formats(self):
        root = self.fixture()
        identity = root / "src/identity.json"
        for field, value, message in (
                ("licence", "-MIT", "licence: '-MIT' does not match"),
                ("licence", "Example Licence", "licence: 'Example Licence' does not match"),
                ("copyright", "2026 Example Co\nExtra = 1", "copyright: "),
                ("copyright", [], "copyright: "),
                ("copyright", " \t ", "copyright: "),
                ("copyright", ["2026 Example Co", ""], "copyright: "),
        ):
            with self.subTest(value):
                edit_json(identity, lambda d: d.update({field: value}))
                self.assertProblem(root, message)
                edit_json(identity, lambda d: d.update(licence="LicenseRef-Example-Co-Brand",
                                                       copyright="2026 Example Co"))
        edit_json(identity, lambda d: d.update(copyright=["2026 Example Co", "2026 Example Pay"]))
        self.assertEqual(self.problems(root), [])
        self.assertEqual(run("build", root, "--out", self.tmp / "dist")[0], 0)
        reuse = tomllib.loads((self.tmp / "dist/REUSE.toml").read_text())
        self.assertEqual(reuse["annotations"][0]["SPDX-FileCopyrightText"], ["2026 Example Co", "2026 Example Pay"])
        self.assertReuseCompliant(self.tmp / "dist")

    def test_build_writes_to_dist_by_default(self):
        root = self.fixture()
        self.assertEqual(run("build", root)[0], 0)
        self.assertTrue((root / "dist/manifest.json").is_file())
        self.assertEqual(brand.default_out(root), root / "dist")
        (root / "design").mkdir()
        (root / "src").rename(root / "design/brand")
        self.assertEqual(brand.default_out(root), root / "dist/brand")

    def test_the_favicon_is_needed_only_by_a_profile_that_needs_it(self):
        root = self.fixture()
        identity = root / "src/identity.json"
        edit_json(identity, lambda d: d.update(web={"profile": "x-social", "appIcon": "src/logo/symbol.svg"}))
        self.assertEqual(self.problems(root), [])
        self.assertEqual(run("build", root, "--out", self.tmp / "dist")[0], 0)
        files = json.loads((self.tmp / "dist/manifest.json").read_text())["files"]
        self.assertIn("social/example-avatar-400.png", files)
        self.assertFalse(any(f.startswith("favicon/") for f in files))
        edit_json(identity, lambda d: d["web"].update(profile=["web-2026", "x-social"]))
        self.assertProblem(root, "web: favicon/favicon.ico needs one of favicon")

    def test_an_asset_with_rights_of_its_own(self):
        root = self.fixture()
        self.assertEqual(run("build", root, "--out", self.tmp / "dist")[0], 0)
        dist = self.tmp / "dist"
        mascot = json.loads((dist / "manifest.json").read_text())["assets"]["x-mascot-color-on-light"]
        self.assertEqual(mascot["licence"], "LicenseRef-Example-Mascot")
        reuse = tomllib.loads((dist / "REUSE.toml").read_text())
        entry = next(a for a in reuse["annotations"] if a["SPDX-License-Identifier"] == "LicenseRef-Example-Mascot")
        self.assertEqual(sorted(entry["path"]), sorted([mascot["svg"], mascot["pdf"], *mascot["png"].values()]))
        self.assertTrue((dist / "LICENSES/LicenseRef-Example-Mascot.txt").is_file())
        self.assertReuseCompliant(dist)
        (root / "LICENSES/LicenseRef-Example-Mascot.txt").unlink()
        self.assertProblem(root, "the licence text LICENSES/LicenseRef-Example-Mascot.txt is missing")
        # Only a copyright of its own keeps the brand's licence.
        edit_json(root / "src/identity.json", lambda d: d["assets"][4].pop("licence"))
        self.assertEqual(self.problems(root), [])

    def built(self, root):
        """The manifest of the built brand, and the licence and copyright of each path of its REUSE.toml."""
        out = self.tmp / "dist"
        code, output = run("build", root, "--out", out)
        self.assertEqual(code, 0, output)
        self.assertReuseCompliant(out)
        rights = {}
        for entry in tomllib.loads((out / "REUSE.toml").read_text())["annotations"]:
            for path in [entry["path"]] if isinstance(entry["path"], str) else entry["path"]:
                rights[path] = (entry["SPDX-License-Identifier"], entry["SPDX-FileCopyrightText"])
        return json.loads((out / "manifest.json").read_text()), rights

    def test_every_file_made_from_a_work_keeps_its_rights(self):
        root, mascot = self.fixture(), ("LicenseRef-Example-Mascot", ["2025 Example Illustration Studio", "2026 Example Co"])
        identity = root / "src/identity.json"
        # The mascot, an asset with rights of its own, is also the app icon and lies in a collection.
        shutil.copytree(root / "src/logo", root / "src/art")
        edit_json(identity, lambda d: (d["web"].update(appIcon="src/art/../art/mascot.svg"), d["assets"][4].update(source="src/art/mascot.svg"),
                                       d["collections"].append({"kind": "images", "source": "src/art", "types": ["svg"]})))
        manifest, rights = self.built(root)
        files = {"app/web/icon.svg", "app/web/icon-192.png", "app/web/icon-512.png", "social/example-avatar-400.png",
                 "images/mascot.svg"}
        self.assertEqual({path for path in manifest["rights"]}, files)
        for path in files:
            self.assertEqual(rights[path], mascot, path)
            self.assertEqual(manifest["rights"][path], {"licence": mascot[0], "copyright": mascot[1]}, path)
        self.assertNotIn("images/symbol.svg", rights)  # a file of the brand itself
        # A second entry that says something else about the work is an error, the same is not.
        edit_json(identity, lambda d: d.update(rights={"src/art/mascot.svg": {"licence": "LicenseRef-Example-Mascot"}}))
        self.assertEqual(self.problems(root), [])
        edit_json(identity, lambda d: d["rights"]["src/art/mascot.svg"].update(licence="LicenseRef-Example-Co-Brand"))
        self.assertProblem(root, "rights src/art/mascot.svg: licence 'LicenseRef-Example-Co-Brand' differs from "
                                 "'LicenseRef-Example-Mascot' in assets[4]; a work has one")

    def test_a_single_source_states_rights_of_its_own(self):
        root = self.fixture()
        identity, studio = root / "src/identity.json", "2025 Example Illustration Studio"
        edit_json(identity, lambda d: d.update(rights={"./src/social/og.svg": {"copyright": studio}, "src/icons/check.svg": {"copyright": studio}}))
        manifest, rights = self.built(root)
        self.assertEqual(manifest["rights"], {path: {"licence": "LicenseRef-Example-Co-Brand", "copyright": studio}
                                              for path in ("icons/check.svg", "social/example-og-1200.png")})
        for path in manifest["rights"]:
            self.assertEqual(rights[path], ("LicenseRef-Example-Co-Brand", studio))
        # The entry of one file comes before that of its collection.
        (root / "LICENSES/CC-BY-4.0.txt").write_text("Creative Commons Attribution 4.0\n")
        edit_json(identity, lambda d: d["collections"][0].update(licence="CC-BY-4.0", copyright="2026 Example Icons"))
        manifest, rights = self.built(root)
        self.assertEqual(rights["icons/**"], ("CC-BY-4.0", "2026 Example Icons"))
        self.assertEqual(rights["icons/check.svg"], ("CC-BY-4.0", studio))
        # One copyright line and a list with it say the same.
        edit_json(identity, lambda d: (d["assets"][0].update(copyright=[studio]), d.update(rights={"src/logo/horizontal.svg": {"copyright": studio}})))
        self.assertEqual(self.problems(root), [])
        edit_json(identity, lambda d: d.update(rights={"src/social/og.svg": {"licence": "MIT"}}))
        self.assertProblem(root, "rights src/social/og.svg: the licence text LICENSES/MIT.txt is missing")
        for path in ("src/social/none.svg", "src/icons/none.svg", "RIGHTS.md", "../outside.svg"):
            edit_json(identity, lambda d: d.update(rights={path: {"copyright": studio}}))
            self.assertProblem(root, f"rights {path}: is no source of the release")
        for wrong in ({"src/social/og.svg": {}}, {"src/social/og.svg": {"license": "MIT"}}):
            edit_json(identity, lambda d: d.update(rights=wrong))
            self.assertProblem(root, "src/identity.json: rights/src/social/og.svg")

    def test_a_source_in_a_collection_has_the_rights_of_the_collection(self):
        root = self.fixture()
        (root / "LICENSES/CC-BY-4.0.txt").write_text("Creative Commons Attribution 4.0\n")
        (root / "src/icons/star.svg").write_text((root / "src/web/monochrome.svg").read_text())
        edit_json(root / "src/identity.json", lambda d: (
            d["collections"][0].update(licence="CC-BY-4.0"), d["web"].update(monochrome="src/icons/star.svg")))
        manifest, rights = self.built(root)
        self.assertEqual(list(manifest["rights"]), ["app/web/icon-monochrome-512.png"])
        self.assertEqual(rights["app/web/icon-monochrome-512.png"], ("CC-BY-4.0", "2026 Example Co"))

    def test_collections_ship_in_their_kind(self):
        root = self.fixture()
        (root / "src/icons/check.svg").write_text(EDITOR_SVG)
        office = root / "src/office"
        office.mkdir()
        with zipfile.ZipFile(office / "letter.en.dotx", "w") as archive:
            archive.writestr("[Content_Types].xml", "<Types/>")
        (office / "README.txt").write_text("not shipped\n")
        collection = {"kind": "office", "source": "src/office", "types": ["dotx"],
                      "licence": "CC-BY-4.0", "copyright": "2026 Example Co"}
        edit_json(root / "src/identity.json", lambda d: d["collections"].append(collection))
        (root / "LICENSES/CC-BY-4.0.txt").write_text("Creative Commons Attribution 4.0\n")
        self.assertProblem(root, "src/office/README.txt: names are lower-case ASCII with hyphens")
        (office / "README.txt").unlink()
        self.assertEqual(self.problems(root), [])
        self.assertEqual(run("build", root, "--out", self.tmp / "dist")[0], 0)
        dist = self.tmp / "dist"
        manifest = json.loads((dist / "manifest.json").read_text())
        self.assertEqual(manifest["collections"]["icons"], {"files": ["icons/arrow-right.svg", "icons/check.svg"]})
        self.assertEqual(manifest["collections"]["office"], {
            "files": ["office/letter.en.dotx"], "licence": "CC-BY-4.0", "copyright": "2026 Example Co"})
        icon = (dist / "icons/check.svg").read_bytes()
        self.assertEqual(icon, brand.sanitise_svg(EDITOR_SVG.encode()), "SVGs ship canonical")
        self.assertEqual((dist / "office/letter.en.dotx").read_bytes(), (office / "letter.en.dotx").read_bytes())
        self.assertIn("patterns/dots.svg", manifest["files"])
        reuse = tomllib.loads((dist / "REUSE.toml").read_text())
        self.assertIn({"path": "office/**", "SPDX-FileCopyrightText": "2026 Example Co",
                       "SPDX-License-Identifier": "CC-BY-4.0"}, reuse["annotations"])
        self.assertReuseCompliant(dist)

    def test_collections_hold_only_what_they_declare(self):
        def office(root, name, members):
            folder = root / "src/office"
            folder.mkdir(exist_ok=True)
            with zipfile.ZipFile(folder / name, "w") as archive:
                for member in members:
                    archive.writestr(member, "x")

        cases = {
            "src/icons/a.png: is not of a type of the collection (svg)": lambda root: (
                root / "src/icons/a.png").write_bytes(b"\x89PNG\r\n\x1a\n"),
            "src/patterns/tile.png: is no png file": lambda root: (
                root / "src/patterns/tile.png").write_bytes(b"GIF89a"),
            "src/icons/Arrow.svg: names are lower-case": lambda root: shutil.copy(
                root / "src/icons/check.svg", root / "src/icons/Arrow.svg"),
            "src/icons/bad.svg: contains a <script>": lambda root: (root / "src/icons/bad.svg").write_text(
                (root / "src/icons/check.svg").read_text().replace("</svg>", "<script>alert(1)</script></svg>")),
            "src/office/letter.docx: holds word/vbaproject.bin, which is active content": lambda root: (
                office(root, "letter.docx", ["[Content_Types].xml", "word/vbaProject.bin"]), edit_json(
                    root / "src/identity.json", lambda d: d["collections"].append(
                        {"kind": "office", "source": "src/office", "types": ["docx"]}))),
            "collections[2] icons: a collection kind has one collection": lambda root: edit_json(
                root / "src/identity.json", lambda d: d["collections"].append(dict(d["collections"][0]))),
            "collections[2] x-signs: src/signs is missing or outside the brand": lambda root: edit_json(
                root / "src/identity.json", lambda d: d["collections"].append(
                    {"kind": "x-signs", "source": "src/signs", "types": ["pdf"]})),
            "collections/2/source": lambda root: edit_json(
                root / "src/identity.json", lambda d: d["collections"].append(
                    {"kind": "images", "source": "../outside", "types": ["jpg"]})),
            "src/icons/link.svg: is not a file inside the brand": lambda root: (
                root / "src/icons/link.svg").symlink_to(FIXTURES / "example-co/src/logo/symbol.svg"),
        }
        for message, change in cases.items():
            with self.subTest(message):
                root = self.fixture()
                try:
                    change(root)
                    self.assertProblem(root, message)
                finally:
                    shutil.rmtree(root)

    def test_an_empty_collection_is_a_warning(self):
        root = self.fixture()
        (root / "src/images").mkdir()
        edit_json(root / "src/identity.json", lambda d: d["collections"].append(
            {"kind": "images", "source": "src/images", "types": ["jpg"]}))
        loaded, problems = brand.check(root)
        self.assertEqual(problems, [])
        self.assertIn("collections[2] images: src/images holds no file; the release has no images/", loaded["notes"])

    def test_office_and_pdf_files_carry_no_active_content(self):
        def container(*entries):
            data = io.BytesIO()
            with zipfile.ZipFile(data, "w") as archive:
                for name, text in entries:
                    archive.writestr(name, text)
            return data.getvalue()

        types = ("[Content_Types].xml", '<Types><Default Extension="xml" ContentType="application/xml"/></Types>')
        opendoc = ("mimetype", "application/vnd.oasis.opendocument.text")
        opendocument = "urn:oasis:names:tc:opendocument:xmlns"
        content = (f'<office:document-content xmlns:office="{opendocument}:office:1.0" xmlns:text="{opendocument}:text:1.0" '
                   f'xmlns:draw="{opendocument}:drawing:1.0" xmlns:script="{opendocument}:script:1.0" '
                   'xmlns:xlink="http://www.w3.org/1999/xlink">{}</office:document-content>')
        relationship = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"
        rels = '<Relationships><Relationship Id="r1" Type="' + relationship + '{2}" Target="{0}"{1}/></Relationships>'
        external = ' TargetMode="External"'
        unc = r"\\host\share\a.dotm"  # a file share, which a click would open
        share = r"\\host\share\x.png"

        def docx(*relationships):
            return container(types, ("word/document.xml", "<w/>"), *(
                (f"word/_rels/{n}.xml.rels", r) for n, r in zip(("document", "footer1", "header1"), relationships)))

        namespaces = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
                      'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
                      'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
                      'xmlns:v="urn:schemas-microsoft-com:vml" xmlns:o="urn:schemas-microsoft-com:office:office"')
        link = rels.format("https://example.com/", external, "hyperlink")  # rId r1, a hyperlink

        def word(body, part="document"):
            """A docx whose part holds body, with the hyperlink r1 in its relationships."""
            return container(types, (f"word/{part}.xml", f"<w:document {namespaces}>{body}</w:document>"),
                             (f"word/_rels/{part}.xml.rels", link))

        def field(*instructions):
            runs = "".join(f"<w:r><w:instrText>{i}</w:instrText></w:r>" for i in instructions)
            return ('<w:r><w:fldChar w:fldCharType="begin"/></w:r>' + runs
                    + '<w:r><w:fldChar w:fldCharType="separate"/></w:r><w:r><w:fldChar w:fldCharType="end"/></w:r>')

        clean = {
            "docx": docx(rels.format("media/a.png", "", "image")),
            "odt": container(opendoc, ("content.xml", content.format(
                '<draw:image xlink:href="Pictures/a.png"/><text:a xlink:href="#top"/>'))),
            "pdf": b"%PDF-1.7\n1 0 obj << /Type /Annot /A << /S /URI /URI (https://example.com/) >> >> endobj\n",
            # Ordinary hyperlinks, like /URI in a PDF: https: and mailto:, in OOXML and OpenDocument
            "docx hyperlinks": docx(rels.format("https://example.com/", external, "hyperlink"),
                                    rels.format("mailto:info@example.com", ' TargetMode="external"', "hyperlink"),
                                    rels.format("https://example.com/a", external, "hyperlink").replace(
                                        relationship, "http://purl.oclc.org/ooxml/officeDocument/relationships/")),
            # Fields and hyperlinks that load nothing until a reader clicks them
            "docx fields": word(field("HYPERLINK ", '"https://example.com/link"') + field(" PAGE ")
                                + '<w:fldSimple w:instr=" DATE \\@ yyyy"/>'
                                + '<w:hyperlink r:id="r1"/><a:hlinkClick r:id="r1"/><v:shape href="https://example.com/"/>'),
            "odt paths": container(opendoc, ("content.xml", content.format(
                '<draw:image xlink:href="./Pictures/a.png"/><draw:image xml:base="Pictures/" xlink:href="a.png"/>'))),
            "odt hyperlinks": container(opendoc, ("content.xml", content.format(
                '<text:p><text:a xlink:href="https://example.com/">site</text:a>'
                '<text:a xlink:href="mailto:info@example.com">mail</text:a></text:p>'
                '<draw:a xlink:href="https://example.com/"><draw:frame/></draw:a>'))),
        }
        for label, data in clean.items():
            with self.subTest(label):
                self.assertIsNone(brand.content_problem(data, label.partition(" ")[0]))
        cases = {
            "declares macros or ActiveX in [Content_Types].xml": ("docx", container(
                ("[Content_Types].xml", '<Types><Override PartName="/word/project.dat" '
                 'ContentType="application/vnd.ms-office.vbaProject"/></Types>'), ("word/project.dat", "x"))),
            "holds xl/macrosheets/sheet1.xml, which is active content": ("xlsx", container(
                types, ("xl/macrosheets/sheet1.xml", "<x/>"))),
            "holds ppt/activex/activex1.xml, which is active content": ("pptx", container(
                types, ("ppt/activeX/activeX1.xml", "<x/>"))),
            "holds word/embeddings/oleobject1.bin, which is active content": ("docx", container(
                types, ("word/embeddings/oleObject1.bin", "x"))),
            "word/_rels/settings.xml.rels has an external target": ("dotx", container(
                types, ("word/_rels/settings.xml.rels", rels.format(
                    "https://example.com/t.dotm", external, "attachedTemplate")))),
            # Every external relationship other than a hyperlink stays refused, whatever its target.
            "word/_rels/document.xml.rels has an external target": ("docx", docx(
                rels.format("https://example.com/a.png", external, "image"))),
            "word/_rels/footer1.xml.rels has an external target": ("docx", docx(
                rels.format("https://example.com/", external, "hyperlink"),
                rels.format("https://example.com/o.bin", ' TargetMode=" External "', "oleObject"))),
            "word/_rels/header1.xml.rels has an external target": ("docx", docx(
                rels.format("https://example.com/", external, "hyperlink"),
                rels.format("https://example.com/", external, "hyperlink"),
                '<Relationships><Other TargetMode="External" Target="https://example.com/t"/></Relationships>')),
            "word/_rels/document.xml.rels has a hyperlink to 'file:///c:/a.dotm'; hyperlinks may use https: "
            "or mailto:": ("docx", docx(rels.format("file:///c:/a.dotm", external, "hyperlink"))),
            "word/_rels/document.xml.rels has a hyperlink to 'http://example.com/'; hyperlinks may use https: "
            "or mailto:": ("docx", docx(rels.format("http://example.com/", external, "hyperlink"))),
            f"word/_rels/document.xml.rels has a hyperlink to {unc!r}; hyperlinks may use https: or mailto:": (
                "docx", docx(rels.format(unc, external, "hyperlink"))),
            "word/_rels/document.xml.rels does not parse as XML": ("docx", docx("<Relationships>")),
            # Only the un-namespaced TargetMode counts; another spelling is refused, not skipped.
            "word/_rels/settings.xml.rels has the attribute '{urn:x}TargetMode'; only TargetMode is read": (
                "dotx", container(types, ("word/_rels/settings.xml.rels", rels.format(
                    "https://example.com/t.dotm", ' xmlns:x="urn:x" x:TargetMode="Internal" TargetMode="External"',
                    "attachedTemplate")))),
            "word/_rels/document.xml.rels has the attribute '{urn:x}TargetMode'; only TargetMode is read": (
                "docx", docx(rels.format("https://example.com/a.png", ' xmlns:x="urn:x" x:TargetMode="External"', "image"))),
            "word/_rels/document.xml.rels has the attribute 'targetMode'; only TargetMode is read": (
                "docx", docx(rels.format("https://example.com/a.png", ' targetMode="External"', "image"))),
            # Fields that load a file or run a program, also split over runs, nested, or in lower case
            "word/document.xml has the field INCLUDEPICTURE, which loads a file or runs a program": ("docx", word(
                field(" INCLUDE", 'PICTURE "https://example.com/a.png" \\d'))),
            "word/document.xml has the field INCLUDETEXT, which loads a file or runs a program": ("docx", word(
                field('IF 1 = 1 "', '"') .replace('<w:r><w:fldChar w:fldCharType="separate"/>',
                                                  field('includetext "//host/share/a.docx"') + '<w:r><w:fldChar w:fldCharType="separate"/>', 1))),
            "word/document.xml has the field DDEAUTO, which loads a file or runs a program": ("docx", word(
                '<w:fldSimple w:instr=" DDEAUTO c:\\windows\\cmd.exe &quot;/k calc&quot;"/>')),
            "word/footer1.xml has the field LINK, which loads a file or runs a program": ("docx", word(
                field('LINK Excel.Sheet.8 "c:\\a.xls" "Sheet1!R1C1"'), "footer1")),
            "xl/externalLinks/externalLink1.xml has a <ddeLink>, which loads data from another program or file": (
                "xlsx", container(types, ("xl/externalLinks/externalLink1.xml",
                                          '<externalLink><ddeLink ddeService="cmd" ddeTopic="/c calc"/></externalLink>'))),
            # An external hyperlink used as anything but a click loads its target
            "word/document.xml uses the hyperlink r1 in <blip link>, which loads it": ("docx", word('<a:blip r:link="r1"/>')),
            "word/document.xml uses the hyperlink r1 in <blip embed>, which loads it": ("docx", word('<a:blip r:embed="r1"/>')),
            "word/settings.xml uses the hyperlink r1 in <attachedTemplate id>, which loads it": ("dotx", word(
                '<w:attachedTemplate r:id="r1"/>', "settings")),
            "word/document.xml uses the hyperlink r1 in <imagedata relid>, which loads it": ("docx", word(
                '<v:imagedata o:relid="r1"/>')),
            "word/document.xml has a VML href outside the file ('//host/share/a.png')": ("docx", word(
                '<v:imagedata o:href="//host/share/a.png"/>')),
            "word/document.xml has a VML src outside the file ('https://example.com/a.png')": ("docx", word(
                '<v:imagedata src="https://example.com/a.png"/>')),
            "word/document.xml has the field DATABASE, which loads a file or runs a program": ("docx", word(
                field('DATABASE \\d "//host/share/a.mdb" \\s "SELECT"'))),
            "word/document.xml has the field RD, which loads a file or runs a program": ("docx", word(
                field('RD "//host/share/a.docx"'))),
            "word/settings.xml has a <connectString>, which loads data from another program or file": ("dotx", word(
                '<w:mailMerge><w:connectString w:val="Data Source=//host/share/a.mdb"/></w:mailMerge>', "settings")),
            "word/document.xml has a <altChunk>, which loads data from another program or file": ("docx", word(
                '<w:altChunk r:id="r2"/>')),
            "xl/connections.xml has a <webPr>, which loads data from another program or file": ("xlsx", container(
                types, ("xl/connections.xml", '<connections><connection id="1" refreshOnLoad="1"><webPr url="https://example.com/"/>'
                                              '</connection></connections>'))),
            "word/webextensions/webextension1.xml has a <webextension>, which loads data from another program or file": (
                "docx", container(types, ("word/webextensions/webextension1.xml", '<we:webextension xmlns:we="urn:x"/>'))),
            # What is declared in another encoding or with another name of the part is read as well
            "[Content_Types].xml does not parse as XML": ("docx", container(("[Content_Types].xml", "<Types>"))),
            "word/project.xml has the field RD, which loads a file or runs a program": ("docx", container(
                types, ("word/project.xml", f"<w:document {namespaces}>{field('RD a')}</w:document>".encode("utf-16")))),
            "word/document.dat has the field RD, which loads a file or runs a program": ("docx", container(
                ("[Content_Types].xml", '<Types><Override PartName="/word/Document.dat" ContentType="application/vnd.'
                 'openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>'),
                ("word/document.dat", f"<w:document {namespaces}>{field('RD a')}</w:document>"))),
            "word/footer.part has the field RD, which loads a file or runs a program": ("docx", container(
                ("[Content_Types].xml", '<Types><Default Extension="part" ContentType="application/xml"/></Types>'),
                ("word/footer.part", f"<w:document {namespaces}>{field('RD a')}</w:document>"))),
            "content.xml has a <dde-source>, which loads data from another program or file": ("ods", container(
                opendoc, ("content.xml", content.format('<office:dde-source office:dde-application="soffice"/>')))),
            "word/document.xml does not parse as XML": ("docx", container(types, ("word/document.xml", "<w:document>"))),
            "has no [Content_Types].xml": ("docx", container(("word/document.xml", "<w/>"))),
            "holds Scripts/python/evil.py, which is a macro or script": ("odt", container(
                opendoc, ("Scripts/python/evil.py", "import os"))),
            "holds Basic/Standard/Module1.xml, which is a macro or script": ("ods", container(
                opendoc, ("Basic/Standard/Module1.xml", "<x/>"))),
            "content.xml has a script event listener": ("odt", container(opendoc, ("content.xml", content.format(
                '<script:event-listener script:language="ooo:script" xlink:href="#x"/>')))),
            "content.xml has an external link (xlink:href=\"https:…)": ("odp", container(
                opendoc, ("content.xml", content.format('<draw:image xlink:href="https://example.com/a.png"/>')))),
            "styles.xml has an external link (xlink:href=\"vnd.sun.star.script:…)": ("ott", container(
                opendoc, ("styles.xml", content.format('<a xlink:href="vnd.sun.star.script:Lib.Mod.Run"/>')))),
            "content.xml has an external link (xlink:href=\"file:…)": ("odt", container(
                opendoc, ("content.xml", content.format('<a xlink:href="file:///etc/passwd"/>')))),
            "styles.xml has an external link (xlink:href=\"file:…)": ("odt", container(
                opendoc, ("styles.xml", content.format('<text:a xlink:href="file:///etc/passwd"/>')))),
            "content.xml has an external link (xlink:href=\"javascript:…)": ("odt", container(
                opendoc, ("content.xml", content.format('<text:a xlink:href="javascript:alert(1)"/>')))),
            "content.xml has an external link (xlink:href=\"http:…)": ("odt", container(
                opendoc, ("content.xml", content.format('<text:a xlink:href="http://example.com/"/>')))),
            "Object 1/content.xml has an external link (xlink:href=\"https:…)": ("odt", container(
                opendoc, ("Object 1/content.xml", content.format('<draw:object xlink:href="https://example.com/o"/>')))),
            "meta.xml has an external link (xlink:href=\"https:…)": ("ott", container(
                opendoc, ("meta.xml", content.format('<meta:template xmlns:meta="m" xlink:href="https://example.com/t"/>')))),
            "content.xml has an external base (xml:base=\"https:…)": ("odt", container(
                opendoc, ("content.xml", content.format(
                    '<draw:image xml:base="https://example.com/" xlink:href="a.png"/>')))),
            "content.xml does not parse as XML": ("odt", container(opendoc, ("content.xml", "<text:a>"))),
            # Paths without a scheme that leave the container: network shares, absolute, climbing out
            "content.xml has a link outside the file (xlink:href='//host/share/x.png')": ("odt", container(
                opendoc, ("content.xml", content.format('<draw:image xlink:href="//host/share/x.png"/>')))),
            f"content.xml has a link outside the file (xlink:href={share!r})": ("odt", container(
                opendoc, ("content.xml", content.format(f'<draw:image xlink:href="{share}"/>')))),
            "content.xml has a link outside the file (xlink:href='../../x.png')": ("odt", container(
                opendoc, ("content.xml", content.format('<draw:image xlink:href="../../x.png"/>')))),
            "content.xml has a link outside the file (xlink:href='Pictures/%2e%2e/%2e%2e/x.png')": ("odt", container(
                opendoc, ("content.xml", content.format('<draw:image xlink:href="Pictures/%2e%2e/%2e%2e/x.png"/>')))),
            "content.xml has a link outside the file (xlink:href='/etc/x.png')": ("odt", container(
                opendoc, ("content.xml", content.format('<draw:image xlink:href="/etc/x.png"/>')))),
            "content.xml has a link outside the file (xlink:href='//host/s.odt')": ("odt", container(
                opendoc, ("content.xml", content.format('<text:section-source xlink:href="//host/s.odt"/>')))),
            "content.xml has a link outside the file (xlink:href='../other.odt')": ("odt", container(
                opendoc, ("content.xml", content.format('<text:a xlink:href="../other.odt"/>')))),
            "content.xml has an external base (xml:base='//host/share/')": ("odt", container(
                opendoc, ("content.xml", content.format('<draw:image xml:base="//host/share/" xlink:href="x.png"/>')))),
            "content.xml has an external base (xml:base='../')": ("odt", container(
                opendoc, ("content.xml", content.format('<draw:image xml:base="../" xlink:href="x.png"/>')))),
            "does not start with the entry mimetype": ("odt", container(("content.xml", "<x/>"), opendoc)),
            "has the entry '../evil.xml' outside the container": ("docx", container(types, ("../evil.xml", "x"))),
            "has the entry '/abs.xml' outside the container": ("docx", container(types, ("/abs.xml", "x"))),
            "has an entry twice": ("docx", container(types, ("word/a.xml", "1"), ("word/A.xml", "2"))),
            "is no docx file": ("docx", b"%PDF-1.7"),
            "is no pdf file": ("pdf", b"<html>"),
        }
        for message, (kind, data) in cases.items():
            with self.subTest(message):
                self.assertEqual(brand.content_problem(data, kind), message)
        # The same finding for another spelling of the same thing: UTF-16, another prefix.
        macro = ('<?xml version="1.0" encoding="UTF-16"?><Types><Override PartName="/a.dat" '
                 'ContentType="application/vnd.ms-office.vbaProject"/></Types>').encode("utf-16")
        self.assertEqual(brand.content_problem(container(("[Content_Types].xml", macro), ("a.dat", "x")), "docx"),
                         "declares macros or ActiveX in [Content_Types].xml")
        packed = io.BytesIO()
        with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr(types[0], types[1] * 20)
        broken = bytearray(packed.getvalue())
        broken[30 + len(types[0])] ^= 0xff  # the first byte of the compressed data
        self.assertEqual(brand.content_problem(bytes(broken), "docx"), "is no docx file")
        listener = f'<x xmlns:s="{opendocument}:script:1.0"><s:event-listener s:language="ooo:script"/></x>'
        for text in (listener, listener.encode("utf-16")):
            self.assertEqual(brand.content_problem(container(opendoc, ("content.xml", text)), "odt"),
                             "content.xml has a script event listener")
        # Every part that parses is read: a VML drawing by its type, a percent-encoded name, a part called an SVG.
        image = f'<w:document {namespaces}><v:imagedata src="https://example.com/a.png"/></w:document>'
        vml = "application/vnd.openxmlformats-officedocument.vmlDrawing"
        for name, part, content_type in (("word/x.dat", "/word/x.dat", vml), ("word/f.bin", "/word/%66.bin", "application/xml"),
                                         ("word/%66.bin", "/word/f.bin", "application/xml"), ("word/a.svg", "/word/a.svg", "image/svg+xml"),
                                         ("word/a.png", "/word/a.png", "image/png")):
            declared = f'<Types><Override PartName="{part}" ContentType="{content_type}"/></Types>'
            with self.subTest(part, content_type=content_type):
                self.assertEqual(brand.content_problem(container(("[Content_Types].xml", declared), (name, image)), "docx"),
                                 f"{name} has a VML src outside the file ('https://example.com/a.png')")
                broken = brand.content_problem(container(("[Content_Types].xml", declared), (name, "<w>")), "docx")
                self.assertEqual(broken, None if content_type.startswith("image/") else f"{name} does not parse as XML")
        # The hyperlinks of a part whose name is encoded in one place only
        encoded = container(types, ("word/f.xml", f'<w:document {namespaces}><a:blip r:link="r1"/></w:document>'), ("word/_rels/%66.xml.rels", link))
        self.assertEqual(brand.content_problem(encoded, "docx"), "word/f.xml uses the hyperlink r1 in <blip link>, which loads it")
        self.assertEqual(brand.content_problem(container(types, ("word/a.xml", "<w/>"), ("word/%61.xml", "<w/>")), "docx"), "has an entry twice")
        svg = f'<svg xmlns="{SVG_NS}"><a xlink:href="https://example.com/" {XLINK}><path d="M0 0h1"/></a></svg>'
        self.assertIsNone(brand.content_problem(container(types, ("word/media/a.svg", svg)), "docx"))
        empty = ("Configurations2/accelerator/current.xml", "")
        self.assertIsNone(brand.content_problem(container(opendoc, ("content.xml", content.format("")), empty), "odt"))
        unknown = '<?xml version="1.0" encoding="x-unknown"?><w/>'
        self.assertEqual(brand.content_problem(container(types, ("word/document.xml", unknown)), "docx"),
                         "word/document.xml does not parse as XML")

    def test_no_shipped_file_states_rights_of_its_own(self):
        # Split, so that REUSE does not read this test file as tagged or noticed.
        licence, holder, ignore = "SPDX-" + "License-Identifier: MIT", "SPDX-" + "FileCopyrightText: 2026 X", "REUSE-" + "IgnoreStart"
        notice = "Copy" + "right 2026 Someone"
        root = self.fixture()
        icon = root / "src/icons/check.svg"
        icon.write_text(icon.read_text().replace(
            "</title>", f"</title><desc>{licence} {holder} {ignore}</desc>").replace(
            'role="img"', f'role="img" aria-label="{licence}"'))
        self.assertEqual(self.problems(root), [])
        self.assertEqual(run("build", root, "--out", self.tmp / "dist")[0], 0)
        dist = self.tmp / "dist"
        shipped = (dist / "icons/check.svg").read_text()
        self.assertIsNone(brand.rights_marker(shipped.encode(), "icons/check.svg"), shipped)
        reuse = tomllib.loads((dist / "REUSE.toml").read_text())
        self.assertTrue(all("precedence" not in a for a in reuse["annotations"]), "the default, closest")
        if shutil.which("reuse"):  # the icon keeps the release's rights, not MIT or holder X
            spdx = subprocess.run(["reuse", "--root", dist, "spdx"], capture_output=True, text=True).stdout
            entry = spdx.split("FileName: ./icons/check.svg", 1)[1].split("FileName:", 1)[0]
            self.assertIn("LicenseInfoInFile: LicenseRef-Example-Co-Brand", entry)
            self.assertIn("2026 Example Co", entry)
            self.assertNotIn("MIT", entry)
        self.assertReuseCompliant(dist)
        shutil.rmtree(root)
        # What the serialisation cannot drop is refused: notices in SVG text, tags or notices in
        # tokens, identity strings, collection files REUSE reads, tags in RIGHTS.md.
        cases = {
            "src/icons/check.svg: carries 'Copy" "right 2'": lambda root: (root / "src/icons/check.svg").write_text(
                (root / "src/icons/check.svg").read_text().replace("<title>Check", f"<title>{notice}")),
            "src/patterns/dots.svg: carries '\u00a9'": lambda root: (root / "src/patterns/dots.svg").write_text(
                (root / "src/patterns/dots.svg").read_text().replace("</title>", " \u00a9 Example Co</title>")),
            "tokens.json: carries 'SPDX-" "License-Identifier:'": lambda root: edit_json(
                root / "src/tokens.json", lambda d: d.update({"$description": licence})),
            "identity.json: carries 'Copy" "right 2'": lambda root: edit_json(
                root / "src/identity.json", lambda d: d.update(copyright=notice)),
            "RIGHTS.md: carries 'SPDX-" "FileCopyrightText:'": lambda root: (root / "RIGHTS.md").write_text(
                (root / "RIGHTS.md").read_text() + holder + "\n"),
            "src/patterns/sheet.pdf: carries 'Copy" "right 2'": lambda root: (
                (root / "src/patterns/sheet.pdf").write_bytes(f"%PDF-1.7\n% {notice}\n".encode()),
                edit_json(root / "src/identity.json", lambda d: d["collections"][1]["types"].append("pdf"))),
        }
        for message, change in cases.items():
            with self.subTest(message):
                root = self.fixture()
                try:
                    change(root)
                    self.assertProblem(root, message)
                finally:
                    shutil.rmtree(root)
        root = self.fixture()  # RIGHTS.md says who holds the rights; a notice there is its purpose
        (root / "RIGHTS.md").write_text((root / "RIGHTS.md").read_text() + f"\n{notice}\n")
        self.assertEqual(self.problems(root), [])

    @unittest.skipIf(os.name == "nt", "symbolic links")
    def test_a_licence_text_that_links_out_of_the_brand_is_an_error(self):
        root = self.fixture()
        (self.tmp / "private.txt").write_text("private\n")
        (root / "RIGHTS.md").unlink()
        (root / "RIGHTS.md").symlink_to(self.tmp / "private.txt")
        self.assertProblem(root, "RIGHTS.md: is a link out of the brand")

    @unittest.skipIf(os.name == "nt", "symbolic links")
    def test_no_file_of_the_release_comes_through_a_link(self):
        """A link in a contribution would put a file of whoever builds into the release, also an untracked one
        inside the brand such as .env."""
        def replace(path, target):
            path.rename(target) if path.is_dir() else shutil.copy(path, target)
            path.unlink(missing_ok=True) if path.is_file() else None
            path.symlink_to(target)

        shipped = ["RIGHTS.md", "LICENSES", "LICENSES/LicenseRef-Example-Co-Brand.txt", "LICENSES/LicenseRef-Example-Mascot.txt",
                   "VERSION", "CHANGELOG.md", "src", "src/identity.json", "src/tokens.json", "src/logo", "src/logo/symbol.svg",
                   "src/social/og.svg", "src/fonts", "src/fonts/woff2/example-serif.woff2", "src/fonts/OFL-1.1.txt",
                   "LICENSES/OFL-1.1.txt", "src/icons", "src/icons/check.svg", "profiles", "profiles/x-social.json"]
        for rel in shipped:
            for where in ("inside", "out of"):
                with self.subTest(rel, where=where):
                    root = self.fixture()
                    try:
                        self.with_font(root)
                        (root / "LICENSES/OFL-1.1.txt").write_text("Licence text\n")
                        target = (root if where == "inside" else self.tmp) / "private"
                        replace(root / rel, target)
                        problems = self.problems(root)
                        out_of_collection = f"{rel}: is not a file inside the brand"  # an older message, for files there
                        self.assertTrue(any(p.startswith((f"{rel}: is a link {where} the brand", out_of_collection))
                                            for p in problems), problems)
                        self.assertEqual(run("build", root, "--out", self.tmp / "dist")[0], 1)
                        self.assertFalse((self.tmp / "dist").exists())
                    finally:
                        shutil.rmtree(root)
                        target = self.tmp / "private"
                        shutil.rmtree(target) if target.is_dir() else target.unlink(missing_ok=True)

    @unittest.skipIf(os.name == "nt", "symbolic links")
    def test_the_build_takes_nothing_through_a_link_the_check_missed(self):
        root = self.fixture()
        loaded, problems = brand.check(root)
        self.assertEqual(problems, [])
        (root / ".env").write_text("private\n")
        (root / "RIGHTS.md").unlink()
        (root / "RIGHTS.md").symlink_to(".env")
        out = self.tmp / "dist"
        out.mkdir()
        with self.assertRaisesRegex(ValueError, "RIGHTS.md: is a link inside the brand"):
            brand.write_release(loaded, root, out, self.tmp)
        self.assertFalse((out / "RIGHTS.md").exists())

    def test_texts_of_the_release_are_neither_empty_nor_placeholders(self):
        texts = ("RIGHTS.md", "LICENSES/LicenseRef-Example-Co-Brand.txt", "LICENSES/LicenseRef-Example-Mascot.txt",
                 "LICENSES/OFL-1.1.txt", "src/fonts/OFL-1.1.txt")
        for rel in texts:
            with self.subTest(rel):
                root = self.fixture()
                try:
                    self.with_font(root)
                    (root / rel).write_text(f"{brand.PLACEHOLDER}: the terms.\n")
                    loaded, problems = brand.check(root)
                    self.assertEqual(problems, [])
                    self.assertEqual([n.level for n in loaded["notes"] if n == f"{rel}: is a placeholder that init wrote"], ["warning"])
                    (root / rel).write_text(" \n")
                    self.assertProblem(root, f"{rel}: is empty")
                finally:
                    shutil.rmtree(root)
        root = self.fixture()  # a text that the release does not take is not looked at
        (root / "LICENSES/MIT.txt").write_text("")
        self.assertEqual(self.problems(root), [])

    def test_input_that_cannot_be_read_is_a_finding(self):
        latin = "Gr\u00fcn".encode("latin-1")
        cases = {
            "src/identity.json: does not parse": lambda root: (root / "src/identity.json").write_bytes(latin),
            "src/identity.json: does not parse ": lambda root: edit_json(
                root / "src/identity.json", lambda d: d.update(name="\ud800")),
            "src/identity.json: does not parse: is nested": lambda root: (root / "src/identity.json").write_text("[" * 200000),
            "src/tokens.json: does not parse": lambda root: (root / "src/tokens.json").write_bytes(latin),
            "src/tokens.json: does not parse ": lambda root: (root / "src/tokens.json").write_text('{"x": 1e999}'),
            "src/tokens.json: is no JSON object": lambda root: (root / "src/tokens.json").write_text("[]"),
            "profiles/x-social.json: does not parse": lambda root: (root / "profiles/x-social.json").write_bytes(latin),
            "VERSION: missing or not a semantic version": lambda root: (root / "VERSION").write_bytes(latin),
            "color.palette.\u00b2: names are lower-case ASCII": lambda root: edit_json(
                root / "src/tokens.json", lambda d: d["color"]["palette"].update({"\u00b2": d["color"]["palette"]["ink"]})),
            "color.palette.teal\n: names are lower-case ASCII": lambda root: edit_json(
                root / "src/tokens.json", lambda d: d["color"]["palette"].update({"teal\n": d["color"]["palette"]["ink"]})),
            # $ of a schema pattern is the end of the text, not the place before a final line break
            "slug: 'example\\n' does not match '^[a-z0-9]+(-[a-z0-9]+)*$'": lambda root: edit_json(
                root / "src/identity.json", lambda d: d.update(slug="example\n")),
        }
        for message, change in cases.items():
            with self.subTest(message):
                root = self.fixture()
                try:
                    change(root)
                    self.assertProblem(root, message.rstrip(" "))
                    code, result = run_json("check", root)
                    self.assertEqual((code, result["ok"]), (1, False))
                finally:
                    shutil.rmtree(root)
        root = self.fixture()
        (root / "CHANGELOG.md").write_bytes(latin)
        self.assertIn("CHANGELOG.md: is not UTF-8; build fails without it", brand.check(root)[0]["notes"])

    def test_binary_files_are_not_read_for_rights(self):
        notice = ("Copy" + "right 2026 Someone").encode()
        self.assertIsNone(brand.rights_marker(b"\x89PNG\r\n\x1a\n\x00" + notice, "images/a.png"))
        self.assertEqual(brand.rights_marker(b"%PDF-1.7\n" + notice, "images/a.pdf"), "Copy" "right 2")
        stream = b"%PDF-1.7\n1 0 obj\n<< /Length 9 >>\nstream\r\n\xff\xc2\xa9 " + notice + b"\nendstream\nendobj\n"
        self.assertIsNone(brand.rights_marker(stream * 2, "images/a.pdf"))
        self.assertEqual(brand.rights_marker(stream + b"% " + notice + b"\n" + stream, "images/a.pdf"), "Copy" "right 2")
        self.assertIsNone(brand.rights_marker(b"OFL " + notice, "fonts/OFL-1.1.txt"))
        self.assertIsNone(brand.rights_marker(notice, "LICENSES/OFL-1.1.txt"))

    def test_an_own_profile_is_checked_even_if_unused(self):
        root = self.fixture()
        (root / "profiles/x-draft.json").write_text('{"name": "x-draft"}')
        self.assertProblem(root, "profiles/x-draft.json: (root): 'outputs' is a required property")

    def test_versions_follow_semver_without_leading_zeros(self):
        root = self.fixture()
        for version in ("01.0.0", "1.00.0", "1.0.07", "1.0", "1.0.0-01", "1.0.0-.."):
            with self.subTest(version):
                (root / "VERSION").write_text(f"{version}\n")
                self.assertProblem(root, "VERSION: missing or not a semantic version")
        (root / "VERSION").write_text("10.0.0-rc.1\n")
        (root / "CHANGELOG.md").write_text("# Changelog\n\n## [10.0.0-rc.1]\n")
        self.assertEqual(self.problems(root), [])
        pay = self.fixture("example-pay")
        for version in ("2.01.0", "2.1.0-01"):
            edit_json(pay / "src/identity.json", lambda d: d["parent"].update(version=version))
            self.assertProblem(pay, f"src/identity.json: parent/version: '{version}' does not match")

    def test_the_identity_file_names_its_schema(self):
        root = self.fixture()
        identity = root / "src/identity.json"
        edit_json(identity, lambda d: (d.pop("$schema"), d.update(slug="Not A Slug")))
        loaded, problems = brand.check(root)
        self.assertEqual([n for n in loaded["notes"] if "$schema" in n], [])  # a file without one follows v1
        self.assertTrue(any("slug: 'Not A Slug' does not match" in p for p in problems), problems)
        self.assertEqual([p for p in problems if "$schema" in p], [], problems)
        later = brand.IDENTITY_ID.replace("/v1/", "/v2/")
        edit_json(identity, lambda d: d.update({"$schema": later}))
        problems = self.problems(root)
        self.assertEqual(problems, ["src/identity.json: follows the identity schema v2; this brand-base reads v1"])
        self.assertIn("Migration", problems[0].hint)
        edit_json(identity, lambda d: d.update({"$schema": "https://example.com/identity.json", "slug": "example"}))
        self.assertEqual(self.problems(root), [
            "src/identity.json: $schema 'https://example.com/identity.json' is not the identity schema"])

    def test_a_release_needs_its_section_in_the_changelog(self):
        root = self.fixture()
        changelog = root / "CHANGELOG.md"
        for heading in ("## [1.0.0] - 2026-01-15", "## [1.0.0]", "## 1.0.0"):
            with self.subTest(heading):
                changelog.write_text(f"# Changelog\n\n## [Unreleased]\n\n{heading}\n\n- First.\n")
                self.assertEqual(brand.check(root)[0]["notes"], [])
        changelog.write_text("# Changelog\n\n## [1.0.0-rc.1]\n\n## [0.9.0]\n")
        brand_, problems = brand.check(root)
        self.assertEqual(problems, [])
        self.assertEqual([(f.level, f) for f in brand_["notes"]],
                         [("warning", "CHANGELOG.md: has no section for version 1.0.0; build fails without it")])
        code, result = run_json("build", root, "--out", self.tmp / "dist")
        self.assertEqual(code, 1)
        error = next(f for f in result["findings"] if f["level"] == "error")
        self.assertEqual((error["where"], error["message"]), ("CHANGELOG.md", "has no section for version 1.0.0"))
        self.assertIn("## [1.0.0]", error["hint"])
        changelog.unlink()
        self.assertEqual(run("build", root, "--out", self.tmp / "dist")[0], 1)

    def test_findings_name_paths_relative_to_the_target(self):
        root = self.fixture()
        edit_json(root / "src/tokens.json", lambda d: d["color"]["palette"].pop("teal"))
        edit_json(root / "src/identity.json", lambda d: d.update(x=1))
        places = {f.where for f in brand.check(root)[1]}
        self.assertIn("src/identity.json", places)
        root = self.fixture("example-pay")
        edit_json(root / "src/identity.json", lambda d: d["parent"].pop("relation"))
        (root / "src/tokens.json").write_text("{")
        self.assertEqual({f.where for f in brand.check(root)[1]}, {"src/identity.json"})
        edit_json(root / "src/identity.json", lambda d: d["parent"].update(relation="sub"))
        self.assertEqual({f.where for f in brand.check(root)[1]} - {"parent external/brand-example"},
                         {"src/tokens.json"})
        # A vendored brand-base inside the target is named relative to it.
        base = Path(shutil.copytree(ROOT / "dist", root / "external/brand-base"))
        (base / "profiles/web-2026.json").write_text("{}\n")
        result = subprocess.run([sys.executable, base / "tools/brand.py", "check", ".", "--json"],
                                capture_output=True, text=True, cwd=root)
        finding = json.loads(result.stdout)["findings"][0]
        self.assertEqual(finding["where"], "external/brand-base")
        self.assertIn("Vendor brand-base into external/brand-base again", finding["hint"])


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
        for name in ("logo-horizontal-black-on-light", "symbol-black-on-light"):
            self.assertIn(f"logo/svg/example-{name}.svg", files)
        for path in ("icons/arrow-right.svg", "icons/check.svg", "patterns/dots.svg",
                     "LICENSES/LicenseRef-Example-Mascot.txt"):
            self.assertIn(path, files)
        for path in ("social/example-avatar-400.png", "LICENSES/LicenseRef-Example-Co-Brand.txt",
                     "REUSE.toml", "favicon/favicon.ico", "favicon/favicon.svg", "favicon/favicon-32.png",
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
        self.assertReuseCompliant(self.dist)
        usage = self.manifest["usage"]
        self.assertEqual(usage["avatar"], "social/example-avatar-400.png")
        self.assertEqual((self.manifest["licence"], self.manifest["copyright"]),
                         ("LicenseRef-Example-Co-Brand", "2026 Example Co"))
        self.assertEqual(self.manifest["fonts"][0]["copyright"], "2026 Example Type Foundry")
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

    def test_own_roles_in_the_release(self):
        css = (self.dist / "tokens/brand.css").read_text()
        for line in ("  --ex-x-link: #0f766e;", "  --ex-focus-on-brand: #fafaf7;", "    --ex-x-link: #5eead4;"):
            self.assertIn(line, css)
        roles = ["text", "brand", "on-brand", "brand-text", "focus", "focus-on-brand", "x-link"]
        self.assertEqual(self.manifest["roles"], {"light": roles, "dark": roles})
        contrast = json.loads((self.dist / "tokens/contrast.json").read_text())
        pairs = [(r["foreground"], r["background"], r["minimum"]) for r in contrast["light"]]
        self.assertEqual(pairs, [("text", "background", 7), ("on-brand", "brand", 4.5),
                                 ("brand-text", "background", 4.5), ("focus", "background", 3.0),
                                 ("focus-on-brand", "brand", 3.0), ("x-link", "background", 4.5)])
        tokens = json.loads((self.dist / "tokens/tokens.json").read_text())
        self.assertEqual(tokens["color"]["role"]["dark"]["x-link"]["$extensions"],
                         {"io.github.openconventions.contrast": {"against": "background", "minimum": 4.5}})

    def test_the_preview_page_loads_only_files_of_the_release(self):
        import html.parser

        page = (self.dist / "preview/index.html").read_text()
        self.assertIn("preview/index.html", self.manifest["files"])
        found = []

        class Links(html.parser.HTMLParser):
            def handle_starttag(self, tag, attrs):
                found.extend(value for name, value in attrs if name in ("src", "href"))

        Links().feed(page)
        self.assertTrue(found)
        for link in found:
            with self.subTest(link):
                self.assertTrue(link.startswith("../") and "://" not in link, link)
                self.assertTrue((self.dist / "preview" / link).resolve().is_file(), link)
        self.assertNotIn("url(", page)
        self.assertNotIn("<script", page)
        for shown in ("logo-horizontal-color-on-light", "--ex-palette-teal", "x-link", "focus-on-brand",
                      "<td>16.72:1</td><td>7:1</td>", "Example Sans", "Collection icons"):
            self.assertIn(shown, page)

    def test_the_preview_page_escapes_every_value(self):
        root = Path(shutil.copytree(FIXTURES / "example-co", Path(self._dist.name) / "escaped"))
        markup = '<script>alert(1)</script>"&'

        def change(d):
            d["name"] = f"Example {markup}"
            d["fonts"][0].update(family=f"Sans {markup}", fallback=f"system-ui, {markup}, url(https://example.com/f)")

        edit_json(root / "src/identity.json", change)
        loaded, problems = brand.check(root)
        self.assertEqual(problems, [])
        extra = {"assets": {f"logo-{markup}": {"svg": "logo/svg/a b.svg", "png": {"64": "x"}, "pdf": "logo/pdf/a.pdf",
                                               "minWidth": 16, "surface": "photo"}},
                 "usage": {"onLight": "logo/svg/a b.svg"}, "collections": {"icons": {"files": [f"icons/{markup}.svg"]}}}
        page = brand.preview_html(loaded, extra, brand.contrast_report(loaded["contexts"], loaded["pairs"]))
        self.assertNotIn("<script", page)
        # A fallback that looks like CSS stays a quoted family name, which loads nothing.
        self.assertIn(",&quot;url(https://example.com/f)&quot;,", page)
        self.assertNotIn("url(", page.replace("&quot;url(https://example.com/f)&quot;", ""))
        self.assertIn("Example &lt;script&gt;alert(1)&lt;/script&gt;&quot;&amp;", page)
        self.assertIn('src="../logo/svg/a%20b.svg"', page)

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

    @unittest.skipIf(os.name == "nt", "symbolic links")
    def test_check_reports_links_in_the_release(self):
        out = self.tmp / "dist"
        shutil.copytree(self.dist, out)
        shutil.copy(out / "RIGHTS.md", self.tmp / "same.md")
        (out / "RIGHTS.md").unlink()
        (out / "RIGHTS.md").symlink_to(self.tmp / "same.md")
        (out / "folder").symlink_to(self.tmp)
        (out / "dead").symlink_to("nowhere")
        code, output = run("build", FIXTURES / "example-co", "--out", out, "--check")
        self.assertEqual(code, 1)
        for text in ("RIGHTS.md: differs from the rebuild", "folder: stray", "dead: stray"):
            self.assertIn(text, output)

    @unittest.skipIf(os.name == "nt", "symbolic links")
    def test_the_release_is_not_written_through_a_link_in_the_brand(self):
        root, outside = self.fixture(), self.tmp / "outside"
        (root / "design").mkdir()
        (root / "src").rename(root / "design/brand")
        (root / "dist").symlink_to(outside)
        outside.mkdir()
        for options in ((), ("--check",), ("--out", root / "dist/other")):
            with self.subTest(options):
                code, result = run_json("build", root, *options)
                self.assertEqual((code, [f["where"] for f in result["findings"]]), (1, ["dist"]))
                self.assertIn("is a symbolic link", result["findings"][0]["message"])
        self.assertEqual(list(outside.iterdir()), [])

    def test_a_build_that_breaks_off_keeps_the_old_release(self):
        out = self.tmp / "dist"
        shutil.copytree(self.dist, out)
        with mock.patch.object(brand.shutil, "copytree", side_effect=OSError(28, "No space left on device", "dist")):
            code, result = run_json("build", FIXTURES / "example-co", "--out", out)
        self.assertEqual((code, result["ok"]), (2, False))
        self.assertIn("No space left on device", result["findings"][0]["message"])
        self.assertEqual(brand.compare_trees(self.dist, out), [])
        self.assertEqual([p.name for p in self.tmp.iterdir()], ["dist"])

    def test_an_artwork_the_renderer_refuses_is_named(self):
        root = self.fixture()
        (root / "src/logo/mascot.svg").write_text(
            f'<svg xmlns="{SVG_NS}" viewBox="0 0 1 100000" role="img"><title>X</title><path fill="#000" d="M0 0h1v9z"/></svg>')
        code, result = run_json("build", root, "--out", self.tmp / "dist")
        [error] = [f for f in result["findings"] if f["level"] == "error"]
        self.assertEqual((code, error["where"]), (1, "src/logo/mascot.svg"))
        self.assertIn("rsvg-convert cannot render it", error["message"])
        self.assertNotIn("install", error["hint"])

    def test_the_manifest_records_the_renderer(self):
        versions = brand.renderer()
        self.assertRegex(versions["rsvg-convert"], r"^[0-9]+\.[0-9]+")
        self.assertEqual(self.manifest["renderer"], versions)

    def test_check_names_a_renderer_change_as_the_cause(self):
        root = self.fixture()
        self.assertEqual(run("build", root)[0], 0)
        manifest = root / "dist/manifest.json"
        edit_json(manifest, lambda d: d.update(renderer={"rsvg-convert": "2.40.0", "cairo": "1.16.0"}))
        code, result = run_json("build", root, "--check")
        self.assertEqual(code, 1)
        cause = result["findings"][0]
        self.assertEqual(cause["where"], "dist/manifest.json")
        self.assertIn("was built with rsvg-convert 2.40.0 with cairo 1.16.0, this build uses "
                      f"rsvg-convert {brand.renderer()['rsvg-convert']}", cause["message"])
        self.assertIn("rsvg-convert", cause["hint"])
        self.assertEqual(result["findings"][1]["where"], "dist/manifest.json")  # the difference itself
        edit_json(manifest, lambda d: d.pop("renderer"))  # a release built before the record: no cause
        code, result = run_json("build", root, "--check")
        self.assertNotIn("was built with", json.dumps(result))

    def test_build_refuses_to_replace_a_folder_that_is_no_release(self):
        out = self.tmp / "notes"
        out.mkdir()
        (out / "keep.txt").write_text("keep\n")
        def refused(target, text):
            code, output = run("build", FIXTURES / "example-co", "--out", target)
            self.assertEqual(code, 1, output)
            self.assertIn(text, output)

        refused(out, "is not empty and holds no release")
        self.assertTrue((out / "keep.txt").is_file())
        (out / "manifest.json").write_text('{"name": "example-co/other", "version": "1.0.0", "files": {}}\n')
        refused(out, "holds the release 'example-co/other'")
        self.assertTrue((out / "keep.txt").is_file())
        (self.tmp / "file").write_text("keep\n")
        refused(self.tmp / "file", "is not a folder")
        (self.tmp / "link").symlink_to(out)
        refused(self.tmp / "link", "symbolic link")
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
        code, out = run("check", root)
        self.assertIn("note: deviations.symbol: Example Pay shows the symbol of its parent", out)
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

    def test_a_file_of_the_parent_keeps_its_rights(self):
        root = self.vendored_child()
        folder = "external/brand-example/logo/svg"
        edit_json(root / "src/identity.json", lambda d: d.update(web={
            "profile": "web-2026", "favicon": f"{folder}/example-x-mascot-color-on-light.svg",
            "appIcon": f"{folder}/example-symbol-color-on-light.svg"}, copyright="2026 Example Pay"))
        self.assertEqual(self.problems(root), [])
        code, output = run("build", root, "--out", self.tmp / "dist")
        self.assertEqual(code, 0, output)
        rights = json.loads((self.tmp / "dist/manifest.json").read_text())["rights"]
        self.assertEqual(rights["favicon/favicon.svg"]["licence"], "LicenseRef-Example-Mascot")
        self.assertEqual(rights["app/web/icon.svg"], {"licence": "LicenseRef-Example-Co-Brand", "copyright": "2026 Example Co"})
        self.assertTrue((self.tmp / "dist/LICENSES/LicenseRef-Example-Mascot.txt").is_file())
        self.assertReuseCompliant(self.tmp / "dist")
        (root / ".env").write_text("private\n")  # the brand's own text comes first, so it is checked too
        (root / "LICENSES/LicenseRef-Example-Mascot.txt").symlink_to("../.env")
        self.assertProblem(root, "LICENSES/LicenseRef-Example-Mascot.txt: is a link inside the brand")

    def test_one_licence_name_has_one_text(self):
        root = self.vendored_child()
        text = root / "LICENSES/LicenseRef-Example-Co-Brand.txt"
        given = text.read_text()
        text.write_text("Other terms.\n")
        self.assertEqual(self.problems(root), [])  # nothing of the parent is used under this name
        edit_json(root / "src/identity.json", lambda d: d.update(web={
            "profile": "web-2026", "favicon": "external/brand-example/logo/svg/example-symbol-color-on-light.svg"}))
        self.assertProblem(root, "LICENSES/LicenseRef-Example-Co-Brand.txt: differs from")
        self.assertEqual(run("build", root, "--out", self.tmp / "dist")[0], 1)
        text.write_bytes(given.replace("\n", " \r\n").encode() + b"\r\n\n")  # only white space at the end
        self.assertEqual(self.problems(root), [])

    def test_two_texts_of_a_listed_licence_are_a_warning(self):
        parent, vendored = self.fixture(), self.tmp / "vendored"
        edit_json(parent / "src/identity.json", lambda d: d["assets"][2].update(licence="CC-BY-4.0"))
        (parent / "LICENSES/CC-BY-4.0.txt").write_text("Creative Commons Attribution 4.0\n")
        self.assertEqual(run("build", parent, "--out", vendored)[0], 0)
        root = self.fixture("example-pay")
        shutil.copytree(vendored, root / "external/brand-example")
        (root / "LICENSES/CC-BY-4.0.txt").write_text("CC BY 4.0, another form\n")
        edit_json(root / "src/identity.json", lambda d: d.update(web={
            "profile": "web-2026", "favicon": "external/brand-example/logo/svg/example-symbol-color-on-light.svg"}))
        loaded, problems = brand.check(root)
        self.assertEqual(problems, [])
        self.assertEqual([n.level for n in loaded["notes"] if n.startswith("LICENSES/CC-BY-4.0.txt: differs from")], ["warning"])

    def test_inherited_fonts_keep_the_terms_of_the_parent(self):
        parent = self.fixture()
        self.with_font(parent)
        edit_json(parent / "src/identity.json", lambda d: d["fonts"][1].update(licence="LicenseRef-Example-Font"))
        (parent / "src/fonts/OFL-1.1.txt").rename(parent / "src/fonts/LicenseRef-Example-Font.txt")
        root = self.fixture("example-pay")
        self.assertEqual(run("build", parent, "--out", root / "external/brand-example")[0], 0)
        self.assertEqual(self.problems(root), [])
        (root / "LICENSES/LicenseRef-Example-Font.txt").write_text("Other terms.\n")
        self.assertProblem(root, "LICENSES/LicenseRef-Example-Font.txt: differs from")

    @unittest.skipIf(os.name == "nt", "symbolic links")
    def test_a_parent_behind_a_link_is_refused(self):
        root = self.vendored_child()
        (root / "external").rename(self.tmp / "elsewhere")
        (root / "external").symlink_to(self.tmp / "elsewhere")
        self.assertProblem(root, "external: is a link out of the brand")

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

    def test_an_endorsed_brand_inherits_only_fonts(self):
        root = self.vendored_child()
        shutil.copy(FIXTURES / "example-co/src/tokens.json", root / "src/tokens.json")
        edit_json(root / "src/identity.json", lambda d: d["parent"].update(relation="endorsed"))
        loaded, problems = brand.check(root)
        self.assertEqual(problems, [])
        self.assertFalse(loaded["tokens_merged"])
        self.assertEqual(loaded["fonts"], self.manifest["fonts"])

    def test_a_parent_of_a_newer_brand_base(self):
        root = self.vendored_child()
        manifest = root / "external/brand-example/manifest.json"
        (root / "external/brand-example/SHA256SUMS").unlink()  # it names the hash of the manifest

        def newer(version):
            def change(data):
                data["standard"]["version"] = version
                data["newField"] = data["brand"]["newField"] = data["usage"]["newOptional"] = "x"
                data["roles"]["print"] = ["text"]
            edit_json(manifest, change)
            loaded, problems = brand.check(root)
            return [n for n in loaded["notes"] if "newer than this" in n], problems

        warnings, problems = newer("0.99.0")  # unknown fields are ignored, a newer version is a warning
        self.assertEqual((len(warnings), problems), (1, []))
        warnings, problems = newer("99.0.0")
        self.assertEqual(warnings, [])
        self.assertIn("was built with brand-base 99.0.0, newer than this", problems[0])
        edit_json(manifest, lambda d: d["usage"].pop("onLight"))  # what this version needs stays required
        self.assertProblem(root, "usage: 'onLight' is a required property")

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
        manifest.write_text('{"name": "example-co/brand", "version": "1.0.0", "files": {}, "x": NaN}\n')
        self.assertProblem(root, "parent external/brand-example: manifest.json does not parse")
        manifest.write_text('{"name": "example-co/brand", "version": "1.0.0", "files": {}}\n')
        self.assertProblem(root, "manifest.json: (root): 'brand' is a required property")


class FindingsTest(Case):
    def test_check_reports_findings_as_json_with_hints(self):
        code, result = run_json("check", FIXTURES / "example-co")
        self.assertEqual((code, result["ok"], result["command"], result["tool"]), (0, True, "check", "brand.py"))
        self.assertEqual(result["version"], brand.base_version())
        self.assertEqual(result["findings"], [])
        root = self.fixture()
        edit_json(root / "src/tokens.json", lambda d: d["color"]["role"]["light"]["brand-text"]
                  .update({"$value": "{color.palette.mint}"}))
        (root / "src/logo/symbol.svg").write_text((root / "src/logo/symbol.svg").read_text()
                                                  .replace("</svg>", "<script>alert(1)</script></svg>"))
        code, result = run_json("check", root)
        self.assertEqual((code, result["ok"]), (1, False))
        errors = [f for f in result["findings"] if f["level"] == "error"]
        self.assertTrue(errors and all(f.get("hint") for f in errors), errors)
        contrast = next(f for f in errors if f["where"] == "contrast")
        self.assertIn("color.role.light.brand-text", contrast["hint"])
        self.assertIn("has 1.41:1 and needs at least 4.5:1", contrast["hint"])
        script = next(f for f in errors if "script" in f["message"])
        self.assertEqual(script["where"], "src/logo/symbol.svg")
        self.assertIn("Remove the <script> from src/logo/symbol.svg, or export it again as plain SVG", script["hint"])

    def test_notes_and_text_output(self):
        root = self.fixture("example-pay")
        shutil.copytree(FIXTURES / "example-co", self.tmp / "co")
        self.assertEqual(run("build", self.tmp / "co", "--out", root / "external/brand-example")[0], 0)
        code, result = run_json("check", root)
        self.assertEqual(code, 0)
        self.assertEqual(result["findings"], [{"level": "note", "where": "deviations.symbol",
                                               "message": "Example Pay shows the symbol of its parent brand Example Co."}])
        code, out = run("check", root)
        self.assertIn("note: deviations.symbol: Example Pay shows", out)
        self.assertTrue(out.endswith(f"check: {root}: ok\n"))
        (root / "VERSION").write_text("1.0\n")  # the text form of the tooling contract: level and hint
        code, out, err = run_streams("check", root)
        self.assertIn("error: VERSION: missing or not a semantic version\n  hint: Write a semantic version", err)
        self.assertEqual(out, f"check: {root}: 1 problem(s)\n")  # findings to stderr, the summary to stdout
        self.assertEqual(brand.SEMVER, oc_release.SEMVER)

    def test_build_reports_json_and_exit_codes(self):
        code, result = run_json("build", FIXTURES / "example-co", "--out", self.tmp / "dist")
        self.assertEqual((code, result["ok"], result["command"]), (0, True, "build"))
        code, result = run_json("build", FIXTURES / "example-co", "--out", self.tmp / "dist", "--check")
        self.assertEqual((code, result["findings"]), (0, []))
        (self.tmp / "dist/tokens/brand.css").write_text("changed\n")
        code, result = run_json("build", FIXTURES / "example-co", "--out", self.tmp / "dist", "--check")
        self.assertEqual(code, 1)
        self.assertEqual(result["findings"][0]["where"], f"{self.tmp / 'dist'}/tokens/brand.css")
        self.assertIn("brand.py build", result["findings"][0]["hint"])
        with mock.patch.object(brand.shutil, "which", return_value=None):  # the tool cannot run: 2
            code, result = run_json("build", FIXTURES / "example-co", "--out", self.tmp / "other")
        self.assertEqual((code, result["ok"]), (2, False))
        self.assertIn("rsvg-convert not found", result["findings"][0]["message"])
        code, out = run("check")  # a usage error is a finding with exit code 2, also with --json
        self.assertEqual(code, 2)
        self.assertIn("brand.py check: the following arguments are required: brand_dir", out)
        code, result = run_json("check")
        self.assertEqual((code, result["ok"], result["command"]), (2, False, "check"))
        self.assertIn("required: brand_dir", result["findings"][0]["message"])


    def test_whatever_goes_wrong_is_one_findings_object(self):
        with mock.patch.object(brand, "check", side_effect=RuntimeError("surprise")):
            with contextlib.redirect_stderr(io.StringIO()):
                code, result = run_json("check", FIXTURES / "example-co")
        self.assertEqual((code, result["ok"]), (2, False))
        self.assertIn("internal fault, RuntimeError: surprise", result["findings"][0]["message"])
        with mock.patch.object(brand, "check", side_effect=PermissionError(13, "Permission denied", "src/tokens.json")):
            code, out, err = run_streams("check", FIXTURES / "example-co")
        self.assertEqual(code, 2)
        self.assertIn("Permission denied: 'src/tokens.json'", err)
        self.assertNotIn("Traceback", err)
        (self.tmp / "file").write_text("x")
        for command in (("check",), ("build",), ("init", "--licence", "MIT", "--copyright", "2026 Example Co")):
            code, result = run_json(command[0], self.tmp / "file", *command[1:])
            self.assertEqual(code, 2)
            self.assertIn("is not a folder", result["findings"][0]["message"])

    @unittest.skipUnless(sys.platform == "linux", "file names that are not UTF-8")
    def test_a_file_name_that_is_not_utf8_is_printed(self):
        root = self.fixture()
        (root / os.fsdecode(b"src/icons/gr\xfcn.svg")).write_text("x")
        result = subprocess.run([sys.executable, ROOT / "tools/brand.py", "check", root, "--json"], capture_output=True)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("names are lower-case ASCII", json.loads(result.stdout.decode("utf-8"))["findings"][0]["message"])


class InitTest(Case):
    CHOICE = ("--licence", "LicenseRef-Example-Brand", "--copyright", "2026 Example Co")

    def init(self, *options, target=None):
        target = target or self.tmp / "brand"
        code, result = run_json("init", target, *self.CHOICE, *options)
        self.assertEqual(code, 0, result)
        return target

    def assertBuilds(self, root, out):
        code, result = run_json("check", root)
        self.assertEqual((code, result["ok"]), (0, True), result)
        warnings = [f for f in result["findings"] if f["level"] == "warning"]
        self.assertTrue(warnings and all("placeholder" in f["message"] and f["hint"] for f in warnings))
        self.assertFalse([f for f in result["findings"] if f["level"] == "error"])
        code, result = run_json("build", root)
        self.assertEqual(code, 0, result)
        manifest = json.loads((out / "manifest.json").read_text())
        self.assertEqual(oc_release.verify(out), [])
        return manifest

    def test_a_new_brand_checks_and_builds_at_once(self):
        root = self.init("--name", "Example Field", "--slug", "example-field")
        manifest = self.assertBuilds(root, root / "dist")
        self.assertEqual(manifest["brand"], {"slug": "example-field", "name": "Example Field", "cssPrefix": "ef"})
        self.assertEqual(manifest["version"], "0.1.0")
        self.assertEqual((manifest["licence"], manifest["copyright"]), ("LicenseRef-Example-Brand", "2026 Example Co"))
        self.assertEqual(sorted(manifest["assets"]), ["logo-horizontal-color-on-light", "symbol-color-on-light"])
        self.assertIn("favicon/favicon.ico", manifest["files"])
        self.assertNotIn("dark", json.loads((root / "dist/tokens/contrast.json").read_text()))
        for svg in (root / "src").rglob("*.svg"):
            self.assertIn("<title>Placeholder of brand.py init", svg.read_text())
        self.assertIn("Placeholder of brand.py init", (root / "README.md").read_text())
        self.assertIn('precedence = "closest"', (root / "REUSE.toml").read_text())
        self.assertReuseCompliant(root)

    def test_a_dark_context_and_a_known_licence(self):
        root = self.init("--dark", "--licence", "Apache-2.0", "--copyright", "2026 Example Co")
        self.assertBuilds(root, root / "dist")
        self.assertIn("dark", json.loads((root / "dist/tokens/contrast.json").read_text()))
        self.assertEqual((root / "LICENSES/Apache-2.0.txt").read_bytes(),
                         (brand.BASE / "LICENSES/Apache-2.0.txt").read_bytes())
        other = self.init("--licence", "MIT", target=self.tmp / "other")
        self.assertIn("https://spdx.org/licenses/MIT.html", (other / "LICENSES/MIT.txt").read_text())

    def test_placeholder_licence_texts(self):
        # A LicenseRef-… has no text on spdx.org: its placeholder asks for the organisation's terms.
        root = self.init()
        text = (root / "LICENSES/LicenseRef-Example-Brand.txt").read_text()
        self.assertIn("Placeholder of brand.py init", text)
        self.assertNotIn("spdx.org", text)
        self.assertIn("Replace the terms in `LICENSES/LicenseRef-Example-Brand.txt` and the summary",
                      (root / "README.md").read_text())
        # A licence text that is already there is kept and is no placeholder, for init and for check.
        kept = self.tmp / "kept"
        (kept / "LICENSES").mkdir(parents=True)
        (kept / "LICENSES/LicenseRef-Example-Brand.txt").write_text("All rights reserved.\n")
        code, result = run_json("init", kept, *self.CHOICE, "--force")
        self.assertEqual(code, 0, result)
        self.assertEqual([(f["level"], f["message"]) for f in result["findings"]
                          if f["where"] == "LICENSES/LicenseRef-Example-Brand.txt"], [("note", "exists and was kept")])
        self.assertEqual((kept / "LICENSES/LicenseRef-Example-Brand.txt").read_text(), "All rights reserved.\n")
        self.assertIn("3. Replace the summary in `RIGHTS.md`.", (kept / "README.md").read_text())
        code, result = run_json("check", kept)
        self.assertEqual(code, 0, result)
        self.assertFalse([f for f in result["findings"] if f["where"].startswith("LICENSES/")])

    def test_an_embedded_brand(self):
        product = self.tmp / "website"
        product.mkdir()
        (product / "index.html").write_text("<!doctype html>\n")
        (product / "RIGHTS.md").write_text("# Rights of the website\n")
        root = self.init("--embedded", "--slug", "example-web", target=product)
        self.assertEqual((product / "RIGHTS.md").read_text(), "# Rights of the website\n", "never overwritten")
        self.assertEqual((product / "design/VERSION").read_text(), "0.1.0\n")
        self.assertFalse((product / "VERSION").exists())
        self.assertTrue((product / "design/brand/identity.json").is_file())
        self.assertFalse((product / "scripts/release").exists())  # released with the product
        manifest = self.assertBuilds(root, product / "dist/brand")
        self.assertIn("logo/svg/example-web-logo-horizontal-color-on-light.svg", manifest["files"])

    def test_init_never_overwrites(self):
        root = self.init()
        code, result = run_json("init", root, *self.CHOICE)
        self.assertEqual(code, 1)
        self.assertIn("--force", result["findings"][0]["hint"])
        (root / "src/web/favicon.svg").unlink()
        (root / "VERSION").write_text("2.0.0\n")
        code, result = run_json("init", root, *self.CHOICE, "--force")
        self.assertEqual(code, 0)
        self.assertTrue((root / "src/web/favicon.svg").is_file())
        self.assertEqual((root / "VERSION").read_text(), "2.0.0\n")
        self.assertIn({"level": "note", "where": "VERSION", "message": "exists and was kept"}, result["findings"])

    @unittest.skipIf(os.name == "nt", "symbolic links")
    def test_init_writes_nothing_through_a_link(self):
        outside = self.tmp / "outside"
        outside.mkdir()
        for name, options in (("src", ()), ("LICENSES", ()), ("scripts", ()), ("design", ("--embedded",)), ("design/brand", ("--embedded",))):
            with self.subTest(name):
                root = self.tmp / name.replace("/", "-")
                (root / name).parent.mkdir(parents=True)
                (root / name).symlink_to(outside)
                code, result = run_json("init", root, *self.CHOICE, "--force", *options)
                self.assertEqual((code, [f["where"] for f in result["findings"]]), (1, [name]))
                self.assertEqual(list(outside.iterdir()), [])
                self.assertEqual([p for p in root.rglob("*") if p.is_file()], [])  # nothing half written

    def test_init_with_a_file_in_the_way(self):
        root = self.tmp / "brand"
        root.mkdir()
        (root / "src").write_text("a file\n")
        code, result = run_json("init", root, *self.CHOICE, "--force")
        self.assertEqual((code, [(f["where"], f["message"]) for f in result["findings"]]), (1, [("src", "is no folder")]))
        (root / "src").unlink()
        (root / "AGENTS.md").write_bytes("Gr\u00fcn".encode("latin-1"))
        code, result = run_json("init", root, *self.CHOICE, "--force")
        self.assertEqual(code, 0, result)
        self.assertIn("is not UTF-8 and was kept", str(result["findings"]))
        self.assertEqual((root / "AGENTS.md").read_bytes(), "Gr\u00fcn".encode("latin-1"))

    def test_init_follows_vendoring(self):
        root = self.tmp / "brand"
        (root / ".git").mkdir(parents=True)
        shutil.copytree(ROOT / "dist", root / "external/brand-base")
        for name in ("vendir.yml", "vendir.lock.yml"):
            (root / name).write_text("directories: []\n")
        self.init("--name", "Example Co", "--slug", "example-co", target=root)
        self.assertBuilds(root, root / "dist")
        self.assertEqual((root / "vendir.yml").read_text(), "directories: []\n")

    def test_init_makes_no_licence_choice(self):
        for missing in ("--licence", "--copyright"):
            with self.subTest(missing):
                options = list(self.CHOICE)
                del options[options.index(missing): options.index(missing) + 2]
                code, out = run("init", self.tmp / "brand", *options)
                self.assertEqual(code, 2)
                self.assertIn(f"the following arguments are required: {missing}", out)
        self.assertFalse((self.tmp / "brand").exists())

    def test_init_refuses_invalid_options(self):
        code, result = run_json("init", self.tmp / "brand", "--slug", "Not A Slug", "--licence", "two words",
                                "--copyright", "2026 Example Co")
        self.assertEqual(code, 1)
        self.assertTrue(all(f["hint"] for f in result["findings"]))
        self.assertFalse((self.tmp / "brand").exists())

    def test_init_writes_the_release_files_of_an_organisation(self):
        root = self.init("--release", "example-co/brand-assets")
        self.assertEqual(json.loads((root / "src/identity.json").read_text())["release"], "example-co/brand-assets")
        self.assertEqual(json.loads((root / "src/identity.json").read_text())["$schema"], brand.IDENTITY_ID)
        self.assertIsNone(brand.changelog_problem(root / "CHANGELOG.md", "0.1.0"))
        self.assertEqual((root / ".gitattributes").read_text(), brand.oc_tools.GITATTRIBUTES)
        agents = (root / "AGENTS.md").read_text()
        self.assertIn("## Commands", agents)
        self.assertIn("`python3 external/brand-base/tools/brand.py build .` – builds the release of the brand "
                      "into `dist/`.", agents)
        reuse = tomllib.loads((root / "REUSE.toml").read_text())["annotations"][0]["path"]
        self.assertEqual(set(reuse) >= {"CHANGELOG.md", "AGENTS.md", ".gitattributes", "README.md", "VERSION"}, True)
        for path in root.rglob("*"):
            if path.is_file():
                self.assertNotIn(b"\r\n", path.read_bytes(), path)
        manifest = self.assertBuilds(root, root / "dist")
        self.assertEqual(manifest["name"], "example-co/brand-assets")
        script = root / "scripts/release"
        self.assertTrue(os.access(script, os.X_OK))
        self.assertIn("external/brand-base/tools/oc_publish.py . --title", script.read_text())
        self.assertIn("`scripts/release` – makes the release", agents)
        self.assertIn("scripts/release", reuse)

    def test_init_with_a_stacked_logo_or_a_crest(self):
        for layout, name, aspect in (("stacked", "logo-stacked-color-on-light", 1), ("none", "logo-color-on-light", 1)):
            with self.subTest(layout):
                root = self.init("--layout", layout, target=self.tmp / layout)
                manifest = self.assertBuilds(root, root / "dist")
                self.assertEqual(manifest["assets"][name]["aspect"], aspect)
                self.assertNotIn("logo-horizontal-color-on-light", manifest["assets"])
        self.assertEqual(run("init", self.tmp / "other", *self.CHOICE, "--layout", "round")[0], 2)

    def test_init_adds_the_commands_to_an_existing_agents_md(self):
        cases = {
            "without": ("# AGENTS.md – brand\n\nRead `.agents/handbook.md` first.\n",
                        "Read `.agents/handbook.md` first.\n\n## Commands\n\n- `python3"),
            "with": ("# AGENTS.md\n\n## Commands\n\n- `vendir sync` – vendors.\n\n## Hard rules\n\n- One.\n",
                     "- `vendir sync` – vendors.\n- `python3 external/brand-base/tools/brand.py check .`"),
        }
        for case, (before, expected) in cases.items():
            with self.subTest(case):
                root = self.tmp / case
                root.mkdir()
                (root / "AGENTS.md").write_text(before)
                self.init("--force", target=root)
                after = (root / "AGENTS.md").read_text()
                self.assertIn(expected, after)
                self.assertEqual(after.count("brand.py build . --check"), 1)
                self.assertTrue(after.endswith("\n") and not after.endswith("\n\n"), after)
                self.assertNotIn("AGENTS.md", tomllib.loads((root / "REUSE.toml").read_text())["annotations"][0]["path"])
                self.init("--force", target=root)  # once only
                self.assertEqual((root / "AGENTS.md").read_text(), after)
        self.assertIn("## Hard rules\n\n- One.\n", (self.tmp / "with/AGENTS.md").read_text())

    def test_output_is_utf8_on_every_platform(self):
        target = self.tmp / "marke-grün"
        result = subprocess.run([sys.executable, ROOT / "tools/brand.py", "init", target, *self.CHOICE,
                                 "--name", "Grün", "--json"], capture_output=True,
                                env=dict(os.environ, PYTHONIOENCODING="ascii"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("marke-grün", json.loads(result.stdout.decode("utf-8"))["target"])


class BaseReleaseTest(unittest.TestCase):
    @unittest.skipIf(os.name == "nt", "symbolic links")
    def test_scripts_build_takes_nothing_through_a_link(self):
        script = importlib.machinery.SourceFileLoader("build_script", str(ROOT / "scripts/build"))
        module = importlib.util.module_from_spec(importlib.util.spec_from_loader("build_script", script))
        script.exec_module(module)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / "private").write_text("private\n")
            (root / "spec").mkdir()
            (root / "spec/a.md").symlink_to("../private")
            with mock.patch.object(module, "ROOT", root):
                with self.assertRaisesRegex(SystemExit, "spec/a.md is a symbolic link"):
                    module.read_source(root / "spec/a.md")
                self.assertEqual(module.read_source(root / "private"), b"private\n")

    def test_the_vendored_pipeline_runs_and_stays_intact(self):
        dist = ROOT / "dist"
        result = subprocess.run([sys.executable, dist / "tools/brand.py", "check", FIXTURES / "example-co"],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(oc_release.verify(dist), [])
        self.assertEqual(json.loads((dist / "manifest.json").read_text())["executable"], ["tools/brand.py"])

    def test_the_release_carries_its_licences(self):
        dist = ROOT / "dist"
        for licence in ("Apache-2.0", "CC-BY-4.0"):
            self.assertEqual((dist / f"LICENSES/{licence}.txt").read_bytes(),
                             (ROOT / f"LICENSES/{licence}.txt").read_bytes())
        reuse = tomllib.loads((dist / "REUSE.toml").read_text())
        holder = "2026 Open Conventions contributors"
        self.assertEqual(reuse["annotations"], [
            {"path": "**", "SPDX-FileCopyrightText": holder, "SPDX-License-Identifier": "Apache-2.0"},
            {"path": ["CHANGELOG.md", "spec/**", "docs/**"], "SPDX-FileCopyrightText": holder,
             "SPDX-License-Identifier": "CC-BY-4.0"}])
        Case.assertReuseCompliant(self, dist)

    def test_the_release_carries_its_documentation(self):
        dist = ROOT / "dist"
        for rel in ("VERSION", "CHANGELOG.md", "spec/README.md", "spec/designers.md", "spec/release.md"):
            # The links into external/common/spec/ of the repository go to spec/common/ of the release.
            source = (ROOT / rel).read_bytes().replace(b"../external/common/spec/", b"common/")
            self.assertEqual((dist / rel).read_bytes(), source, rel)
        for rel in ("spec/common/releases.md", "spec/common/tooling.md"):
            self.assertIn(b"> Copy of `spec/", (dist / rel).read_bytes(), rel)
        # The documentation of the reference tool, with its links to common into spec/common/.
        source = (ROOT / "docs/reference-tool.md").read_bytes()
        self.assertEqual((dist / "docs/reference-tool.md").read_bytes(),
                         source.replace(b"../external/common/spec/", b"../spec/common/"))
        self.assertEqual((dist / "VERSION").read_text().strip(), json.loads((dist / "manifest.json").read_text())["version"])

    def test_no_file_of_the_release_states_rights_of_its_own(self):
        dist = ROOT / "dist"
        found = {p.relative_to(dist).as_posix(): brand.rights_marker(p.read_bytes(), p.relative_to(dist).as_posix())
                 for p in dist.rglob("*") if p.is_file()}
        self.assertEqual({rel: marker for rel, marker in found.items() if marker}, {})

    def test_the_vendored_pipeline_verifies_itself(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(shutil.copytree(ROOT / "dist", Path(tmp) / "brand-base"))
            profile = base / "profiles/web-2026.json"
            profile.write_text(profile.read_text().replace('"width": 180, "height": 180',
                                                           '"width": 18, "height": 18'))
            result = subprocess.run([sys.executable, base / "tools/brand.py", "check", FIXTURES / "example-co"],
                                    capture_output=True, text=True)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("profiles/web-2026.json: content differs from the manifest", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_the_release_validates_findings_offline(self):
        dist = ROOT / "dist"
        shipped = dist / "schemas/common/v1/findings.schema.json"
        self.assertEqual(shipped.read_bytes(),
                         (ROOT / "external/common/schemas/v1/findings.schema.json").read_bytes())
        result = subprocess.run([sys.executable, dist / "tools/brand.py", "check", FIXTURES / "example-co", "--json"],
                                capture_output=True, text=True)
        schema = json.loads(shipped.read_text())
        Draft202012Validator(schema, registry=Registry().with_resources([(schema["$id"], Resource.from_contents(schema))])
                             ).validate(json.loads(result.stdout))

    def test_the_release_validates_brand_manifests_offline(self):
        dist = ROOT / "dist"
        shipped = json.loads((dist / "schemas/common/v1/manifest.schema.json").read_text())
        vendored = json.loads((ROOT / "external/common/schemas/v1/manifest.schema.json").read_text())
        self.assertEqual(shipped, vendored)
        self.assertEqual(shipped["$id"], "https://openconventions.github.io/common/schemas/v1/manifest.schema.json")
        with tempfile.TemporaryDirectory() as tmp:  # the build validates the manifest it writes
            result = subprocess.run(
                [sys.executable, dist / "tools/brand.py", "build", FIXTURES / "example-co", "--out", Path(tmp) / "d"],
                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
