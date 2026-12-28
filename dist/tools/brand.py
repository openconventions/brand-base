#!/usr/bin/env python3
"""The brand pipeline of Open Conventions: checks a brand and builds its release.

Usage:
    brand.py init <brand-dir> --licence L --copyright C [--slug S] [--name N] [--css-prefix P]
                              [--release R] [--layout horizontal|stacked|none] [--dark]
                              [--embedded] [--force] [--json]
    brand.py check <brand-dir> [--json]
    brand.py build <brand-dir> [--out <dist>] [--check] [--json]

<brand-dir> is the root of a brand. It holds src/identity.json with tokens.json next to it,
VERSION, CHANGELOG.md, RIGHTS.md, LICENSES/<licence>.txt and own platform profiles in
profiles/x-<name>.json. A brand of the placement "embedded" keeps identity.json, tokens.json and its
profiles/ in design/brand/ of its product and takes its version from design/VERSION, next to
design/CHANGELOG.md; RIGHTS.md and LICENSES/ stay at the product's root. Paths in the identity file
are relative to <brand-dir>. `build` writes to <brand-dir>/dist/, or to the
product's dist/brand/ for an embedded brand, unless --out names another folder. `build --check`
rebuilds into a temporary folder and compares it with <dist> byte for byte.

Findings and exit codes follow the tooling contract of common (spec/tooling.md); with
--json a command prints them as one JSON object. Needs Python 3.11+ with jsonschema 4.18+ and
rsvg-convert (librsvg).
"""

import sys

if __name__ == "__main__":  # findings, file names and brand names are UTF-8 on every platform
    for _stream in (sys.stdout, sys.stderr):
        _stream.reconfigure(encoding="utf-8", errors="backslashreplace")  # a file name may be no UTF-8

import hashlib
import html
import io
import json
import math
import os
import posixpath
import re
import shutil
import struct
import subprocess
import tempfile
import traceback
import xml.etree.ElementTree as ET
import xml.parsers.expat
import urllib.parse
import zipfile
import zlib
from pathlib import Path

try:
    from jsonschema import Draft202012Validator, FormatChecker
    from referencing import Registry, Resource
except ImportError as missing:  # the tool cannot run: exit code 2, in the findings format with --json
    message = f"{missing.name} not found; brand.py needs Python 3.11 or later with jsonschema 4.18 or later"
    _base = Path(__file__).resolve().parent.parent
    try:
        _version = json.loads((_base / "manifest.json").read_text(encoding="utf-8"))["version"]
    except (OSError, ValueError, KeyError):
        _version = (_base / "VERSION").read_text(encoding="utf-8").strip()
    hint = "Enter the dev shell, or install it into a virtual environment: `pip install 'jsonschema>=4.18'`."
    if "--json" in sys.argv:
        print(json.dumps({"tool": "brand.py", "version": _version, "command": next(iter(sys.argv[1:2]), ""),
                          "target": next(iter(sys.argv[2:3]), ""), "ok": False,
                          "findings": [{"level": "error", "where": "brand.py", "message": message, "hint": hint}]}))
    else:
        print(f"brand.py: {message}. {hint}", file=sys.stderr)
    sys.exit(2)

TOOLS = Path(__file__).resolve().parent
BASE = TOOLS.parent
sys.dont_write_bytecode = True  # a vendored release must stay exactly as its manifest lists it
for _lib in (TOOLS, BASE / "external" / "common" / "tools"):
    if (_lib / "oc_release.py").is_file():
        sys.path.insert(0, str(_lib))
        break
import oc_publish  # noqa: E402
import oc_release  # noqa: E402
import oc_tools  # noqa: E402

STANDARD = "openconventions/brand-base"
SCHEMAS = BASE / "schemas" / "v1"
PROFILES = BASE / "profiles"
# The placement of a brand: "separate" in a repository of its own, "embedded" in its product.
SEPARATE, EMBEDDED = "src/identity.json", "design/brand/identity.json"
IDENTITY_ID = "https://openconventions.github.io/brand-base/schemas/v1/identity.schema.json"
IDENTITY_IDS = re.compile(r"https://openconventions\.github\.io/brand-base/schemas/(v[0-9]+)/identity\.schema\.json")
IDENTITY_FILES = (SEPARATE, EMBEDDED)
EPOCH = "315532800"  # 1980-01-01, the date of the release archive and of every PDF

NAME_PARTS = ("kind", "layout", "addition", "treatment", "surface")  # values: identity.schema.json
DEFAULT_SHAPES = {"wide": [640, 1280, 2560], "square": [256, 512, 1024]}
WIDE = 2.5
USAGE = ("favicon", "appIcon", "maskable", "onLight", "onDark", "avatar", "openGraph", "print")
WEB_SOURCES = ("favicon", "appIcon", "maskable", "monochrome")
# Optional colours of the web app manifest, each a palette colour; the defaults are the light
# context's brand and background roles (spec/identity.md).
WEB_COLOURS = {"themeColor": ("theme_color", "brand"), "backgroundColor": ("background_color", "background")}
# The recommended variants (spec/assets.md); check notes the missing ones unless deviations names
# the reason.
RECOMMENDED_KINDS = ("logo", "symbol")  # each in these treatments (spec/assets.md)
RECOMMENDED_TREATMENTS = ("color", "black", "white")
COLLECTION_KINDS = ("icons", "patterns", "images", "office")
# What the build writes itself; a platform profile may not write there.
# Compared in lower case, so a case-insensitive file system cannot mix them up.
RESERVED_DIRS = {"logo", "tokens", "fonts", "licenses", "preview", *COLLECTION_KINDS}
RESERVED_FILES = {oc_release.MANIFEST, oc_release.SUMS.lower(), "rights.md", "reuse.toml"}
# These patterns end with \Z: in Python, $ also matches before a final line break.
COLLECTION_NAME = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*(\.[a-z0-9]+(-[a-z0-9]+)*)*\Z")
CONTEXTS = ("light", "dark")
ROLES = ("text", "brand", "on-brand", "brand-text", "focus")  # required in every context
FOCUS_ON_BRAND = "focus-on-brand"  # optional: focus shown on the brand fill
# The contrast pair of each role and its minimum (WCAG 2.2): text 1.4.3, focus 1.4.11 and 2.4.13
# against the colours the indicator touches. A brand may raise a minimum, never lower it.
PAIRS = {
    "text": ("background", 4.5),
    "on-brand": ("brand", 4.5),
    "brand-text": ("background", 4.5),
    "focus": ("background", 3.0),
    FOCUS_ON_BRAND: ("brand", 3.0),
}
# The contrast pair of an own role x-<name>, or a stricter minimum of a role: on the role's token.
CONTRAST = "io.github.openconventions.contrast"
MEDIUM = "io.github.openconventions.medium"
MEDIUM_KEYS = {
    "cmyk-coated", "cmyk-uncoated", "cmyk-newsprint", "pantone-coated", "pantone-uncoated",
    "hks", "ral", "ncs", "display-p3",
}
NAME = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*\Z")
OWN = re.compile(r"^x-[a-z0-9]+(-[a-z0-9]+)*\Z")
SEMVER = oc_release.SEMVER  # Semantic Versioning 2.0.0 without leading zeros, shared by every base
REF = re.compile(r"^\{([^{}]+)\}\Z")
HEX = re.compile(r"^#[0-9a-fA-F]{6}\Z")
MAX_DEPTH = 100  # deeper nesting is no logo, and the serialisation is recursive
# Properties whose url(#id) names an element of the SVG itself and never fetches anything.
REF_PROPERTIES = {"fill", "stroke", "clip-path", "mask", "filter", "marker", "marker-start",
                  "marker-mid", "marker-end"}
# CSS functions that load a resource from a string; a logo needs none of them.
CSS_FETCHING = re.compile(r"(?<![\w-])((?:-webkit-)?(?:image-set|image|cross-fade)|src)\(", re.I)
# The only url() a logo may use: a local #id, or an embedded raster image or font, without quotes,
# comment markers or parentheses inside.
CSS_LOCAL_URL = re.compile(
    r"""url\(\s*(?P<q>["']?)(?:#[\w.:-]+|data:(?:image/(?:png|jpeg|gif|webp|avif)|font/[a-z0-9.+-]+)"""
    r"""[;,][A-Za-z0-9+/=;,.%:-]*)(?P=q)\s*\)""", re.I)
# Embedded resources a logo may carry: raster images and fonts. An SVG data: URI would escape the check.
DATA_URI = re.compile(r"data:(image/(png|jpeg|gif|webp|avif)|font/[a-z0-9.+-]+)[;,]", re.I)
SVG_NS = "http://www.w3.org/2000/svg"
SVG = f"{{{SVG_NS}}}"
XHTML_NS = "http://www.w3.org/1999/xhtml"
MATHML_NS = "http://www.w3.org/1998/Math/MathML"
XML_NS = "http://www.w3.org/XML/1998/namespace"
XLINK_NS = "http://www.w3.org/1999/xlink"
# The SVG elements a logo source may use; scripts, foreignObject and text are left out on purpose.
SVG_ELEMENTS = {
    "a", "animate", "animateMotion", "animateTransform", "circle", "clipPath", "defs", "desc",
    "ellipse", "feBlend", "feColorMatrix", "feComponentTransfer", "feComposite", "feConvolveMatrix",
    "feDiffuseLighting", "feDisplacementMap", "feDistantLight", "feDropShadow", "feFlood", "feFuncA",
    "feFuncB", "feFuncG", "feFuncR", "feGaussianBlur", "feImage", "feMerge", "feMergeNode",
    "feMorphology", "feOffset", "fePointLight", "feSpecularLighting", "feSpotLight", "feTile",
    "feTurbulence", "filter", "g", "image", "line", "linearGradient", "marker", "mask", "metadata",
    "mpath", "path", "pattern", "polygon", "polyline", "radialGradient", "rect", "set", "stop",
    "style", "svg", "switch", "symbol", "title", "use", "view",
}
XLINK_HREF = f"{{{XLINK_NS}}}href"
PREFIXES = {XML_NS: "xml:", XLINK_NS: "xlink:"}
TEXT_ONLY = {"title", "desc", "style"}  # title and desc are HTML integration points
ANIMATIONS = {"set", "animate", "animateMotion", "animateTransform"}
URL_ATTRIBUTES = {"href", "src", "srcset", "srcdoc", "data", "action", "formaction", "base", "ping"}


LEVELS = oc_tools.LEVELS
Finding = oc_tools.Finding  # the findings model of common: "where: message" with level, hint and JSON


class Problems(oc_tools.Findings):
    """The findings of a run, each once, with a file's short name shown as its path in the brand."""

    def __init__(self, *findings):
        super().__init__(findings)
        self.paths = {}  # a file's short name, such as tokens.json, to its path relative to the target

    def add(self, where, message, hint=None, level="error"):
        """Adds a finding once, however often a shared token or source runs into it."""
        finding = Finding(self.paths.get(str(where), where), message, hint, level)
        if finding not in self:
            self.append(finding)


class RenderError(Exception):
    """The renderer refused one source: the source and what the renderer said."""


class ToolError(Exception):
    """The tool could not run (exit code 2), for example without rsvg-convert."""


def shown(path, root):
    """A path as findings show it: relative to the target where it lies inside, else as given."""
    path, root = Path(path), Path(root)
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def doc(rel, root):
    """The documentation of the brand-base release that runs, such as spec/assets.md, for a hint."""
    return shown(BASE / rel, root)


def export_hint(where, what):
    return f"Remove {what} from {where}, or export it again as plain SVG with text as paths and nothing linked."


def contrast_hint(ctx, row):
    """Which tokens to change for a missed contrast pair, with the ratio it has and needs."""
    def field(name):
        return f"color.context.{ctx}.background" if name == "background" else f"color.role.{ctx}.{name}"

    return (f"Change {field(row['foreground'])} or {field(row['background'])} in tokens.json: the pair "
            f"has {row['ratio']}:1 and needs at least {row['minimum']}:1.")


def read_json(path):
    """The JSON of a file. Raises ValueError for what Python's reader takes and JSON or UTF-8 cannot
    hold, which would end up in the files of the release: NaN, Infinity (also as 1e999) and half a
    surrogate pair."""
    try:
        data = oc_tools.read_json(path)
        json.dumps(data, ensure_ascii=False, allow_nan=False).encode("utf-8")
    except RecursionError:
        raise ValueError("is nested too deep") from None
    return data


def brand_path(root, rel):
    """A path that the identity file names, below the brand root, without . and .. in the middle, so
    that the check for links (link_problem) and the reading see the same file."""
    return Path(root) / posixpath.normpath(rel)


def link_problem(root, path, problems):
    """Adds the first symbolic link on the way from the brand root to path; True if there is one. A
    link in a contribution, also one to a file inside the brand such as an untracked .env, would put
    into the release what nobody sees in the sources. A path outside the root, as that of a parent
    release may be, is not looked at."""
    try:
        link = oc_tools.link_below(root, path)
    except ValueError:
        return False
    if link:
        rel, inside = link.relative_to(root).as_posix(), link.resolve().is_relative_to(Path(root).resolve())
        problems.add(rel, f"is a link {'inside' if inside else 'out of'} the brand, and the release would hold what "
                     "it points to", hint=f"Replace {rel} with a file or folder of the brand's own.")
    return bool(link)


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def check_base(problems, root):
    """A vendored release of brand-base (with manifest.json) must match its manifest before it
    checks anything; in its own repository there is nothing to verify."""
    if (BASE / oc_release.MANIFEST).is_file():
        base = shown(BASE, root)
        for problem in oc_release.verify(BASE):
            problems.add(base, problem, hint=f"Vendor brand-base into {base} again, unchanged from its release; never edit the vendored copy.")


def base_version():
    """The version of brand-base: from its release manifest when vendored, else from VERSION."""
    try:
        return oc_tools.release_version(BASE)
    except (ValueError, KeyError, TypeError):  # a broken manifest, which check_base reports
        return (BASE / "VERSION").read_text(encoding="utf-8").strip()


def read_schema(path):
    """A schema whose patterns end where JSON Schema ends them: its regular expressions are those of
    ECMAScript, where $ is only the end of the text; in Python it also matches before a final line break."""
    def end(pattern):
        return re.sub(r"\\.|\[(?:\\.|[^\]\\])*\]|\$", lambda m: r"\Z" if m[0] == "$" else m[0], pattern)

    def walk(node):
        if isinstance(node, list):
            return [walk(item) for item in node]
        if not isinstance(node, dict):
            return node
        node = {key: walk(value) for key, value in node.items()}
        if isinstance(node.get("pattern"), str):
            node["pattern"] = end(node["pattern"])
        if isinstance(node.get("patternProperties"), dict):
            node["patternProperties"] = {end(key): value for key, value in node["patternProperties"].items()}
        return node

    return walk(read_json(path))


def registry():
    """Every schema of brand-base and the schemas of common it references, by $id: from
    external/common/ in this repository, from schemas/common/ in its release."""
    folders = (BASE / "schemas", BASE / "external" / "common" / "schemas")
    schemas = (read_schema(p) for folder in folders for p in sorted(folder.rglob("*.schema.json")))
    return Registry().with_resources((s["$id"], Resource.from_contents(s)) for s in schemas)


def schema_problems(instance, schema_file, where, problems, foreign=False):
    """Adds what does not follow the schema. A foreign file, from a release made elsewhere, may have fields
    this version does not know (spec/releases.md of common)."""
    validator = Draft202012Validator(
        read_schema(SCHEMAS / schema_file), registry=registry(), format_checker=FormatChecker()
    )
    for error in sorted(validator.iter_errors(instance), key=lambda e: list(e.absolute_path)):
        if foreign and (error.validator == "additionalProperties" or "propertyNames" in error.absolute_schema_path):
            continue
        path = "/".join(map(str, error.absolute_path)) or "(root)"
        message = error.message.replace(r"\\Z", "$")  # the pattern as the schema has it (read_schema)
        problems.add(where, f"{path}: {message}", hint=f"Correct {path} in {where} so that it follows {schema_file}.")


# SVG hygiene ------------------------------------------------------------------------------------


def local(ref):
    return ref.startswith("#") or bool(DATA_URI.match(ref))


def css_problems(css, prop=None):
    """Problems of a piece of CSS: a style element, a style attribute or animation value (prop
    None), or the presentation attribute prop.

    CSS in a logo may fetch nothing. Escapes are refused, so a fetch needs one of the words below
    literally; the check reads the raw text, comments and strings included, and allows url() only
    for an embedded raster image or font, or as url(#id) in a property that refers to an SVG
    element (a page's <base href> would turn url(#id) elsewhere into a request)."""
    found = []
    if "\\" in css:
        found.append("uses a backslash escape in CSS")
    if re.search(r"@import", css, re.I):
        found.append("imports an external style sheet")
    found += [f"uses {m[1].lower()}(), which a logo does not need" for m in CSS_FETCHING.finditer(css)]
    allowed = {m.start(): m for m in CSS_LOCAL_URL.finditer(css)}
    for m in re.finditer(r"url\(", css, re.I):
        local_url = allowed.get(m.start())
        if local_url and "#" in local_url[0]:
            declared = re.search(r"([A-Za-z-]+)\s*:[^;{}:]*$", css[:m.start()]) if prop is None else None
            if (prop or (declared[1] if declared else "")).lower() not in REF_PROPERTIES:
                found.append(f"uses url(#…) outside {', '.join(sorted(REF_PROPERTIES))}")
        elif not local_url:
            found.append(f"references {css[m.end():].split(')')[0].strip().strip(chr(34) + chr(39))!r}")
    return found


def prefixed_svg_elements(data):
    """The qualified names of SVG elements written with a prefix, such as s:svg."""
    found = set()
    parser = xml.parsers.expat.ParserCreate(namespace_separator=" ")
    parser.namespace_prefixes = True

    def start(name, attributes):
        namespace, _, rest = name.partition(" ")
        tag, _, prefix = rest.partition(" ")
        if namespace == SVG_NS and prefix:
            found.add(f"{prefix}:{tag}")

    parser.StartElementHandler = start
    parser.Parse(data, True)
    return found


def svg_aspect(svg):
    box = svg.get("viewBox")
    try:
        if box:
            width, height = map(float, re.split(r"[\s,]+", box.strip())[2:4])
        else:
            width, height = (float(re.match(r"\s*([0-9.]+)", svg.get(a, ""))[1]) for a in ("width", "height"))
        aspect = width / height
    except (TypeError, ValueError, ZeroDivisionError):
        return None
    return aspect if width > 0 and height > 0 and 0 < aspect < math.inf else None


def size_problem(svg, aspect):
    """Why width and height do not fit the viewBox, or None: the browser then gives the artwork a box
    of another shape than the aspect ratio of the manifest."""
    sizes = [re.fullmatch(r"\s*([0-9.]+(?:e[0-9]+)?)\s*([a-z]*)\s*", svg.get(a, ""), re.I) for a in ("width", "height")]
    if not svg.get("viewBox") or not all(sizes) or sizes[0][2].lower() != sizes[1][2].lower():
        return None
    try:
        given = float(sizes[0][1]) / float(sizes[1][1])
    except (ValueError, ZeroDivisionError):
        return None
    if abs(given / aspect - 1) <= 0.01:
        return None
    return f"has width and height of the aspect ratio {given:.3g}, but a viewBox of {aspect:.3g}"


def check_svg(path, where, problems, notes=None):
    """Checks one SVG source and what the build makes of it; returns its aspect ratio, or None. The
    serialisation removes text (untag), and what is left can join to something the source did not
    show, such as a url( with a tag inside, so its output passes the same checks."""
    data, before = path.read_bytes(), len(problems)
    aspect = check_svg_data(data, where, problems, notes)
    if aspect is not None:
        shipped = sanitise_svg(data)
        if len(problems) == before:
            check_svg_data(shipped, where, problems)
        rights_problem(shipped, "logo.svg", where, problems)  # a notice survives the serialisation
    return aspect


def check_svg_data(data, where, problems, notes=None):
    """Checks the bytes of an SVG (spec/release.md, Build) and returns its aspect ratio, or None. A
    missing role="img" or <title> is a warning in notes: the build adds them (sanitise_svg)."""
    try:
        if b"\x00" in data:  # UTF-16 and UTF-32 hide every marker from a byte search
            raise UnicodeError
        text = data.decode("utf-8")
    except UnicodeError:
        problems.add(where, "is not UTF-8", hint=f"Save {where} as UTF-8, or export it again as plain SVG.")
        return None
    declared = re.match(r"""\ufeff?<\?xml[^>]*?\sencoding\s*=\s*["']([^"']*)""", text)
    if declared and declared[1].lower() not in ("utf-8", "utf8"):
        problems.add(where, f"declares the encoding {declared[1]}; only UTF-8 is allowed", hint=f"Save {where} as UTF-8 and drop the encoding {declared[1]!r} from its XML declaration.")
        return None
    for marker in ("<!DOCTYPE", "<!ENTITY"):
        if marker.lower() in text.lower():
            problems.add(where, f"contains {marker}", hint=export_hint(where, marker))
            return None
    for target in re.findall(r"<\?([^\s?>]*)", text):
        if target.lower() != "xml":
            problems.add(where, f"contains the processing instruction <?{target}", hint=export_hint(where, f"the processing instruction <?{target}"))
            return None
    # An HTML parser ends <!--> early and reads <![CDATA[ as a comment up to the first > outside
    # SVG, so markup in either would run once the SVG is inlined.
    if any(re.search("[<>]", body) for body in re.findall(r"<!--(.*?)-->", text, re.S)):
        problems.add(where, "has a comment with < or >", hint=export_hint(where, "the comment, or the < and > in it"))
    if any(re.search("[<>]", body) for body in re.findall(r"<!\[CDATA\[(.*?)\]\]>", text, re.S)):
        problems.add(where, "has a CDATA section with < or >", hint=export_hint(where, "the CDATA section, or the < and > in it"))
    for namespace in re.findall(r"""\sxmlns\s*=\s*["']([^"']*)""", text):
        if namespace != SVG_NS:
            problems.add(where, f"declares the default namespace {namespace!r}; use a prefix outside SVG", hint=f"Bind {namespace!r} to a prefix in {where}, or export it again as plain SVG.")
    try:
        svg = ET.fromstring(data)
    except ET.ParseError as error:
        problems.add(where, f"is not well-formed XML: {error}", hint=f"Repair {where} so that it parses as XML, or export it again as plain SVG.")
        return None
    if svg.tag != f"{SVG}svg":
        problems.add(where, "the root element is not an SVG <svg>", hint=f"Make {where} an SVG file whose root element is <svg> in the SVG namespace.")
        return None
    level, depth = [(svg, 1)], 1
    while level:
        element, d = level.pop()
        depth = max(depth, d)
        level += [(child, d + 1) for child in element]
    if depth > MAX_DEPTH:
        problems.add(where, f"nests elements {depth} deep; at most {MAX_DEPTH} levels are allowed", hint=f"Flatten the groups of {where} to at most {MAX_DEPTH} levels, or export it again as plain SVG.")
        return None
    # An HTML parser knows no prefixes: <s:svg> would be no SVG there, and its content HTML.
    for prefixed in sorted(prefixed_svg_elements(data)):
        problems.add(where, f"writes <{prefixed}> with a prefix; SVG elements are unprefixed", hint=f"Write the SVG elements of {where} without a prefix, or export it again as plain SVG.")
    title = svg.find(f"{SVG}title")
    if notes is not None and (svg.get("role") != "img" or title is None or not (title.text or "").strip()):
        notes.append(Finding(where, 'has no <title> or no role="img"', level="warning", hint=(
            f'Give the <svg> of {where} role="img" and a <title> naming what it shows as its first child. The build adds '
            'both to logos and web files, with the brand\'s name as the title; an SVG of a collection without a title '
            'ships without them, as decoration.')))
    for element in svg.iter():
        namespace, _, tag = element.tag.lstrip("{").rpartition("}")
        if tag.lower() == "script":
            problems.add(where, "contains a <script>", hint=export_hint(where, "the <script>"))
        elif tag.lower() == "foreignobject":
            problems.add(where, "contains a <foreignObject>", hint=export_hint(where, "the <foreignObject>"))
        elif tag.lower() in ("text", "tspan", "textpath"):
            problems.add(where, f"contains <{tag}>; convert text to paths, the font that renders it "
                         "differs from host to host", hint=f"Convert the text of {where} to paths (outlines) in the editor and export it again.")
        elif namespace == SVG_NS and tag not in SVG_ELEMENTS:
            problems.add(where, f"contains <{tag}>, which is not an SVG element a logo may use", hint=export_hint(where, f"<{tag}>"))
        elif namespace in (XHTML_NS, MATHML_NS):
            problems.add(where, f"contains <{element.tag}>; HTML and MathML are not allowed in a logo", hint=export_hint(where, f"<{element.tag}>"))
        if namespace == SVG_NS and tag in TEXT_ONLY and len(element):
            problems.add(where, f"<{tag}> holds an element; it may hold only text", hint=f"Leave only text in the <{tag}> of {where}.")
        css = [("".join(element.itertext()), None)] if tag == "style" else []
        for qualified, value in element.attrib.items():
            name = qualified.rpartition("}")[2].lower()
            if name.startswith("on"):
                problems.add(where, f"has the event attribute {name} on <{tag}>", hint=export_hint(where, f"the attribute {name}"))
            if tag == "image" and name == "href" and value.strip().startswith("#"):
                problems.add(where, "<image> takes only an embedded data: image; use <use> for #id", hint=f"Embed the image of {where} as a data: PNG or JPEG, or repeat an element with <use>.")
            if name in URL_ATTRIBUTES and not local(value.strip()):
                prefix = PREFIXES.get(qualified.lstrip("{").rpartition("}")[0], "")
                problems.add(where, f"references {value!r} in {prefix}{name}", hint=f"Embed what {where} references in {prefix}{name} as data, or remove the reference.")
            if name == "attributename" and tag in ANIMATIONS:
                target = value.rpartition(":")[2].strip().lower()
                if target in URL_ATTRIBUTES or target.startswith("on"):
                    problems.add(where, f"<{tag}> animates {value}", hint=export_hint(where, f"the animation of {value}"))
            if not qualified.startswith("{") and not name.startswith(("aria-", "data-")):
                declarations = name in ("style", "to", "from", "by", "values")
                css.append((value, None if declarations else name))
        for problem in (p for value, prop in css for p in css_problems(value, prop)):
            problems.add(where, problem, hint=f"Remove the CSS of {where} that loads a resource or uses an escape; keep url(#id) only in fill, stroke, clip-path, mask, filter and marker.")
    aspect = svg_aspect(svg)
    if aspect is None:
        problems.add(where, "has no usable viewBox or width and height", hint=f'Give the <svg> of {where} a viewBox such as viewBox="0 0 256 64".')
    elif notes is not None and (wrong := size_problem(svg, aspect)):
        notes.append(Finding(where, wrong, level="warning", hint=(
            f"Correct the width and height of {where}, or remove both: a page that shows it without a size of its own "
            "leaves empty space around it.")))
    return aspect


COLOUR_PROPERTIES = ("fill", "stroke", "stop-color", "flood-color", "lighting-color", "color")
CSS_COMMENT = re.compile(r"/\*.*?(?:\*/|\Z)", re.S)
COLOUR_DECLARATION = re.compile(rf"(?:^|[;{{\s])(?:{'|'.join(COLOUR_PROPERTIES)})\s*:\s*([^;}}]+)", re.I)
NO_COLOUR = {"none", "inherit", "initial", "unset", "revert", "currentcolor", "transparent"}
GREYS = re.compile(r"(dark|dim|light)?(slate)?gr[ae]y|silver|gainsboro|whitesmoke|white|black")


def plain_colour(value):
    """A colour of an SVG as #rrggbb, by its name when it is another name than white or black, or None for
    none, currentColor and everything this does not understand, such as hsl() or a reference."""
    value = re.sub(r"!important$", "", value.strip().lower()).strip()
    if re.fullmatch(r"#([0-9a-f]{3,4}|[0-9a-f]{6}|[0-9a-f]{8})", value):
        digits = value[1:] if len(value) > 5 else "".join(c * 2 for c in value[1:])
        return "#" + digits[:6]
    number = r"(\d+(?:\.\d+)?|\.\d+)"
    if parts := re.fullmatch(rf"rgba?\(\s*{number}(%?)[\s,]+{number}%?[\s,]+{number}%?(?:[\s,/].*)?\)", value):
        scale = 2.55 if parts[2] else 1
        return "#" + "".join(f"{min(255, round(float(parts[i]) * scale)):02x}" for i in (1, 3, 4))
    if value in NO_COLOUR or not re.fullmatch(r"[a-z]+", value):
        return None
    return {"white": "#ffffff", "black": "#000000"}.get(value, value)


def svg_colours(data):
    """The colours an SVG states in attributes and CSS, without those in masks and clip paths, which cut
    and do not paint."""
    found = set()

    def declared(css):
        found.update(map(plain_colour, COLOUR_DECLARATION.findall(CSS_COMMENT.sub(" ", css))))

    def walk(element):
        tag = element.tag.rpartition("}")[2]
        if tag in ("mask", "clipPath") or tag in ANIMATIONS:
            return
        if tag == "style":
            declared("".join(element.itertext()))
        found.update(plain_colour(element.get(name, "")) for name in COLOUR_PROPERTIES)
        declared(element.get("style", ""))
        for child in element:
            walk(child)

    walk(ET.fromstring(data))
    return found - {None}


# The attributes without which, or with 0 in them, a shape draws nothing.
GEOMETRY = {"path": ("d",), "rect": ("width", "height"), "circle": ("r",), "ellipse": (), "polygon": ("points",),
            "polyline": ("points",)}
SIMPLE_SELECTOR = re.compile(r"(?=.)(\*|[A-Za-z][\w-]*)?((?:[.#][\w-]+)*)")
FILL = re.compile(r"(?:^|[;\s])fill\s*:\s*([^;]*)", re.I)
# What hides an element with everything in it, or its fill.
HIDDEN = re.compile(r"(?:^|[;\s])(?:display\s*:\s*none|(?:fill-)?opacity\s*:\s*(?:0+\.?0*|\.0+)%?)\s*(?:!important\s*)?(?:;|\Z)", re.I)
ZERO = re.compile(r"\s*(?:[0.]+\s*(?:[a-z]+|%)?)?\s*", re.I)
NUMBER = re.compile(r"(?:\d+\.?\d*|\.\d+)(?:e[-+]?\d+)?", re.I)


def css_selectors(svg, declaration):
    """The selectors of the <style> elements whose rules hold a declaration, as (tag or None, set of
    .class and #id), and whether there are rules this does not read: other selectors, or rules under a
    condition such as @media."""
    css = CSS_COMMENT.sub(" ", "\n".join("".join(e.itertext()) for e in svg.iter(f"{SVG}style")))
    rules = []
    for rule in css.split("}"):  # a rule in @media {…} keeps its own selector
        before, _, body = rule.rpartition("{")
        if declaration.search(body):
            rules += [selector.strip() for selector in before.rpartition("{")[2].rpartition(";")[2].split(",")]
    if rules and re.search(r"@(?!font-face|charset)", css, re.I):
        return [], True
    simple = [SIMPLE_SELECTOR.fullmatch(selector) for selector in rules]
    return ([(None if m[1] == "*" else m[1], set(re.findall(r"[.#][\w-]+", m[2]))) for m in simple if m],
            not all(simple))


def draws(element, tag):
    """Whether a shape has an area to fill: its geometry is there and not 0, and a path is more than single
    straight lines, as many icons draw with a stroke."""
    if tag not in GEOMETRY or any(ZERO.fullmatch(element.get(name, "")) for name in GEOMETRY[tag]):
        return False
    return tag != "path" or any(len(NUMBER.findall(part)) > 4 or len(re.findall(r"[a-df-y]", part, re.I)) > 1
                                for part in re.split("[Mm]", element.get("d")))


def unfilled(data):
    """Whether an SVG paints a shape for which nothing states a fill, which is black then: "certain",
    "unclear" when a <style> element this does not fully read may state one or hide it, or None."""
    svg = ET.fromstring(data)
    (fills, other_fills), (hides, other_hides) = css_selectors(svg, FILL), css_selectors(svg, HIDDEN)
    by_id = {e.get("id"): e for e in svg.iter() if e.get("id")}
    referenced, seen = set(re.findall(r"url\(\s*[\"']?#([^\"')\s]+)", data.decode("utf-8"))), set()

    def matches(element, tag, selectors):
        names = {f".{name}" for name in element.get("class", "").split()} | {f"#{element.get('id')}"}
        return any(wanted in (None, tag) and marks <= names for wanted, marks in selectors)

    def states_fill(element, tag, inherited):
        """Whether the element has a fill, in the order of CSS: its style, a <style> element, its attribute."""
        own = [*reversed(FILL.findall(inline(element))), *(["stated"] if matches(element, tag, fills) else []), element.get("fill", "")]
        for value in (re.sub(r"!important$", "", value.strip().lower()).strip() for value in own):
            if value in ("inherit", "unset"):
                return inherited
            if value:  # an empty one is no value; initial is black
                return value != "initial"
        return inherited

    def inline(element):
        return CSS_COMMENT.sub(" ", element.get("style", ""))

    def hidden(element, tag):
        css = inline(element)
        attributes = ";".join(f"{name}:{element.get(name)}" for name in ("display", "opacity", "fill-opacity")
                              if element.get(name) and not re.search(rf"(?:^|[;\s]){name}\s*:", css, re.I))
        return bool(HIDDEN.search(css) or HIDDEN.search(attributes) or matches(element, tag, hides))

    # Each entry: an element, whether an ancestor states a fill, whether the content is drawn here, and
    # whether a <use> refers to the element. A list instead of recursion: <use> may refer in long chains.
    waiting = [(svg, False, True, False)]
    while waiting:
        element, filled, live, target = waiting.pop()
        namespace, _, tag = element.tag.lstrip("{").rpartition("}")
        if namespace != SVG_NS or tag in ("mask", "clipPath") or tag in ANIMATIONS or hidden(element, tag):
            continue
        if tag in ("pattern", "marker"):
            live = element.get("id") in referenced
        elif tag in ("defs", "symbol") and not target:
            live = False
        filled = states_fill(element, tag, filled)
        if live and not filled and draws(element, tag):
            return "unclear" if other_fills or other_hides else "certain"
        used = (element.get("href") or element.get(XLINK_HREF) or "").strip()[1:]
        if live and tag == "use" and used in by_id and (used, filled) not in seen:
            seen.add((used, filled))
            waiting.append((by_id[used], filled, True, True))
        waiting += [(child, filled, live, False) for child in element]
    return None


def treatment_problem(data, treatment):
    """Why an artwork is not in its treatment (spec/naming.md), judged by the colours it states and by the
    black of a shape without a fill, or None."""
    colours, black = svg_colours(data), unfilled(data)
    if black == "certain":
        colours.add("#000000")
    if treatment in ("white", "black"):
        wrong = colours - {"#ffffff" if treatment == "white" else "#000000"}
    elif treatment == "mono":
        wrong = colours if len(colours) > 1 else set()
    elif treatment == "grayscale":
        def grey(value):
            channels = [int(value[i:i + 2], 16) for i in (1, 3, 5)] if value.startswith("#") else None
            return max(channels) - min(channels) <= 2 if channels else GREYS.fullmatch(value) and "slate" not in value
        wrong = {value for value in colours if not grey(value)}
    else:
        return None
    if wrong:
        return f"has the treatment {treatment}, but uses {', '.join(sorted(wrong))}" + (
            " (a shape without a fill is black)" if black == "certain" and "#000000" in wrong else "")
    if black == "unclear" and (treatment == "white" or (treatment == "mono" and colours - {"#000000"})):
        return (f"has the treatment {treatment}, and it is unclear whether its <style> gives every shape a fill; "
                "one without is black")
    return None


OOXML = {"docx", "dotx", "xlsx", "xltx", "pptx", "potx"}
OOXML_ACTIVE = re.compile(r"vbaproject|macroenabled|macrosheet|activex", re.I)
# The content types of XML parts: …/xml, …+xml except an SVG image, and that of a VML drawing.
OOXML_XML = re.compile(r"^(?!\s*image/svg\+xml).*(?:[/+]xml|\.vmldrawing)\s*(?:;|\Z)", re.I | re.S)
# Ordinary hyperlinks are the only external relationships an office file may keep: a link the reader follows by clicking, to a web page or a mail address. Every other external
# target (an attached template, a linked image, an OLE object) loads something when the file opens.
HYPERLINK_TYPES = {
    "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink",
    "http://purl.oclc.org/ooxml/officeDocument/relationships/hyperlink",  # Strict OOXML
}
HYPERLINK = re.compile(r"(?:https://|mailto:)[^\s\x00-\x1f\x7f]+", re.I)
SCHEME = re.compile(r"\s*([A-Za-z][A-Za-z0-9+.-]*):")
OPENDOC_TEXT = "urn:oasis:names:tc:opendocument:xmlns:text:1.0"
OPENDOC_DRAW = "urn:oasis:names:tc:opendocument:xmlns:drawing:1.0"
OPENDOC_LINKS = {f"{{{OPENDOC_TEXT}}}a", f"{{{OPENDOC_DRAW}}}a"}  # <text:a> and <draw:a>
# OOXML: the namespaces of relationship references (r:id, r:embed, r:link), and the elements that
# reference a hyperlink by clicking (w:hyperlink, a:hlinkClick, a sheet's hyperlink).
RELATIONSHIP_NS = {"http://schemas.openxmlformats.org/officeDocument/2006/relationships",
                   "http://purl.oclc.org/ooxml/officeDocument/relationships"}
CLICKED = {"hyperlink", "hlinkClick", "hlinkHover", "hlinkMouseOver"}
VML_NS = {"urn:schemas-microsoft-com:vml", "urn:schemas-microsoft-com:office:office"}
# Word fields that load a file or start a program when the document is opened or updated.
LOADING_FIELDS = {"INCLUDEPICTURE", "INCLUDETEXT", "IMPORT", "LINK", "DDE", "DDEAUTO", "DATABASE", "RD"}
# Elements of an OOXML part that load something on opening or updating, whatever they name: DDE and OLE
# links and data connections of a workbook, the data source of a mail merge, an imported HTML or RTF part, an
# Office add-in.
LOADING_ELEMENTS = {"ddeLink", "oleLink", "dbPr", "webPr", "textPr", "olapPr", "connectString", "altChunk", "webextension"}
# Event listeners of an OpenDocument file run a script; the namespace counts, not its prefix.
OPENDOC_SCRIPT = {"urn:oasis:names:tc:opendocument:xmlns:script:1.0", "http://openoffice.org/2000/script"}
OPENDOC_DDE = {"dde-source", "dde-connection-decl"}


def part_name(name):
    """The name of an entry as office programs compare it: %66 is f, and case does not count."""
    return urllib.parse.unquote(name).lower().lstrip("/")


def zip_problem(archive):
    """Why the entries of an office container are unsafe to unpack, or None."""
    names = archive.namelist()
    if len({part_name(n) for n in names}) != len(names):
        return "has an entry twice"
    for name in names:
        parts = name.replace("\\", "/").split("/")
        if name.startswith(("/", "\\")) or ".." in parts or re.match(r"^[A-Za-z]:", name):
            return f"has the entry {name!r} outside the container"
    return None


def office_problem(archive, kind):
    """Why an office file is active content or loads something from outside, or None: macros,
    ActiveX and embedded binaries, external targets (template injection, linked images), fields
    that load files, OpenDocument scripts and event listeners. It reads the container's structure
    and its XML, not every byte."""
    names = archive.namelist()
    lower = [part_name(n) for n in names]
    if kind in OOXML:
        if "[content_types].xml" not in lower:
            return "has no [Content_Types].xml"
        for name in lower:
            if OOXML_ACTIVE.search(name) or ("/embeddings/" in f"/{name}" and name.endswith(".bin")):
                return f"holds {name}, which is active content"
        types = xml_tree(archive.read(names[lower.index("[content_types].xml")]))
        if types is None:
            return "[Content_Types].xml does not parse as XML"
        if any(OOXML_ACTIVE.search(value) for element in types.iter() for value in element.attrib.values()):
            return "declares macros or ActiveX in [Content_Types].xml"
        # A part is XML by its declared type, whatever its name ends with. An SVG is an image and need not
        # parse, but is read like every other part (below).
        xml_types = [e for e in types.iter() if OOXML_XML.search(e.get("ContentType", ""))]
        xml_parts = {part_name(e.get("PartName", "")) for e in xml_types}
        xml_ends = (".xml", ".vml", *(f".{part_name(e.get('Extension'))}" for e in xml_types if e.get("Extension")))
        hyperlinks = {}  # the part a relationships file belongs to, to its hyperlink ids
        for name, low in zip(names, lower):
            if low.endswith(".rels"):
                problem, ids = relationships_problem(archive.read(name))
                if problem:
                    return f"{name} {problem}"
                folder, _, file = low.rpartition("_rels/")
                hyperlinks[folder + file.removesuffix(".rels")] = ids
        # Every part that parses is read, also one declared as something else; what is declared as XML must parse.
        for name, low in zip(names, lower):
            if low.endswith(".rels") or low == "[content_types].xml":
                continue
            tree = xml_tree(archive.read(name))
            if tree is None and (low.endswith(xml_ends) or low in xml_parts):
                return f"{name} does not parse as XML"
            if tree is not None and (problem := ooxml_part_problem(tree, hyperlinks.get(low, set()))):
                return f"{name} {problem}"
        return None
    if not names or names[0] != "mimetype":
        return "does not start with the entry mimetype"
    for name, low in zip(names, lower):
        if low.startswith(("basic/", "scripts/", "dialogs/")):
            return f"holds {name}, which is a macro or script"
        if low.endswith(".xml") and (data := archive.read(name)):  # LibreOffice writes empty ones in Configurations2/
            if problem := opendoc_part_problem(data):
                return f"{name} {problem}"
    return None


def xml_tree(data):
    """The parsed XML of an office entry, or None if it does not parse."""
    try:
        return ET.fromstring(data)
    except (ET.ParseError, LookupError, ValueError):  # the last two: an encoding it does not know
        return None


def local_name(name):
    return name.rpartition("}")[2]


def outside(value):
    """Whether a reference without https: or mailto: leaves the office file: a scheme (also a drive
    letter), an absolute or network path (/, \\, //) or a path that climbs out of the container
    (..), also when percent-encoded."""
    value = urllib.parse.unquote(value.strip())
    if value.startswith("#") or not value:
        return False
    return bool(SCHEME.match(value) or value.startswith(("/", "\\")) or "//" in value or "\\" in value
                or posixpath.normpath(value).split("/")[0] == "..")


def relationships_problem(data):
    """Why the relationships of an OOXML part load something from outside, or None, and the ids of
    its hyperlinks. An external target is allowed only as a hyperlink to https: or mailto:
    (HYPERLINK_TYPES); only the un-namespaced TargetMode counts, and any other spelling is refused."""
    tree = xml_tree(data)
    if tree is None:
        return "does not parse as XML", set()
    ids = set()
    for element in tree.iter():
        for key in element.attrib:
            if local_name(key).lower() == "targetmode" and key != "TargetMode":
                return f"has the attribute {key!r}; only TargetMode is read", set()
        mode = element.get("TargetMode")
        if mode is None or mode.strip().lower() != "external":
            continue
        target = element.get("Target", "")
        if local_name(element.tag) != "Relationship" or element.get("Type") not in HYPERLINK_TYPES:
            return "has an external target", set()
        if not HYPERLINK.fullmatch(target.strip()):
            return f"has a hyperlink to {target.strip()[:40]!r}; hyperlinks may use https: or mailto:", set()
        ids.add(element.get("Id"))
    return None, ids


def field_name(instruction):
    """The name of a Word field from its instruction, such as INCLUDEPICTURE, upper-case."""
    found = re.match(r"\s*([A-Za-z]+)", instruction)
    return found[1].upper() if found else ""


def ooxml_part_problem(tree, hyperlinks):
    """Why an XML part of an OOXML file loads something from outside, or None: a field that loads
    a file or runs a program (LOADING_FIELDS, in w:instrText runs or w:fldSimple), an element that
    loads something by itself (LOADING_ELEMENTS), an external hyperlink of the part used for anything
    but a click (as r:embed or r:link of an image, an attached template), and a VML src or href that
    leaves the file."""
    fields, done = [], []  # the instructions of the open fields (nested), and of the ended ones
    for element in tree.iter():
        name = local_name(element.tag)
        namespace = element.tag[1:].partition("}")[0] if element.tag.startswith("{") else ""
        if name in LOADING_ELEMENTS:
            return f"has a <{name}>, which loads data from another program or file"
        if name == "fldChar":
            kind = next((v for k, v in element.attrib.items() if local_name(k) == "fldCharType"), "")
            if kind == "begin":
                fields.append("")
            elif kind == "end" and fields:
                done.append(fields.pop())
        elif name in ("instrText", "delInstrText"):
            if fields:
                fields[-1] += element.text or ""
            else:
                done.append(element.text or "")
        for key, value in element.attrib.items():
            attribute, key_ns = local_name(key), key[1:].partition("}")[0] if key.startswith("{") else ""
            if attribute == "instr":
                done.append(value)
            if value in hyperlinks and (key_ns in RELATIONSHIP_NS or attribute.lower() == "relid") and not (
                    name in CLICKED and attribute == "id"):
                return f"uses the hyperlink {value} in <{name} {attribute}>, which loads it"
            if (namespace in VML_NS or key_ns in VML_NS) and attribute in ("src", "href") and outside(value) and not (
                    attribute == "href" and not key_ns and HYPERLINK.fullmatch(value.strip())):
                return f"has a VML {attribute} outside the file ({value.strip()[:40]!r})"
    for instruction in done + fields:
        if field_name(instruction) in LOADING_FIELDS:
            return f"has the field {field_name(instruction)}, which loads a file or runs a program"
    return None


def opendoc_part_problem(data):
    """Why an XML entry of an OpenDocument file is active content or links outside the file, or None:
    a script event listener, a DDE link; an xlink:href is allowed as a hyperlink (<text:a>, <draw:a>)
    to https: or mailto:, and otherwise only inside the container (outside); an xml:base only inside
    the container too."""
    tree = xml_tree(data)
    if tree is None:
        return "does not parse as XML"
    for element in tree.iter():
        namespace, _, name = element.tag.lstrip("{").rpartition("}")
        if name == "event-listener" and namespace in OPENDOC_SCRIPT:
            return "has a script event listener"
        if name in OPENDOC_DDE:
            return f"has a <{name}>, which loads data from another program or file"
        if (base := element.get(f"{{{XML_NS}}}base")) is not None and outside(base):
            scheme = SCHEME.match(base)
            return f'has an external base (xml:base="{scheme[1]}:…)' if scheme else \
                f"has an external base (xml:base={base.strip()[:40]!r})"
        href = element.get(XLINK_HREF)
        if href is None or (element.tag in OPENDOC_LINKS and HYPERLINK.fullmatch(href.strip())):
            continue
        if scheme := SCHEME.match(href):
            return f'has an external link (xlink:href="{scheme[1]}:…)'
        if outside(href):
            return f"has a link outside the file (xlink:href={href.strip()[:40]!r})"
    return None


def content_problem(data, kind):
    """Why a collection file is not of its type (by extension) or an office file with active content, or
    None. It compares magic numbers and the structure of containers, not the full validity of a file."""
    magic = {
        "png": data.startswith(b"\x89PNG\r\n\x1a\n"),
        "jpg": data.startswith(b"\xff\xd8\xff"),
        "gif": data.startswith((b"GIF87a", b"GIF89a")),
        "webp": data[:4] == b"RIFF" and data[8:12] == b"WEBP",
        "avif": data[4:12] in (b"ftypavif", b"ftypavis"),
        "pdf": data.startswith(b"%PDF-"),
    }
    if kind in magic:
        return None if magic[kind] else f"is no {kind} file"
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            return zip_problem(archive) or office_problem(archive, kind)
    except (zipfile.BadZipFile, zlib.error, EOFError, KeyError, RuntimeError, NotImplementedError):  # not a readable ZIP
        return f"is no {kind} file"


# What REUSE reads in a file as its own rights: SPDX tags, the markers of ignored regions and
# copyright notices. Written so that this file itself carries none of them.
RIGHTS_TAG = re.compile(r"SPDX-[A-Za-z]+(?:-[A-Za-z]+)*\s*:|REUSE-Ignore(?:Start|End)", re.I)
RIGHTS_NOTICE = re.compile(r"Copyright\s+\S|\u00a9")
# The contents of a PDF's streams are compressed: a notice found there is chance.
PDF_STREAM = re.compile(rb"(?<!end)stream\r?\n.*?endstream", re.S)


def untag(text):
    """Text without SPDX tags and REUSE markers, which mean nothing to a viewer of a logo."""
    while RIGHTS_TAG.search(text):
        text = RIGHTS_TAG.sub("", text)
    return text


def rights_marker(data, rel):
    """The first text of a file shipped at rel that REUSE would read as the file's own rights, or
    None. REUSE reads no file with a NUL byte near its start; RIGHTS.md and the licence texts of
    fonts may carry copyright notices, which say who holds the rights, but no tags."""
    if rel.startswith("LICENSES/") or rel == "REUSE.toml" or b"\x00" in data[:512]:
        return None
    text = (PDF_STREAM.sub(b"", data) if rel.endswith(".pdf") else data).decode("utf-8", "replace")
    found = RIGHTS_TAG.search(text)
    if not found and rel != "RIGHTS.md" and not (rel.startswith("fonts/") and rel.endswith(".txt")):
        found = RIGHTS_NOTICE.search(text)
    return found[0] if found else None


def rights_problem(data, rel, where, problems):
    if marker := rights_marker(data, rel):
        problems.add(where, f"carries {marker!r}, which REUSE would read as the file's own rights; "
                     "the release states them from identity.json", hint=f"Remove {marker!r} from {where}; state licence and copyright in identity.json instead.")


def escape(text, attribute=False):
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\r", "&#13;")
    if attribute:
        text = text.replace('"', "&quot;").replace("\t", "&#9;").replace("\n", "&#10;")
    return text


def sanitise_svg(data, title=None):
    """The canonical serialisation of a checked SVG source, which build ships and renders: only SVG
    elements a logo uses, unprefixed in the default namespace, without <metadata>, comments, CDATA,
    processing instructions or DOCTYPE; attributes in no namespace (without on* events) plus xml:lang,
    xml:space, xlink:href and xlink:title, sorted, without data-*; all text escaped and without SPDX
    tags or REUSE markers (untag). Other vocabularies, such as editor metadata, are dropped. A root
    without a <title> with text gets the text title as its first child <title>, and a root with a
    title gets role="img"; an untitled SVG of a collection keeps the role its source gives."""
    kept_namespaced = {f"{{{XML_NS}}}lang", f"{{{XML_NS}}}space", f"{{{XLINK_NS}}}href",
                       f"{{{XLINK_NS}}}title"}
    xlink = False

    def kept(element):
        namespace, _, tag = element.tag.lstrip("{").rpartition("}")
        return namespace == SVG_NS and tag in SVG_ELEMENTS and tag != "metadata"

    def write(element, root=False):
        nonlocal xlink
        tag = element.tag.rpartition("}")[2]
        attributes = {}
        for qualified, value in element.attrib.items():
            if qualified.startswith("{"):
                if qualified in kept_namespaced:
                    name = PREFIXES[qualified[1:].partition("}")[0]] + qualified.rpartition("}")[2]
                    xlink = xlink or name.startswith("xlink:")
                    attributes[name] = value
            elif not qualified.lower().startswith(("on", "data-")):
                attributes[qualified] = value
        attrs = "".join(f' {name}="{escape(untag(attributes[name]), True)}"' for name in sorted(attributes))
        if tag in TEXT_ONLY:
            body = escape(untag(element.text or ""))
        else:
            body = escape(untag(element.text or "")) + "".join(
                (write(child) if kept(child) else "") + escape(untag(child.tail or "")) for child in element
            )
        if root:
            titled = any(kept(c) and c.tag == f"{SVG}title" and (c.text or "").strip() for c in element)
            if title and not titled:
                body = f"<title>{escape(untag(title))}</title>" + body
            if title or titled:  # an image with a name; an untitled one may be decoration
                attributes["role"] = "img"
                attrs = "".join(f' {name}="{escape(untag(attributes[name]), True)}"' for name in sorted(attributes))
        # The root comes last, once its descendants have shown whether xlink: is needed.
        namespaces = f' xmlns="{SVG_NS}"' + (f' xmlns:xlink="{XLINK_NS}"' if xlink else "") if root else ""
        return f"<{tag}{namespaces}{attrs}" + (f">{body}</{tag}>" if body else "/>")

    return (write(ET.fromstring(data), root=True) + "\n").encode("utf-8")


# Colours ----------------------------------------------------------------------------------------


def lookup(tokens, dotted):
    """The token at a dotted path and its $type, inherited from its groups (DTCG)."""
    node, kind = tokens, None
    for part in dotted.split("."):
        if not isinstance(node, dict) or part not in node:
            return None, None
        kind = node.get("$type", kind)
        node = node[part]
    if isinstance(node, dict):
        kind = node.get("$type", kind)
    return node, kind


def colour(tokens, dotted, problems, seen=()):
    """The sRGB colour of a token as (r, g, b, alpha, hex), following {aliases}."""
    where = "tokens.json"
    node, kind = lookup(tokens, dotted)
    if not isinstance(node, dict) or "$value" not in node:
        problems.add(where, f"{dotted} is not a token", hint=f"Add the token {dotted} to tokens.json, or correct the reference to it.")
        return None
    value = node["$value"]
    if isinstance(value, str):
        match = REF.match(value)
        if not match:
            problems.add(where, f"{dotted}: {value!r} is neither a colour nor a {{reference}}", hint=f"Give {dotted} in tokens.json an sRGB colour object or a reference such as {{color.palette.<name>}}.")
            return None
        if match[1] in seen + (dotted,):
            problems.add(where, f"{dotted}: circular reference", hint=f"Give one of the tokens that refer to each other at {dotted} in tokens.json a colour value.")
            return None
        return colour(tokens, match[1], problems, seen + (dotted,))
    if kind != "color":
        problems.add(where, f"{dotted} is not of $type color", hint=f"Set $type color on {dotted} or on its group in tokens.json.")
        return None
    if not isinstance(value, dict) or value.get("colorSpace") != "srgb":
        problems.add(where, f"{dotted} is not an sRGB colour object", hint=f"Give {dotted} in tokens.json a $value with colorSpace srgb and components.")
        return None
    components = value.get("components")
    rgb = [0 if c == "none" else c for c in components] if isinstance(components, list) else []
    if len(rgb) != 3 or not all(isinstance(c, (int, float)) and 0 <= c <= 1 for c in rgb):
        problems.add(where, f"{dotted}: components must be three numbers from 0 to 1", hint=f"Write the components of {dotted} in tokens.json as three numbers from 0 to 1.")
        return None
    alpha = value.get("alpha", 1)
    if isinstance(alpha, bool) or not isinstance(alpha, (int, float)) or not 0 <= alpha <= 1:
        problems.add(where, f"{dotted}: alpha must be a number from 0 to 1", hint=f"Write the alpha of {dotted} in tokens.json as a number from 0 to 1, or leave it out.")
        return None
    computed = "#" + "".join(f"{round(c * 255):02x}" for c in rgb)
    given = value.get("hex", computed)
    if not isinstance(given, str) or not HEX.match(given):
        problems.add(where, f"{dotted}: hex must be #rrggbb", hint=f"Write the hex of {dotted} in tokens.json as #rrggbb, or leave it out.")
        return None
    if any(abs(int(given[i : i + 2], 16) - int(computed[i : i + 2], 16)) > 1 for i in (1, 3, 5)):
        problems.add(where, f"{dotted}: hex {given} does not match the components ({computed})", hint=f"Set the hex of {dotted} in tokens.json to {computed}, or correct its components.")
    hex_value = given.lower() + (f"{round(alpha * 255):02x}" if alpha < 1 else "")
    # Contrast is computed from the value brand.css and the web app manifest ship, not the components.
    return (*(int(given[i : i + 2], 16) / 255 for i in (1, 3, 5)), alpha, hex_value)


contrast = oc_tools.contrast_ratio  # of two opaque sRGB colours (WCAG 2.2), from 1 to 21; shared with ds.py


def mapping(value):
    return value if isinstance(value, dict) else {}


def natural(path):
    """Sorts palette paths so that neutral.50 comes before neutral.100."""
    # Digits compare by their length first; int() refuses ² and very long numbers.
    return [(0, len(digits), digits) if part.isdigit() else (1, 0, part)
            for part in path.split(".") for digits in [part.lstrip("0")]]


def palette_paths(group, problems, prefix=""):
    """The dotted paths of the colours in color.palette, which may nest groups (neutral.100)."""
    where, found = "tokens.json", []
    for key in sorted((k for k in group if not k.startswith("$")), key=natural):
        path, node = f"{prefix}{key}", group[key]
        if not NAME.match(key):
            problems.add(where, f"color.palette.{path}: names are lower-case ASCII with hyphens", hint=f"Rename color.palette.{path} in tokens.json to lower-case ASCII with hyphens.")
        if is_token(node) or not isinstance(node, dict) or not any(not k.startswith("$") for k in node):
            found.append(path)  # a colour, or something colour() reports as no token
        else:
            found += palette_paths(node, problems, f"{path}.")
    return found


def palette_name(path):
    """The name of a palette colour in brand.css and in a surface brand-<name>: its path with hyphens."""
    return path.replace(".", "-")


def contrast_rule(node, dotted, problems):
    """The contrast extension of a role token ({"against": …, "minimum": …}), checked, or None."""
    where = "tokens.json"
    extensions = mapping(node).get("$extensions")
    if not isinstance(extensions, dict) or CONTRAST not in extensions:
        return None
    rule = extensions[CONTRAST]
    hint = (f'Write $extensions.{CONTRAST} of {dotted} in tokens.json as {{"against": "background", '
            f'"minimum": 4.5}}: against names the background or a role of the context, minimum a ratio from 1 to 21.')
    if not isinstance(rule, dict):
        problems.add(where, f"{dotted}: {CONTRAST} must be an object", hint=hint)
        return None
    for key in sorted(set(rule) - {"against", "minimum"}):
        problems.add(where, f"{dotted}: {CONTRAST} has the unknown field {key!r}", hint=hint)
    minimum = rule.get("minimum")
    if "minimum" in rule and (isinstance(minimum, bool) or not isinstance(minimum, (int, float)) or not 1 <= minimum <= 21):
        problems.add(where, f"{dotted}: the contrast minimum must be a number from 1 to 21", hint=hint)
        return None
    if "against" in rule and not isinstance(rule["against"], str):
        problems.add(where, f"{dotted}: against must name the background or a role", hint=hint)
        return None
    return rule


def context_pairs(ctx, roles, names, problems, notes=None):
    """The contrast pairs of a context as (foreground, background, minimum): those of the brand roles
    with a stricter minimum where a role's token sets one, then those of the own roles x-<name> that
    declare one; an own role without a pair is unchecked, a warning."""
    where, pairs = "tokens.json", []
    for role in names:
        dotted = f"color.role.{ctx}.{role}"
        rule = contrast_rule(roles[role], dotted, problems)
        if role in PAIRS:
            against, minimum = PAIRS[role]
            if rule and "against" in rule and rule["against"] != against:
                problems.add(where, f"{dotted}: the pair of {role} is fixed ({role} on {against})", hint=f"Remove against from $extensions.{CONTRAST} of {dotted} in tokens.json; only an own role x-<name> chooses its pair.")
            if rule and rule.get("minimum", minimum) < minimum:
                problems.add(where, f"{dotted}: the minimum {rule['minimum']} is below {minimum}; a brand may only raise it", hint=f"Set the minimum of {dotted} in tokens.json to {minimum} or more, or remove it.")
            pairs.append((role, against, max(minimum, (rule or {}).get("minimum", minimum))))
        elif role == "brand":
            if rule:
                problems.add(where, f"{dotted}: brand has no contrast pair of its own", hint=f"Remove $extensions.{CONTRAST} from {dotted} in tokens.json; raise the minimum on the role shown on brand, such as on-brand.")
        elif not rule:
            if notes is not None:
                notes.append(Finding(problems.paths.get(where, where), f"{dotted} declares no contrast pair; it is not checked", level="warning", hint=(
                    f'Add "$extensions": {{"{CONTRAST}": {{"against": "background", "minimum": 4.5}}}} to {dotted} '
                    "where the role is text or must stand out from what it sits on.")))
        elif "against" not in rule or "minimum" not in rule:
            problems.add(where, f"{dotted}: an own role needs its contrast pair ($extensions.{CONTRAST} with against and minimum)", hint=f'Add "$extensions": {{"{CONTRAST}": {{"against": "background", "minimum": 4.5}}}} to {dotted} in tokens.json, with the colour it is shown on or against and the ratio it must reach.')
        elif rule["against"] == role or (rule["against"] != "background" and rule["against"] not in names):
            problems.add(where, f"{dotted}: against {rule['against']!r} is neither the background nor another role of the context", hint=f"Set against of {dotted} in tokens.json to background or to a role of color.role.{ctx}.")
        else:
            pairs.append((role, rule["against"], rule["minimum"]))
    return pairs


def check_tokens(tokens, problems, notes=None):
    """Checks a token file (spec/colour.md); returns its palette by path, its colours per context and
    the contrast pairs per context. A missing focus-on-brand is a warning in notes."""
    where = "tokens.json"
    color = mapping(mapping(tokens).get("color"))
    palette_group = mapping(color.get("palette"))
    palette, css_names = {}, {}
    for path in palette_paths(palette_group, problems):
        palette[path] = colour(tokens, f"color.palette.{path}", problems)
        if (other := css_names.setdefault(palette_name(path), path)) != path:
            problems.add(where, f"color.palette.{path} and color.palette.{other} both give the name {palette_name(path)}", hint=f"Rename color.palette.{path} or color.palette.{other} in tokens.json; brand.css and surfaces name a colour by its path with hyphens.")
        medium = mapping(mapping(lookup(tokens, f"color.palette.{path}")[0]).get("$extensions")).get(MEDIUM)
        for key in sorted(k for k in set(mapping(medium)) - MEDIUM_KEYS if not OWN.match(k)):
            problems.add(where, f"color.palette.{path}: unknown medium {key!r}; own media start with x-", hint=f"Use a known medium in color.palette.{path} of tokens.json, or name an own one x-<name>.")
    if not palette:
        problems.add(where, "color.palette is missing or empty", hint="Add the named colours of the brand under color.palette in tokens.json.")
    groups = {g: mapping(color.get(g)) for g in ("context", "role")}
    names = {k for group in groups.values() for k in group if not k.startswith("$")}
    if "light" not in names:
        problems.add(where, "the light context is missing", hint="Add color.context.light.background and the five roles under color.role.light to tokens.json.")
    for name in sorted(names - set(CONTEXTS)):
        problems.add(where, f"unknown context {name!r}; contexts are light and dark", hint=f"Remove the context {name!r} from tokens.json; only light and dark exist.")
    present = [c for c in CONTEXTS if c in names]
    # focus-on-brand and own roles, once in one context, are in every context: brand.css would
    # otherwise keep the light value in the dark context.
    shared = sorted({k for c in present for k in mapping(groups["role"].get(c)) if k == FOCUS_ON_BRAND or OWN.match(k)})
    contexts, pairs = {}, {}
    for ctx in present:
        background = mapping(mapping(groups["context"].get(ctx)).get("background"))
        match = REF.match(str(background.get("$value", "")))
        if not match or not match[1].startswith("color.palette.") or match[1][14:] not in palette:
            problems.add(where, f"color.context.{ctx}.background must reference a colour of color.palette", hint=f"Set color.context.{ctx}.background in tokens.json to a reference such as {{color.palette.paper}}.")
        values = {"background": colour(tokens, f"color.context.{ctx}.background", problems)}
        roles = mapping(groups["role"].get(ctx))
        for role in sorted(k for k in roles if not k.startswith("$") and k not in ROLES and k != FOCUS_ON_BRAND and not OWN.match(k)):
            problems.add(where, f"color.role.{ctx}.{role} is not a brand role", hint=f"Rename color.role.{ctx}.{role} in tokens.json to an own role x-<name> with its contrast pair, or move it into the design system.")
        for role in ROLES:
            if role not in roles:
                problems.add(where, f"color.role.{ctx}.{role} is missing", hint=f"Add color.role.{ctx}.{role} to tokens.json, for example as a reference to a palette colour.")
        for role in shared:
            if role not in roles:
                problems.add(where, f"color.role.{ctx}.{role} is missing; a role of one context is in every context", hint=f"Add color.role.{ctx}.{role} to tokens.json, or remove {role} from every context.")
        names_here = [r for r in (*ROLES, *shared) if r in roles]
        for role in names_here:
            values[role] = colour(tokens, f"color.role.{ctx}.{role}", problems)
        for name, value in values.items():
            if value and value[3] < 1:
                problems.add(where, f"{ctx} {name} is translucent; contrast needs opaque colours", hint=f"Make the {ctx} {name} colour in tokens.json opaque (alpha 1).")
                values[name] = None
        contexts[ctx], pairs[ctx] = values, context_pairs(ctx, roles, names_here, problems, notes)
    if notes is not None:
        # tokens.json ships as it is: what is no colour of the brand reaches every consumer.
        others = [f"color.{k}" for k in color if not k.startswith("$") and k not in ("palette", "context", "role")]
        others += [k for k in mapping(tokens) if not k.startswith("$") and k != "color"]
        for group in others:
            notes.append(Finding(problems.paths.get(where, where), f"{group} is no group of a brand; it ships in tokens/tokens.json as it is", level="warning", hint=(
                f"Move {group} into the design system, which owns type scales, spacing, radii, shadows, motion and states; "
                "the brand keeps color.palette, color.context and color.role, and its fonts in identity.json.")))
    if present and FOCUS_ON_BRAND not in shared and notes is not None:
        notes.append(Finding(problems.paths.get(where, where), f"no {FOCUS_ON_BRAND}: focus shown on the brand fill is not checked", level="warning", hint=(
            f"Add color.role.<context>.{FOCUS_ON_BRAND} to every context of tokens.json, a colour with 3:1 against brand; it may "
            "reference the same colour as focus if that reaches 3:1 against brand.")))
    return palette, contexts, pairs


def contrast_report(contexts, pairs):
    """Every checked pair per context with its ratio, rounded down to two decimals."""
    report = {}
    for ctx, values in contexts.items():
        rows = []
        for fg, bg, minimum in pairs.get(ctx, []):
            if values.get(fg) and values.get(bg):
                ratio = contrast(values[fg], values[bg])
                rows.append({
                    "foreground": fg, "background": bg, "ratio": math.floor(ratio * 100) / 100,
                    "minimum": minimum, "pass": ratio >= minimum,
                })
        report[ctx] = rows
    return report


def is_token(node):
    return isinstance(node, dict) and "$value" in node


def merge(base, override):
    """Merges token groups; a token (an object with $value) replaces the parent's token as a whole,
    so none of the parent's components, hex or medium values leak into it."""
    result = dict(base)
    for key, value in override.items():
        nested = isinstance(value, dict) and isinstance(result.get(key), dict)
        if nested and not is_token(value) and not is_token(result[key]):
            result[key] = merge(result[key], value)
        else:
            result[key] = value
    return result


# Loading and checking ---------------------------------------------------------------------------


def asset_name(asset):
    """The name of a logo file without slug, width and extension (spec/naming.md)."""
    parts = (asset["kind"], asset.get("layout"), asset.get("addition"), asset["treatment"])
    return "-".join(p for p in parts if p) + "-on-" + asset["surface"]


def web_sources(identity):
    web = identity.get("web", {})
    sources = {key: web[key] for key in WEB_SOURCES if key in web}
    if "linkPreview" in web:
        sources["linkPreview"] = web["linkPreview"]["source"]
    sources.update((key, web[key]) for key in sorted(web) if key.startswith("x-"))
    return sources


RIGHTS_FIELDS = ("licence", "copyright")


def work_rights(brand, source, problems=None):
    """The own licence and copyright of the work in a source file, as a dict with either, both or none.
    They belong to the work, not to one use of it, so they hold for every file made from it: what
    assets[] or rights says about the source, else the innermost collection whose folder holds it,
    else, for a file of the vendored parent, the parent's release. Two entries that say different
    things about one work are a problem."""
    identity, source = brand["identity"], posixpath.normpath(source)
    parent = brand.get("parent")
    entries = [(f"assets[{i}]", asset["source"], asset) for i, asset in enumerate(identity["assets"])]
    entries += [("rights", path, entry) for path, entry in identity.get("rights", {}).items()]
    entries = [(where, entry) for where, path, entry in entries if posixpath.normpath(path) == source]
    around = sorted((c for c in identity.get("collections", []) if source.startswith(posixpath.normpath(c["source"]) + "/")),
                    key=lambda c: len(posixpath.normpath(c["source"])), reverse=True)
    folder = posixpath.normpath(identity["parent"]["source"]) + "/" if parent else None
    if parent and source.startswith(folder):
        around.append(release_rights(parent["manifest"], source.removeprefix(folder)))
    rights = {}

    def lines(value):  # one copyright line and a list with that line say the same
        return {value} if isinstance(value, str) else set(value)

    for field in RIGHTS_FIELDS:
        said = [(where, entry[field]) for where, entry in entries if field in entry]
        if values := [value for _, value in said] + [entry[field] for entry in around if field in entry]:
            rights[field] = values[0]
        for where, value in said[1:]:
            if lines(value) != lines(rights[field]) and problems is not None:
                problems.add(f"{where} {source}", f"{field} {value!r} differs from {rights[field]!r} in {said[0][0]}; a work has one", hint=(
                    f"State one {field} for {source} in identity.json, once or the same in {said[0][0]} and {where}: it holds for every file made from it."))
    return rights


def release_rights(manifest, rel):
    """The licence and copyright of a file of a brand release, from its manifest."""
    entries = [manifest.get("rights", {}).get(rel)]
    entries += [a for a in manifest["assets"].values() if rel in (a["svg"], a.get("pdf"), *a["png"].values())]
    entries += [c for c in manifest.get("collections", {}).values() if rel in c["files"]]
    own = next((entry for entry in entries if entry and "licence" in entry), manifest)
    return {field: own[field] for field in RIGHTS_FIELDS if field in own}


def licence_file(brand, licence):
    """The text of a licence of the release: in LICENSES/ of the brand, or of the vendored parent for a
    work taken from it."""
    text = brand["root"] / "LICENSES" / f"{licence}.txt"
    return text if text.is_file() or not brand.get("parent") else brand["parent"]["dir"] / "LICENSES" / f"{licence}.txt"


def profile_names(identity):
    """The platform profiles a brand names in web.profile, in order."""
    named = identity.get("web", {}).get("profile", [])
    return [named] if isinstance(named, str) else list(named)


def check_parent(brand, problems):
    parent = brand["identity"].get("parent")
    if not parent:
        return
    where = f"parent {parent['source']}"
    folder = brand_path(brand["root"], parent["source"])
    if link_problem(brand["root"], folder, problems):
        return
    if not (folder / oc_release.MANIFEST).is_file():
        problems.add(where, "no vendored release (manifest.json is missing)", hint=f"Vendor the release of the parent brand into {parent['source']}, or correct parent.source in identity.json.")
        return
    for problem in oc_release.verify(folder):
        problems.add(where, problem, hint=f"Vendor the parent release into {parent['source']} again, unchanged.")
    try:
        manifest = read_json(folder / oc_release.MANIFEST)
    except ValueError as error:
        problems.add(where, f"{oc_release.MANIFEST} does not parse: {error}", hint=f"Vendor the parent release into {parent['source']} again, unchanged.")
        return
    before = len(problems)
    built_with = mapping(manifest.get("standard")).get("version", "")
    if oc_tools.is_version(built_with) and oc_tools.version_key(built_with) > oc_tools.version_key(base_version()):
        newer_major = oc_tools.version_tuple(built_with)[0] > oc_tools.version_tuple(base_version())[0]
        finding = Finding(where, f"was built with brand-base {built_with}, newer than this {base_version()}", level="error" if newer_major else "warning", hint=(
            f"Vendor brand-base {built_with} or later."))
        (problems if newer_major else brand["notes"]).append(finding)
    schema_problems(manifest, "manifest.schema.json", f"{where}/{oc_release.MANIFEST}", problems, foreign=True)
    if len(problems) > before:
        return
    info = manifest["brand"]
    if manifest.get("version") != parent["version"]:
        problems.add(where, f"is version {manifest.get('version')}, "
                     f"the identity file pins {parent['version']}", hint=f"Vendor version {parent['version']} of the parent into {parent['source']}, or set parent.version in identity.json to {manifest.get('version')}.")
    if info.get("slug") != parent["brand"]:
        problems.add(where, f"is the brand {info.get('slug')!r}, not {parent['brand']!r}", hint=f"Vendor the release of {parent['brand']!r} into {parent['source']}, or correct parent.brand in identity.json.")
    identity = brand["identity"]
    if info.get("slug") == identity["slug"] or info.get("cssPrefix") == identity["cssPrefix"]:
        problems.add(where, "a child brand keeps its own slug and cssPrefix", hint="Give the child brand a slug and a cssPrefix of its own in identity.json.")
    brand["parent"] = {"dir": folder, "relation": parent["relation"], "manifest": manifest}


def check_text(brand, path, problems):
    """A text the release takes, RIGHTS.md or a licence text that exists: a link and an empty file are
    problems, a placeholder of init is a warning."""
    if link_problem(brand["root"], path, problems):
        return
    rel = shown(path, brand["root"])
    if not path.read_bytes().strip():
        problems.add(rel, "is empty", hint=f"Write the text into {rel}; it travels with the release and says what others may do.")
    warn_placeholder(brand, path, rel)


def font_licence_text(font):
    """The licence text of a font in fonts/: its own licenceText, else fonts/<licence>.txt."""
    return font.get("licenceText", f"fonts/{font['licence']}.txt")


def licence_text(brand, licence, text):
    """The text that the release ships as LICENSES/<licence>.txt for a font's licence: the general one from
    LICENSES/ of the brand, or of the parent release whose fonts it inherits, else the font's own text, which
    names the holder of that one font."""
    inherited = brand["font_dir"] / "LICENSES" / f"{licence}.txt"  # only a release holds one next to its fonts
    return next((path for path in (brand["root"] / "LICENSES" / f"{licence}.txt", inherited) if path.is_file()), text)


def check_font_licences(brand):
    """Warns about fonts of one licence with different texts and no general one."""
    texts = {}
    for font in brand["fonts"]:
        if font.get("redistribute", True):
            texts.setdefault(font["licence"], set()).add(brand["font_dir"] / font_licence_text(font))
    for licence, paths in texts.items():
        contents = {path.read_bytes() for path in paths if path.is_file()}
        general = brand["root"] / "LICENSES" / f"{licence}.txt"
        shipped = licence_text(brand, licence, general)
        if len(contents) > 1 and (not shipped.is_file() or shipped.read_bytes() in contents):
            brand["notes"].append(Finding("fonts", f"have different texts of {licence}, and LICENSES/{licence}.txt of "
                                          "the release names the holder of only one of them", level="warning", hint=(
                f"Put the general text into LICENSES/{licence}.txt of the brand (reuse download {licence}); the text "
                "of each font stays in fonts/.")))


# What a font file starts with, by its type; and the endings by which check finds unlisted font files.
FONT_MAGIC = {"woff2": (b"wOF2",), "ttf": (b"\x00\x01\x00\x00", b"true", b"OTTO")}
FONT_FILES = {".woff2", ".woff", ".ttf", ".otf", ".ttc", ".otc", ".eot"}


def check_fonts(brand, problems):
    identity, parent = brand["identity"], brand.get("parent")
    if "fonts" not in identity and parent:
        brand["fonts"], brand["font_dir"], own = parent["manifest"].get("fonts", []), parent["dir"], False
    else:
        brand["fonts"], brand["font_dir"], own = identity.get("fonts", []), brand["identity_dir"], True
    base = brand["font_dir"]
    for i, font in enumerate(brand["fonts"]):
        if not font.get("redistribute", True):
            continue
        where = f"fonts[{i}] {font['family']} {font['style']}"
        path, kind = base / font["file"], font["file"].rpartition(".")[2]
        if own and link_problem(brand["root"], path, problems):
            continue
        if not path.is_file():
            problems.add(where, f"{font['file']} is missing", hint=f"Add {font['file']} next to the identity file, or remove fonts[{i}] from identity.json.")
        elif sha256(path) != font["sha256"]:
            problems.add(where, f"the SHA-256 of {font['file']} does not match", hint=f"Set fonts[{i}].sha256 in identity.json to the SHA-256 of {font['file']} (sha256sum).")
        elif own and not path.read_bytes().startswith(FONT_MAGIC[kind]):
            problems.add(where, f"{font['file']} is no {kind} file", hint=f"Replace {font['file']} with the font itself; a Git LFS pointer (git lfs pull) or a saved web page has the name of a font only.")
        licence = font_licence_text(font)
        if not (base / licence).is_file():
            problems.add(where, f"the licence text {licence} is missing", hint=f"Add the licence text of {font['licence']} as {licence} next to the identity file.")
        else:
            if own:
                check_text(brand, base / licence, problems)
            general = brand["root"] / "LICENSES" / f"{font['licence']}.txt"
            if general.is_file():
                check_text(brand, general, problems)
            rights_problem((base / licence).read_bytes(), licence, licence, problems)
        if not font.get("copyright"):  # a parent release built before fonts had one
            problems.add(where, "has no copyright, which a shipped font's REUSE.toml entry needs", hint=f"Add fonts[{i}].copyright to identity.json, or vendor a parent release built with this brand-base.")
    if own and (base / "fonts").is_dir():
        listed = {font.get("file") for font in brand["fonts"]}
        for path in sorted((base / "fonts").rglob("*")):
            rel = path.relative_to(base).as_posix()
            if path.suffix.lower() in FONT_FILES and rel not in listed:
                brand["notes"].append(Finding("fonts", f"{rel} is not listed in the identity file and not shipped", level="warning", hint=(
                    f"List {rel} under fonts in identity.json, as a .woff2 or .ttf file named in lower case, or move the file out of fonts/.")))
    check_font_licences(brand)


def load_profile(path, where, problems):
    """A platform profile, valid against its schema and named like its file, or None."""
    try:
        profile = read_json(path)
    except ValueError as error:
        problems.add(where, f"does not parse: {error}", hint=f"Repair the JSON of {where}.")
        return None
    before = len(problems)
    schema_problems(profile, "profile.schema.json", where, problems)
    if len(problems) > before:
        return None
    if profile["name"] != path.stem:
        problems.add(where, f"is named {profile['name']!r}; a profile is named like its file", hint=f"Set name in {where} to {path.stem!r}, or rename the file.")
        return None
    return profile


def own_profiles(brand, problems):
    """The brand's own platform profiles by name: profiles/x-<name>.json at the root of a separate
    brand, design/brand/profiles/ in an embedded one. Every file there is checked, used or not; a
    broken one maps to None."""
    folder = brand["identity_dir"] / "profiles" if brand["embedded"] else brand["root"] / "profiles"
    found = {}
    if link_problem(brand["root"], folder, problems):
        return found
    for path in sorted(folder.glob("*.json")) if folder.is_dir() else []:
        where = path.relative_to(brand["root"]).as_posix()
        if link_problem(brand["root"], path, problems):
            found[path.stem] = None
            continue
        if not OWN.match(path.stem):
            problems.add(where, "own platform profiles are named x-<name>; the names of brand-base "
                         "profiles stay theirs", hint=f"Rename {where} to profiles/x-<name>.json and set its name to match.")
            continue
        found[path.stem] = load_profile(path, where, problems)
    return found


def check_web(brand, problems):
    """Loads the platform profiles of web.profile and checks the brand's sources against them."""
    own = own_profiles(brand, problems)
    web = brand["identity"].get("web")
    if not web:
        return
    for key in WEB_COLOURS:
        if key in web and REF.match(web[key])[1].removeprefix("color.palette.") not in brand.get("palette", {}):
            problems.add(f"web.{key}", f"{web[key]} names no colour of color.palette", hint=f"Set web.{key} in identity.json to a colour of color.palette, such as {{color.palette.white}}, or remove it.")
    profiles = []
    for name in profile_names(brand["identity"]):
        if name.startswith("x-"):
            profile = own.get(name)  # None if broken, and then reported already
            if name not in own:
                problems.add("web.profile", f"no own platform profile {name!r} in the brand's profiles/", hint=f"Add profiles/{name}.json to the brand, or remove {name!r} from web.profile in identity.json.")
        elif (PROFILES / f"{name}.json").is_file():
            profile = load_profile(PROFILES / f"{name}.json", f"profiles/{name}.json", problems)
        else:
            problems.add("web.profile", f"unknown platform profile {name!r}; own profiles start with x-", hint="Name a profile of brand-base such as web-2026, or an own x-<name>, in web.profile of identity.json.")
            profile = None
        if profile:
            profiles.append(profile)
    sources, written, filled = web_sources(brand["identity"]), {}, {}
    for profile in profiles:
        if "webmanifest" in profile:
            written.setdefault(profile["webmanifest"], []).append(profile["name"])
        for output in profile["outputs"]:
            key = next((k for k in output["source"] if k in sources), None)
            if key is None:
                if output.get("required"):
                    problems.add("web", f"{output['path']} needs one of {', '.join(output['source'])}", hint=f"Declare one of {', '.join(output['source'])} under web in identity.json.")
                continue
            path = output["path"].replace("{slug}", brand["identity"]["slug"])
            written.setdefault(path, []).append(profile["name"])
            if "usage" in output:
                filled.setdefault(output["usage"], []).append(profile["name"])
            aspect = brand["aspects"].get(sources[key])
            target = output["width"] / output["height"] if "width" in output else 1
            if aspect and abs(aspect / target - 1) > 0.01:
                problems.add(f"web.{key}", f"aspect {aspect:.3f} does not fit {output['path']} ({target:.3f})", hint=f"Give the source of web.{key} in identity.json the aspect ratio {target:.3f} (width divided by height).")
    reserved = RESERVED_DIRS | {c["kind"] for c in brand["identity"].get("collections", [])}
    for path, names in written.items():
        if path.lower() in RESERVED_FILES or path.split("/")[0].lower() in reserved:
            problems.add(f"profile {names[0]}", f"{path} is a file the build writes itself", hint=f"Move {path} in profile {names[0]} to a folder the build does not write itself, such as social/.")
        elif len(names) > 1:
            problems.add(f"profile {names[-1]}", f"{path} is written by {' and '.join(names)}", hint=f"Keep {path} in only one of the profiles {' and '.join(names)}.")
        # The schema keeps paths normalised, so a file below another one shares its prefix.
        for other in sorted(o for o in written if o.startswith(path + "/")):
            problems.add(f"profile {written[other][0]}", f"{other} lies below the file {path} "
                         f"of profile {names[0]}", hint=f"Rename {other} or {path} in the profiles so that no file lies below another.")
    for usage, names in filled.items():
        if len(names) > 1:
            problems.add(f"profile {names[-1]}", f"usage {usage} is filled by {' and '.join(names)}", hint=f"Fill usage {usage} in only one of the profiles {' and '.join(names)}.")
    brand["profiles"] = profiles


def check_rights(brand, entry, where, problems):
    """An own licence of an asset, a collection or an entry of rights needs its text in the brand's LICENSES/."""
    if "licence" in entry and not (brand["root"] / "LICENSES" / f"{entry['licence']}.txt").is_file():
        problems.add(where, f"the licence text LICENSES/{entry['licence']}.txt is missing", hint=f"Add the licence text as LICENSES/{entry['licence']}.txt at the brand root.")


def check_source_rights(brand, problems):
    """Every entry of rights names a source of the release: an SVG of assets[] or web, or a file in the
    folder of a collection. Another path is a mistake that would lose the rights."""
    identity = brand["identity"]
    sources = {posixpath.normpath(s) for s in (*(a["source"] for a in identity["assets"]), *web_sources(identity).values())}
    folders = tuple(posixpath.normpath(c["source"]) + "/" for c in identity.get("collections", []))
    for path, entry in identity.get("rights", {}).items():
        source = posixpath.normpath(path)
        if source not in sources and not (source.startswith(folders) and brand_path(brand["root"], source).is_file()):
            problems.add(f"rights {path}", "is no source of the release", hint=(
                "Correct the path in rights of identity.json to a source of assets[] or web or to a file of a collection, or remove it; a font has its rights in fonts[]."))
        check_rights(brand, entry, f"rights {path}", problems)
        work_rights(brand, source, problems)


def check_parent_licences(brand, sources, problems):
    """A release holds one text per licence name. Where this brand uses files of its parent under a licence
    and has a text of the same name, the texts must say the same: own terms (LicenseRef-…) that differ
    are a problem, since the parent's files would ship under terms their holder never gave; texts of a
    listed licence differ in form only, a warning."""
    parent = brand.get("parent")
    if not parent:
        return
    folder = posixpath.normpath(brand["identity"]["parent"]["source"]) + "/"
    works = {work_rights(brand, source)["licence"] for source in map(posixpath.normpath, sources) if source.startswith(folder)}
    fonts = {f["licence"] for f in brand["fonts"] if brand["font_dir"] == parent["dir"] and f.get("redistribute", True)}

    def words(path):
        return [line.rstrip() for line in path.read_text(encoding="utf-8", errors="replace").rstrip().splitlines()]

    for licence in sorted(works | {licence for licence in fonts if oc_tools.own_terms(licence)}):
        rel = f"LICENSES/{licence}.txt"
        own, given = brand["root"] / rel, parent["dir"] / rel
        if not own.is_file() or not given.is_file() or words(own) == words(given):
            continue
        message = f"differs from {rel} of the parent release, whose files this brand uses; a release has one text per licence"
        if oc_tools.own_terms(licence):
            problems.add(rel, message, hint=f"Take the text of the parent, or give the brand's own terms another name LicenseRef-<name>, in {rel} and in identity.json.")
        else:
            brand["notes"].append(Finding(rel, message, level="warning", hint=f"Take the text of the parent, or the official one (reuse download {licence})."))


def check_collections(brand, problems):
    """Checks the collections (spec/assets.md): every file in a source folder is of a declared type,
    named in lower-case ASCII and of the content its type says; SVGs pass the logo hygiene."""
    root = brand["root"].resolve()
    brand["collections"], kinds = [], set()
    for i, collection in enumerate(brand["identity"].get("collections", [])):
        kind, where = collection["kind"], f"collections[{i}] {collection['kind']}"
        if kind in kinds:
            problems.add(where, "a collection kind has one collection; use subfolders inside it", hint=f"Merge the collections of the collection kind {kind} in identity.json into one and use subfolders.")
        kinds.add(kind)
        check_rights(brand, collection, where, problems)
        folder = brand_path(brand["root"], collection["source"])
        if link_problem(brand["root"], folder, problems):
            continue
        if not folder.is_dir():
            problems.add(where, f"{collection['source']} is missing or outside the brand", hint=f"Create {collection['source']} inside the brand, or correct collections[{i}].source in identity.json.")
            continue
        files = []
        for path in sorted(folder.rglob("*")):
            rel = path.relative_to(folder).as_posix()
            if path.is_dir() and not path.is_symlink():
                continue
            label = f"{collection['source']}/{rel}"
            if not path.resolve().is_relative_to(root) or not path.is_file():
                problems.add(label, "is not a file inside the brand", hint=f"Replace {label} with a regular file inside the brand.")
                continue
            if link_problem(brand["root"], path, problems):
                continue
            if not all(COLLECTION_NAME.match(part) for part in rel.split("/")):
                problems.add(label, "names are lower-case ASCII with hyphens, like every file of a release", hint=f"Rename {label} to lower-case ASCII with hyphens, for example arrow-right.svg.")
                continue
            ext = rel.rpartition(".")[2] if "." in rel.rpartition("/")[2] else ""
            if ext not in collection["types"]:
                problems.add(label, f"is not of a type of the collection ({', '.join(collection['types'])})", hint=f"Remove {label}, or add its type to collections[{i}].types in identity.json.")
                continue
            if ext == "svg":
                check_svg(path, label, problems, brand["notes"])
            elif problem := content_problem(path.read_bytes(), ext):
                problems.add(label, problem, hint=f"Export {label} again as a plain {ext} file without macros, linked templates, images or objects; hyperlinks may use https: or mailto:.")
            else:
                rights_problem(path.read_bytes(), f"{kind}/{rel}", label, problems)
            files.append(rel)
        if not files and not any(p.startswith(f"{collection['source']}/") for p in problems):
            brand["notes"].append(Finding(where, f"{collection['source']} holds no file; the release has no {kind}/", level="warning", hint=f"Add files to {collection['source']}, or remove collections[{i}] from identity.json."))
        brand["collections"].append((collection, files))


def warn_placeholder(brand, path, rel):
    """A file that brand.py init wrote and nobody replaced yet is a warning, not an error."""
    if path.is_file() and any(oc_tools.holds_placeholder(path, mark) for mark in (PLACEHOLDER, HANDBOOK_PLACEHOLDER)):
        note = Finding(rel, "is a placeholder that init wrote", level="warning",
                       hint=f"Replace {rel} with the brand's own content, see {doc('spec/designers.md', brand['root'])}.")
        if note not in brand["notes"]:  # fonts may share a licence text
            brand["notes"].append(note)


def changelog_problem(path, version):
    """Why the changelog has no section for version (Keep a Changelog: ## [1.2.0] - 2026-05-01),
    or None."""
    if not path.is_file():
        return "is missing"
    try:
        found = oc_tools.changelog_section(path.read_text(encoding="utf-8"), version)
    except UnicodeDecodeError:
        return "is not UTF-8"
    return None if found is not None else f"has no section for version {version}"


def check_variants(brand):
    """The logo and the symbol in colour, black and white are recommended (spec/assets.md): the
    missing ones without a reason in deviations are one note, a stated reason is a note of its own,
    and a deviation for a variant the brand has is a warning."""
    identity = brand["identity"]
    deviations = identity.get("deviations", {})
    have = {(a["kind"], a["treatment"]) for a in identity["assets"]}
    used, missing = set(), []
    for kind in RECOMMENDED_KINDS:
        for treatment in RECOMMENDED_TREATMENTS:
            if (kind, treatment) in have:
                continue
            key = next((k for k in (f"{kind}-{treatment}", kind) if k in deviations), None)
            if key is None:
                missing.append(f"{kind}-{treatment}")
            else:
                used.add(key)
    if missing:
        brand["notes"].append(Finding("assets", f"recommended variants the brand does not have: {', '.join(missing)}", level="note", hint=(
            f"Add them where consumers need them (a white logo for dark backgrounds, a black one for one-colour print, "
            f"a symbol for app icons and avatars), see {doc('spec/assets.md', brand['root'])}.")))
    for key in sorted(deviations):
        if key in used:
            brand["notes"].append(Finding(f"deviations.{key}", deviations[key], level="note"))
        else:
            brand["notes"].append(Finding(f"deviations.{key}", "the brand has this variant", level="warning", hint=f"Remove deviations.{key} from identity.json."))


def schema_version_problem(identity, rel, problems):
    """Reports a $schema other than the v1 identity schema, which a file without one follows; True if the
    file follows another major version, whose fields this brand-base cannot read."""
    declared = identity.get("$schema", IDENTITY_ID)
    if declared == IDENTITY_ID:
        return False
    if other := IDENTITY_IDS.fullmatch(str(declared)):
        problems.add(rel, f"follows the identity schema {other[1]}; this brand-base reads v1", hint=(
            f"Vendor a brand-base release that reads {other[1]}; the section Migration of its CHANGELOG.md says what changed."))
        return True
    problems.add(rel, f"$schema {declared!r} is not the identity schema", hint=f'Set "$schema" in {rel} to "{IDENTITY_ID}".')
    return False


def check(root, release=False):
    """Checks a brand; returns the loaded brand and the list of problems. With release, as before a
    build, a changelog without a section for VERSION is a problem, not a warning."""
    root = Path(root)
    problems = Problems()
    brand = {"root": root, "aspects": {}, "notes": []}
    check_base(problems, root)
    if problems:  # a tampered base cannot be trusted to check anything
        return brand, problems
    found = next((root / f for f in IDENTITY_FILES if (root / f).is_file()), None)
    if found is None:
        problems.add(IDENTITY_FILES[0], f"no identity file ({' or '.join(IDENTITY_FILES)})", hint=f"Create {IDENTITY_FILES[0]} (brand.py init {root.as_posix()} writes a skeleton), or {IDENTITY_FILES[1]} for an embedded brand.")
        return brand, problems
    rel = found.relative_to(root).as_posix()
    if link_problem(root, found, problems):
        return brand, problems
    problems.paths = {"identity.json": rel, "tokens.json": (found.parent / "tokens.json").relative_to(root).as_posix()}
    try:
        identity = read_json(found)
    except ValueError as error:
        problems.add(rel, f"does not parse: {error}", hint=f"Repair the JSON of {rel}, saved as UTF-8.")
        return brand, problems
    if isinstance(identity, dict):
        if schema_version_problem(identity, rel, problems):
            return brand, problems
        identity["$schema"] = IDENTITY_ID  # a wrong one is reported above; the rest is still checked
    schema_problems(identity, "identity.schema.json", rel, problems)
    if problems:
        return brand, problems
    embedded = found == root / EMBEDDED
    brand.update(identity=identity, identity_dir=found.parent, embedded=embedded)

    # One version source: VERSION of a separate brand, design/VERSION of an embedded one, which
    # the product's design system shares.
    version = root / ("design/VERSION" if embedded else "VERSION")
    link_problem(root, version, problems)
    link_problem(root, version.with_name("CHANGELOG.md"), problems)  # its section becomes the release notes
    brand["version"] = version.read_text(encoding="utf-8", errors="replace").strip() if version.is_file() else ""
    if not oc_tools.is_version(brand["version"]):
        problems.add(version.relative_to(root).as_posix(), "missing or not a semantic version", hint=f"Write a semantic version without leading zeros, such as 0.1.0, into {version.relative_to(root).as_posix()}.")
    # The changelog lies next to the version source; a release needs its section (Keep a Changelog).
    changelog = version.with_name("CHANGELOG.md")
    if oc_tools.is_version(brand["version"]) and (missing := changelog_problem(changelog, brand["version"])):
        where, hint = changelog.relative_to(root).as_posix(), (
            f"Save {changelog.relative_to(root).as_posix()} as UTF-8." if missing == "is not UTF-8" else
            f"Add a section ## [{brand['version']}] with the changes of this release to "
            f"{changelog.relative_to(root).as_posix()}, see {doc('spec/release.md#changelog', root)}.")
        if release:
            problems.add(where, missing, hint=hint)
        else:
            brand["notes"].append(Finding(where, f"{missing}; build fails without it", hint, level="warning"))
    if not (root / "RIGHTS.md").is_file():
        problems.add("RIGHTS.md", "is missing", hint="Add RIGHTS.md at the brand root: who holds the rights, what consumers may do and whom to ask.")
    else:
        check_text(brand, root / "RIGHTS.md", problems)
        rights_problem((root / "RIGHTS.md").read_bytes(), "RIGHTS.md", "RIGHTS.md", problems)
    # Its strings end up in the manifest, the CSS and the web app manifest.
    rights_problem(json.dumps(identity, ensure_ascii=False).encode(), "manifest.json", "identity.json", problems)
    works = [*identity["assets"], *identity.get("collections", []), *identity.get("rights", {}).values()]
    for licence in sorted({identity["licence"], *(work["licence"] for work in works if "licence" in work)}):
        if (text := root / "LICENSES" / f"{licence}.txt").is_file():
            check_text(brand, text, problems)
    if not (root / "LICENSES" / f"{identity['licence']}.txt").is_file():
        problems.add("licence", f"the licence text LICENSES/{identity['licence']}.txt is missing", hint=f"Add the text of {identity['licence']} as LICENSES/{identity['licence']}.txt at the brand root.")

    check_parent(brand, problems)
    parent = brand.get("parent")
    tokens_path = found.parent / "tokens.json"
    if link_problem(root, tokens_path, problems):
        return brand, problems
    try:
        tokens = read_json(tokens_path) if tokens_path.is_file() else None
    except ValueError as error:
        problems.add("tokens.json", f"does not parse: {error}", hint="Repair the JSON of tokens.json, saved as UTF-8.")
        return brand, problems
    if tokens is not None and not isinstance(tokens, dict):
        problems.add("tokens.json", "is no JSON object", hint="Write the tokens as an object with the group color, see spec/colour.md.")
        return brand, problems
    brand["tokens_merged"] = bool(parent and parent["relation"] == "sub")
    if brand["tokens_merged"]:
        try:
            tokens = merge(read_json(parent["dir"] / "tokens" / "tokens.json"), tokens or {})
        except (OSError, ValueError) as error:
            problems.add(f"parent {identity['parent']['source']}", f"tokens/tokens.json: {error}", hint=f"Vendor the parent release into {identity['parent']['source']} again, unchanged.")
            return brand, problems
    if tokens is None:
        problems.add("tokens.json", f"is missing next to {rel}", hint=f"Add tokens.json next to {rel} with the palette and the five roles.")
        tokens = {}
    brand["tokens"], brand["tokens_path"] = tokens, tokens_path
    rights_problem(json.dumps(tokens, ensure_ascii=False).encode(), "tokens/tokens.json", "tokens.json", problems)
    brand["palette"], brand["contexts"], brand["pairs"] = check_tokens(tokens, problems, brand["notes"])
    for ctx, rows in contrast_report(brand["contexts"], brand["pairs"]).items():
        for row in rows:
            if not row["pass"]:
                problems.add("contrast", f"{ctx}: {row['foreground']} on {row['background']} is "
                             f"{row['ratio']}:1, needs {row['minimum']}:1", hint=contrast_hint(ctx, row))

    names = {}
    for i, asset in enumerate(identity["assets"]):
        where = f"assets[{i}] {asset['source']}"
        for part in NAME_PARTS:
            value = asset.get(part)
            if value and value.startswith("x-") and value not in identity.get("vocabulary", {}).get(part, []):
                problems.add(where, f"{part} {value!r} is not declared in vocabulary.{part}", hint=f"Add {value!r} to vocabulary.{part} in identity.json, or use a registered value.")
        surface = asset["surface"]
        if surface.startswith("brand-") and surface[6:] not in map(palette_name, brand["palette"]):
            problems.add(where, f"surface {surface!r} names no colour of color.palette", hint=f"Add the colour {surface[6:]!r} to color.palette in tokens.json, or change the surface of the asset.")
        name = asset_name(asset)
        if name in names:
            problems.add(where, f"gives the same file name as assets[{names[name]}]: "
                         f"{identity['slug']}-{name}", hint="Give one of the two assets in identity.json another layout, addition, treatment or surface.")
        names.setdefault(name, i)
    if not any(a["surface"] == "light" for a in identity["assets"]):
        problems.add("assets", "no asset on the surface light (usage.onLight)", hint="Add an asset on the surface light to identity.json, usually the primary logo in colour.")
    check_variants(brand)
    for i, asset in enumerate(identity["assets"]):
        check_rights(brand, asset, f"assets[{i}] {asset['source']}", problems)
    check_collections(brand, problems)
    check_source_rights(brand, problems)

    sources = [a["source"] for a in identity["assets"]] + list(web_sources(identity).values())
    for source in dict.fromkeys(sources):
        path = brand_path(root, source)
        if link_problem(root, path, problems):
            continue
        if not path.resolve().is_relative_to(root.resolve()) or not path.is_file():
            problems.add(source, "is missing or outside the brand", hint=f"Add {source} to the brand, or correct the path in identity.json.")
            continue
        licence = work_rights(brand, source, problems).get("licence", identity["licence"])
        text = licence_file(brand, licence)
        if text.is_file() and text.parent == root / "LICENSES":
            check_text(brand, text, problems)
        elif parent and not text.is_file():
            problems.add(source, f"the licence text LICENSES/{licence}.txt is missing", hint=f"Add the licence text as LICENSES/{licence}.txt at the brand root.")
        brand["aspects"][source] = check_svg(path, source, problems, brand["notes"])
        for asset in identity["assets"] if brand["aspects"][source] else []:
            if asset["source"] == source and (wrong := treatment_problem(path.read_bytes(), asset["treatment"])):
                brand["notes"].append(Finding(source, wrong, level="warning", hint=(
                    f"Correct the colours of {source}, with a fill on every shape, or give the asset in identity.json the treatment it has, such "
                    f"as color; {doc('spec/naming.md', root)} says what each treatment is.")))
        warn_placeholder(brand, path, source)
    for file in (rel, problems.paths["tokens.json"]):
        warn_placeholder(brand, root / file, file)
    check_web(brand, problems)
    check_fonts(brand, problems)
    check_parent_licences(brand, [*sources, *(f"{c['source']}/{rel}" for c, files in brand["collections"] for rel in files)], problems)
    return brand, problems


# Building ---------------------------------------------------------------------------------------


def renderer():
    """The versions of rsvg-convert and of the cairo it renders with, which decide the bytes of
    every PNG and PDF (rsvg-convert --version; older versions name only themselves)."""
    out = subprocess.run(["rsvg-convert", "--version"], check=True, capture_output=True,
                         stdin=subprocess.DEVNULL).stdout.decode("utf-8", "replace")
    found = {}
    if version := re.search(r"rsvg-convert version (\S+)", out):
        found["rsvg-convert"] = version[1]
    if version := re.search(r"^\s*cairo (\S+)", out, re.M):
        found["cairo"] = version[1]
    return found


def renderer_change(current, rebuilt):
    """Why a release differs from its rebuild if the renderer changed, on which the bytes of PNG
    and PDF depend, or None."""
    def recorded(folder):
        try:
            return read_json(Path(folder) / oc_release.MANIFEST).get("renderer")
        except (OSError, ValueError, AttributeError):
            return None

    old, new = recorded(current), recorded(rebuilt)
    if not old or old == new:
        return None

    def named(versions):
        return " with ".join(f"{tool} {version}" for tool, version in sorted(versions.items(), reverse=True))

    return (f"was built with {named(old)}, this build uses {named(new or {})}; PNG and PDF files differ "
            "with the renderer")


def render(source, fmt, width=None, height=None):
    """Renders an SVG to PNG or PDF with rsvg-convert; PDFs get the fixed date EPOCH."""
    command = ["rsvg-convert", "--format", fmt]
    if width:
        command += ["--width", str(width), "--height", str(height)]
    # A fixed date, whatever SOURCE_DATE_EPOCH the environment sets, keeps `build --check` stable.
    env = dict(os.environ, SOURCE_DATE_EPOCH=EPOCH)
    source = Path(source).resolve()  # absolute, so a file name can never read as an option
    return subprocess.run(
        [*command, str(source)], check=True, capture_output=True, env=env, stdin=subprocess.DEVNULL
    ).stdout


def ico(frames):
    """A PNG-in-ICO file from square PNG frames."""
    header = struct.pack("<HHH", 0, 1, len(frames))
    offset, entries = 6 + 16 * len(frames), b""
    for png in frames:
        width, height = struct.unpack(">II", png[16:24])
        entries += struct.pack("<BBBBHHII", width % 256, height % 256, 0, 0, 1, 32, len(png), offset)
        offset += len(png)
    return header + entries + b"".join(frames)


def brand_css(identity, palette, contexts):
    prefix = identity["cssPrefix"]

    def block(selector, values, indent=""):
        lines = [f"{indent}{selector} {{"]
        lines += [f"{indent}  --{prefix}-{name}: {value[4]};" for name, value in values.items()]
        return lines + [f"{indent}}}"]

    name = identity["name"].replace("*/", "* /")
    lines = [f"/* Brand colours of {name}, built from tokens.json. Do not edit. */", ""]
    lines += block(":root", {f"palette-{palette_name(n)}": c for n, c in palette.items()}) + [""]
    lines += block(':root,\n[data-theme="light"]', contexts["light"])
    if "dark" in contexts:
        lines += ["", "@media (prefers-color-scheme: dark) {"]
        lines += block(':root:not([data-theme="light"])', contexts["dark"], "  ")
        lines += ["}", ""] + block('[data-theme="dark"]', contexts["dark"])
    return "\n".join(lines) + "\n"


def css_string(text):
    """A CSS string literal: quotes, backslashes and control characters escaped."""
    return '"' + re.sub(r'["\\\x00-\x1f\x7f]', lambda m: f"\\{ord(m[0]):x} ", text) + '"'


def web_fonts(fonts):
    """The shipped fonts with a rule in fonts.css: all but those for office programs (web: false)."""
    return [font for font in fonts if font.get("redistribute", True) and font.get("web", True)]


def fonts_css(fonts):
    rules = []
    for font in fonts:
        subset = f"  unicode-range: {font['unicodeRange']};\n" if "unicodeRange" in font else ""
        url = font["file"].removeprefix("fonts/")
        fmt = "woff2" if url.endswith(".woff2") else "truetype"
        rules.append(
            f'@font-face {{\n  font-family: {css_string(font["family"])};\n  font-style: {font["style"]};\n'
            f'  font-weight: {font.get("weight", 400)};\n  font-display: swap;\n'
            f'  src: url("{url}") format("{fmt}");\n{subset}}}\n'
        )
    return "\n".join(rules)


toml_string = oc_tools.toml_string


def reuse_toml(release, annotations):
    """REUSE.toml of a brand release from (paths, copyright, licence) in order: the brand's rights
    first, then assets, collections and fonts with their own (REUSE 3.3: the last match wins). It
    keeps the default precedence `closest`, which leaves the consumer's REUSE.toml out of the
    release; the release stays authoritative because no shipped file states rights of its own
    (rights_marker)."""
    return oc_tools.reuse_toml(
        [oc_tools.reuse_annotation(paths[0] if len(paths) == 1 else list(paths), licence, copyright)
         for paths, copyright, licence in annotations],
        f"Licensing of the release {release}, written by brand-base. Do not edit.")


PREVIEW = "preview/index.html"
IMAGE_TYPES = {"svg", "png", "jpg", "gif", "webp", "avif"}
PREVIEW_CSS = """\
body{margin:0;padding:24px;font:15px/1.5 system-ui,sans-serif;color:#1a1a1a;background:#fff}
h1{font-size:24px;margin:0 0 4px}h2{font-size:18px;margin:32px 0 8px}h3{font-size:15px;margin:0 0 8px}
section{border:1px solid #8884;border-radius:8px;padding:16px;margin:12px 0}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:12px}
figure{margin:0}figcaption{font-size:13px;margin-top:6px}
.surface{display:flex;align-items:center;justify-content:center;height:120px;border-radius:6px;
box-shadow:inset 0 0 0 1px #8888;padding:12px}
.surface img{max-width:100%;max-height:100%}
.any,.photo{background:repeating-conic-gradient(#ccc 0 25%,#eee 0 50%) 0 0/16px 16px}
.swatch{display:flex;gap:8px;align-items:center;font-size:13px}
.chip{flex:none;width:40px;height:40px;border-radius:6px;box-shadow:inset 0 0 0 1px #8888}
table{display:block;overflow-x:auto;border-collapse:collapse;font-size:13px}th,td{padding:6px 8px;text-align:left;
border-bottom:1px solid #ddd;vertical-align:middle}
.sample{display:inline-block;padding:2px 8px;border-radius:4px;font-weight:600}
.fail{color:#b00020;font-weight:700}code{font-size:12px}
.thumb{max-width:96px;max-height:48px;background:repeating-conic-gradient(#ccc 0 25%,#eee 0 50%) 0 0/8px 8px}
"""


GENERIC_FAMILIES = {"serif", "sans-serif", "monospace", "cursive", "fantasy", "system-ui", "ui-serif",
                    "ui-sans-serif", "ui-monospace", "ui-rounded", "math", "emoji", "fangsong"}


def css_family(name):
    """One family of a font-family list: a generic family as a keyword, any other as a CSS string."""
    name = name.strip().strip("\"'").strip()
    return name if name in GENERIC_FAMILIES else css_string(name)


def preview_html(brand, manifest_extra, report):
    """A static page of the release (preview/index.html): the logos on their surfaces, the palette,
    the roles per context, the contrast pairs, the files per purpose, fonts and collections. It
    loads only files of the release, by relative paths, and escapes every value it shows."""
    identity, prefix = brand["identity"], brand["identity"]["cssPrefix"]
    e = html.escape

    def src(rel):
        return e("../" + urllib.parse.quote(rel))

    def chip(hex_value):
        return f'<span class="chip" style="background:{e(hex_value)}"></span>'

    def surface(name):
        """The class and style of an artwork's surface: a context's background or a palette colour."""
        contexts = brand["contexts"]
        if name in contexts and contexts[name].get("background"):
            return "", f' style="background:{e(contexts[name]["background"][4])}"'
        if name == "dark":
            return "", ' style="background:#1a1a1a"'
        named = {palette_name(p): c for p, c in brand["palette"].items() if c}
        if name.startswith("brand-") and name[6:] in named:
            return "", f' style="background:{e(named[name[6:]][4])}"'
        return f" {e(name if name in ('photo', 'any') else 'any')}", ""

    rights = identity["copyright"]
    rights = "; ".join(rights) if isinstance(rights, list) else rights
    out = [
        "<!doctype html>", '<html lang="en">', "<head>", '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>{e(identity['name'])} {e(brand['version'])}</title>",
    ]
    if web_fonts(brand["fonts"]):
        out.append('<link rel="stylesheet" href="../fonts/fonts.css">')
    out += [
        "<style>", PREVIEW_CSS.rstrip("\n"), "</style>", "</head>", "<body>",
        f"<h1>{e(identity['name'])}</h1>",
        f"<p>Release <code>{e(identity['release'])}</code> {e(brand['version'])}, built with brand-base "
        f"{e(base_version())}. Licence <code>{e(identity['licence'])}</code>; rights held by {e(rights)}, "
        "see <a href=\"../RIGHTS.md\">RIGHTS.md</a>. Written by brand.py; files are found through "
        "<a href=\"../manifest.json\">manifest.json</a>.</p>",
        "<h2>Logos</h2>", '<div class="grid">',
    ]
    for name, asset in manifest_extra["assets"].items():
        css_class, style = surface(asset["surface"])
        widths = ", ".join(asset["png"])
        minimum = f'minimum width {asset["minWidth"]} px · ' if "minWidth" in asset else ""
        out.append(
            f'<figure><div class="surface{css_class}"{style}><img src="{src(asset["svg"])}" '
            f'alt="{e(identity["name"])}: {e(name)}"></div><figcaption><code>{e(name)}</code><br>'
            f'{minimum}PNG {e(widths)} · <a href="{src(asset["pdf"])}">PDF</a>'
            "</figcaption></figure>")
    out += ["</div>", "<h2>Palette</h2>", '<div class="grid">']
    for path, value in brand["palette"].items():
        out.append(f'<div class="swatch">{chip(value[4])}<span><code>color.palette.{e(path)}</code><br>'
                   f"{e(value[4])} · <code>--{e(prefix)}-palette-{e(palette_name(path))}</code></span></div>")
    out.append("</div>")
    out.append("<h2>Roles</h2>")
    for ctx, values in brand["contexts"].items():
        background, text = values["background"][4], values.get("text", values["background"])[4]
        out += [f'<section style="background:{e(background)};color:{e(text)}">', f"<h3>{e(ctx)}</h3>",
                '<div class="grid">']
        for role, value in values.items():
            out.append(f'<div class="swatch">{chip(value[4])}<span><code>{e(role)}</code><br>{e(value[4])} · '
                       f"<code>--{e(prefix)}-{e(role)}</code></span></div>")
        out += ["</div>", "</section>"]
    out += ["<h2>Contrast</h2>", "<table>",
            "<tr><th>Context</th><th>Pair</th><th>Sample</th><th>Ratio</th><th>Minimum</th><th>Result</th></tr>"]
    for ctx, rows in report.items():
        values = brand["contexts"][ctx]
        for row in rows:
            fg, bg = values[row["foreground"]][4], values[row["background"]][4]
            result = "pass" if row["pass"] else '<span class="fail">fail</span>'
            out.append(
                f"<tr><td>{e(ctx)}</td><td><code>{e(row['foreground'])}</code> on <code>{e(row['background'])}"
                f'</code></td><td><span class="sample" style="color:{e(fg)};background:{e(bg)}">Aa</span></td>'
                f"<td>{row['ratio']}:1</td><td>{row['minimum']}:1</td><td>{result}</td></tr>")
    out += ["</table>", "<h2>Files per purpose</h2>", "<table>"]
    for purpose, rel in manifest_extra["usage"].items():
        thumb = (f'<img class="thumb" src="{src(rel)}" alt="">' if rel.rpartition(".")[2] in IMAGE_TYPES else "")
        out.append(f'<tr><td><code>{e(purpose)}</code></td><td>{thumb}</td><td><a href="{src(rel)}">{e(rel)}</a></td></tr>')
    out.append("</table>")
    if brand["fonts"]:
        out += ["<h2>Fonts</h2>", "<table>"]
        for font in brand["fonts"]:
            shipped = font.get("redistribute", True)
            families = [font["family"]] if shipped else font.get("fallback", "sans-serif").split(",")
            family = ",".join(css_family(f) for f in families)
            weight = str(font.get("weight", 400)).split(" ")[0]  # a variable font's range shows its lightest weight
            style = f"font-family:{family},sans-serif;font-style:{font['style']};font-weight:{weight};font-size:20px"
            note = "" if shipped else " · not shipped, shown in its fallback"
            out.append(f"<tr><td><code>{e(font['family'])}</code><br>{e(font['style'])} {e(str(font.get('weight', 400)))}"
                       f'{e(note)}</td><td style="{e(style)}">The quick brown fox jumps over the lazy dog 0123456789</td></tr>')
        out.append("</table>")
    for kind, entry in manifest_extra.get("collections", {}).items():
        out += [f"<h2>Collection {e(kind)}</h2>", '<div class="grid">']
        for rel in entry["files"]:
            thumb = (f'<img class="thumb" src="{src(rel)}" alt="">' if rel.rpartition(".")[2] in IMAGE_TYPES else "")
            out.append(f'<div class="swatch">{thumb}<a href="{src(rel)}">{e(rel)}</a></div>')
        out.append("</div>")
    out += ["</body>", "</html>", ""]
    return "\n".join(out)


def build(root, out, notes=None):
    """Builds the release of a brand into out (a new or empty folder); returns the problems and adds
    the notes and warnings of the check to notes. Raises ToolError if rsvg-convert cannot run."""
    root, out = Path(root), Path(out)
    brand, problems = check(root, release=True)
    if notes is not None:
        notes.extend(brand["notes"])
    if problems:
        return problems
    if not shutil.which("rsvg-convert"):
        raise ToolError("rsvg-convert not found; it comes with librsvg")
    with tempfile.TemporaryDirectory() as tmp:
        try:
            return write_release(brand, root, out, Path(tmp))
        except ValueError as error:
            return [Finding("release", str(error), hint="Report this: a path of the release left its folder.")]
        except RenderError as error:
            source, message = error.args
            return [Finding(source, f"rsvg-convert cannot render it: {message}", hint=(
                f"Correct {source}, for example a viewBox of an extreme aspect ratio, which gives an image that is too large, or export it again as plain SVG."))]
        except subprocess.CalledProcessError as error:
            raise ToolError(f"rsvg-convert failed: {error.stderr.decode(errors='replace').strip()}") from error


def write_release(brand, root, out, tmp):
    """Writes the release of a checked brand into out; tmp holds the sanitised SVG sources."""
    identity, slug = brand["identity"], brand["identity"]["slug"]
    problems = Problems()
    cleaned = {}

    def take(path):
        """The bytes of a source. The check refuses links; this guard holds for any future field too."""
        links = Problems()
        if link_problem(root, path, links):
            raise ValueError(links[0])
        return path.read_bytes()

    def clean(rel):
        """The sanitised copy of a source: every SVG ships as it, and PNG and PDF render from it."""
        if rel not in cleaned:
            cleaned[rel] = tmp / f"{len(cleaned)}.svg"
            cleaned[rel].write_bytes(sanitise_svg(take(brand_path(root, rel)), title=identity["name"]))
        return cleaned[rel]

    def draw(rel, *arguments):
        """A source rendered to PNG or PDF."""
        try:
            return render(clean(rel), *arguments)
        except subprocess.CalledProcessError as error:
            raise RenderError(rel, error.stderr.decode(errors="replace").strip().replace(str(cleaned[rel].resolve()), rel)) from error

    def put(rel, data):
        # The checks keep every path inside the release; this guard holds for any future field too.
        path = (out / rel).resolve()
        if posixpath.normpath(rel) != rel or not path.is_relative_to(out.resolve()):
            raise ValueError(f"{rel}: is no normalised path inside the release")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))

    # REUSE.toml: the brand's rights for every file, then each file group with rights of its own.
    annotations = [(["**"], identity["copyright"], identity["licence"])]
    licences = {identity["licence"]: root / "LICENSES" / f"{identity['licence']}.txt"}

    file_rights = {}  # of the files the manifest has no entry for, by path

    def own_rights(rights, paths, entry=None):
        """Records the rights of a work (work_rights) for the files made from it: in REUSE.toml, and in
        their manifest entry or, without one, under rights. The missing one is the brand's."""
        if not rights:
            return
        licence = rights.get("licence", identity["licence"])
        stated = {"licence": licence, "copyright": rights.get("copyright", identity["copyright"])}
        annotations.append((paths, stated["copyright"], licence))
        licences.setdefault(licence, licence_file(brand, licence))
        if entry is None:
            file_rights.update((path, stated) for path in paths)
        else:
            entry.update(stated)

    shapes = {**DEFAULT_SHAPES, **identity.get("shapes", {})}
    assets, usage = {}, {}
    for asset in identity["assets"]:
        name, source = asset_name(asset), asset["source"]
        aspect = brand["aspects"][source]
        entry = {"svg": f"logo/svg/{slug}-{name}.svg", "png": {}, "pdf": f"logo/pdf/{slug}-{name}.pdf"}
        put(entry["svg"], clean(source).read_bytes())
        series = shapes["wide" if aspect >= WIDE else "square"]
        for width in sorted(set(series) | set(asset.get("widths", []))):
            entry["png"][str(width)] = f"logo/png/{slug}-{name}-{width}.png"
            put(entry["png"][str(width)], draw(source, "png", width, max(1, round(width / aspect))))
        put(entry["pdf"], draw(source, "pdf"))
        entry["aspect"] = round(aspect, 4)
        if "px" in asset.get("minWidth", {}):
            entry["minWidth"] = asset["minWidth"]["px"]
        entry["surface"] = asset["surface"]
        own_rights(work_rights(brand, asset["source"]), [entry["svg"], *entry["png"].values(), entry["pdf"]], entry)
        assets[name] = entry

    collections = {}
    for collection, files in brand["collections"]:
        kind, folder = collection["kind"], brand_path(root, collection["source"])
        entry = {"files": [f"{kind}/{rel}" for rel in files]}
        for rel in files:
            data = take(folder / rel)
            put(f"{kind}/{rel}", sanitise_svg(data) if rel.endswith(".svg") else data)
        own = {field: collection[field] for field in RIGHTS_FIELDS if field in collection}
        own_rights(own, [f"{kind}/**"], entry)
        for rel in files:  # a file that is also a source of its own, or of an inner collection
            if (rights := work_rights(brand, f"{collection['source']}/{rel}")) != own:
                own_rights(rights, [f"{kind}/{rel}"])
        collections[kind] = entry

    def pick(surface):
        found = [a for a in identity["assets"] if a["surface"] == surface]
        found.sort(key=lambda a: (a["kind"] != "logo", a["treatment"] != "color"))
        return assets[asset_name(found[0])] if found else None

    usage["onLight"], usage["print"] = pick("light")["svg"], pick("light")["pdf"]
    if pick("dark"):
        usage["onDark"] = pick("dark")["svg"]

    alt, sources, light = {}, web_sources(identity), brand["contexts"]["light"]
    made = {}  # a web source to the files made from it
    for profile in brand.get("profiles", []):
        icons = []
        for output in profile["outputs"]:
            key = next((k for k in output["source"] if k in sources), None)
            if key is None:
                continue
            path, source = output["path"].replace("{slug}", slug), sources[key]
            made.setdefault(source, []).append(path)
            if output["format"] == "svg":
                put(path, clean(source).read_bytes())
            elif output["format"] == "png":
                put(path, draw(source, "png", output["width"], output["height"]))
            else:
                put(path, ico([draw(source, "png", size, size) for size in output["sizes"]]))
            if "usage" in output:
                usage[output["usage"]] = path
            if key == "linkPreview":
                alt[path] = identity["web"]["linkPreview"]["alt"]
            if "webmanifest" in output and "webmanifest" in profile:
                icons.append({
                    "src": posixpath.relpath(path, posixpath.dirname(profile["webmanifest"])),
                    "sizes": f"{output['width']}x{output['height']}" if "width" in output else "any",
                    "type": "image/svg+xml" if output["format"] == "svg" else "image/png",
                    "purpose": output["webmanifest"],
                })
        if icons:
            webmanifest = {
                "name": identity["name"],
                "short_name": identity["web"].get("shortName", identity["name"]),
                "icons": icons,
            }
            for key, (field, role) in WEB_COLOURS.items():
                chosen = identity["web"].get(key)
                webmanifest[field] = (brand["palette"][REF.match(chosen)[1].removeprefix("color.palette.")][4]
                                      if chosen else light[role][4])
            put(profile["webmanifest"], json.dumps(webmanifest, indent=2) + "\n")
    for source, paths in made.items():
        own_rights(work_rights(brand, source), paths)

    if brand["tokens_merged"]:
        put("tokens/tokens.json", json.dumps(brand["tokens"], indent=2, ensure_ascii=False) + "\n")
    else:
        put("tokens/tokens.json", take(brand["tokens_path"]))
    put("tokens/brand.css", brand_css(identity, brand["palette"], brand["contexts"]))
    put("tokens/contrast.json", json.dumps(contrast_report(brand["contexts"], brand["pairs"]), indent=2) + "\n")

    shipped = [f for f in brand["fonts"] if f.get("redistribute", True)]
    for font in shipped:
        put(font["file"], take(brand["font_dir"] / font["file"]))
        licence = font_licence_text(font)
        put(licence, take(brand["font_dir"] / licence))
    if web_fonts(shipped):
        put("fonts/fonts.css", fonts_css(web_fonts(shipped)))
    put("RIGHTS.md", take(root / "RIGHTS.md"))
    # The licence texts and REUSE.toml, so the release is REUSE-compliant wherever it is vendored.
    for font in shipped:
        licence = font_licence_text(font)
        annotations.append(([font["file"], licence], font["copyright"], font["licence"]))
        licences.setdefault(font["licence"], licence_text(brand, font["licence"], brand["font_dir"] / licence))
    for licence, text in licences.items():
        put(f"LICENSES/{licence}.txt", take(text))
    put("REUSE.toml", reuse_toml(identity["release"], annotations))

    extra = {
        "brand": {"slug": slug, "name": identity["name"], "cssPrefix": identity["cssPrefix"]},
        "licence": identity["licence"],
        "copyright": identity["copyright"],
        "usage": {key: usage[key] for key in [*USAGE, *sorted(k for k in usage if k.startswith("x-"))]
                  if key in usage},
        "assets": assets,
    }
    if collections:
        extra["collections"] = collections
    if brand["fonts"]:
        extra["fonts"] = brand["fonts"]
    if alt:
        extra["alt"] = alt
    if file_rights:
        extra["rights"] = file_rights
    if versions := renderer():
        extra["renderer"] = versions
    extra["roles"] = {ctx: [r for r in values if r != "background"] for ctx, values in brand["contexts"].items()}
    put(PREVIEW, preview_html(brand, extra, contrast_report(brand["contexts"], brand["pairs"])))
    # Defence in depth: no shipped file may state rights of its own (rights_marker).
    for path in sorted(p for p in out.rglob("*") if p.is_file()):
        rel = path.relative_to(out).as_posix()
        rights_problem(path.read_bytes(), rel, rel, problems)
    if problems:
        return problems
    manifest = oc_release.write_manifest(
        out, identity["release"], brand["version"],
        standard={"name": STANDARD, "version": base_version()}, extra=extra,
    )
    schema_problems(manifest, "manifest.schema.json", "manifest.json", problems)
    if problems:
        return problems
    oc_release.write_sha256sums(out)
    return []


def compare_trees(current, rebuilt):
    """Differences of a folder from its rebuild, file by file and byte for byte."""
    missing, stray, differing = oc_tools.compare_trees(rebuilt, current)
    return sorted(
        [f"{rel}: missing, the rebuild has it" for rel in missing]
        + [f"{rel}: stray, the rebuild does not have it" for rel in stray]
        + [f"{rel}: differs from the rebuild" for rel in differing]
    )


def default_out(root):
    """Where a brand's release goes: dist/ of a separate brand, dist/brand/ of the product that
    embeds one (next to dist/design-system/ of its design system)."""
    root = Path(root)
    separate = (root / SEPARATE).is_file() or not (root / EMBEDDED).is_file()
    return root / ("dist" if separate else "dist/brand")


def replace_dir(fresh, out):
    """Replaces out with the release in fresh; refuses anything but a missing or empty folder or an
    earlier release of the same name (oc_release.replace_problem)."""
    problem = oc_release.replace_problem(out, read_json(Path(fresh) / oc_release.MANIFEST)["name"])
    if problem:
        raise SystemExit(problem)
    oc_tools.replace_folder(fresh, out)


# Init -------------------------------------------------------------------------------------------

PLACEHOLDER = "Placeholder of brand.py init"
HANDBOOK_PLACEHOLDER = "PLACEHOLDER written by handbook.py init"  # a licence text that init-repository wrote
TEAL, INK, PAPER, MINT = "#0f766e", "#1c1917", "#fafaf7", "#5eead4"


def placeholder_svg(name, what, shape, colours):
    """A simple placeholder artwork without text: a rounded square with a dot, with bars beside it
    for a horizontal logo or below it for a stacked one. colours: (mark, dot, bars)."""
    mark, dot, bars = colours
    title = escape(f"{PLACEHOLDER}: {what} of {name}; replace it")
    width, height, x, y = {"horizontal": (256, 64, 4, 4), "stacked": (128, 128, 36, 8)}.get(shape, (64, 64, 4, 4))
    lines = [f'<svg xmlns="{SVG_NS}" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img">',
             f"  <title>{title}</title>",
             f'  <rect x="{x}" y="{y}" width="56" height="56" rx="12" fill="{mark}"/>',
             f'  <circle cx="{x + 28}" cy="{y + 28}" r="14" fill="{dot}"/>']
    if shape == "horizontal":
        lines += [f'  <rect x="76" y="14" width="160" height="10" rx="5" fill="{bars}"/>',
                  f'  <rect x="76" y="30" width="120" height="10" rx="5" fill="{bars}"/>']
    elif shape == "stacked":
        lines += [f'  <rect x="14" y="80" width="100" height="10" rx="5" fill="{bars}"/>',
                  f'  <rect x="24" y="98" width="80" height="10" rx="5" fill="{bars}"/>']
    return "\n".join(lines + ["</svg>", ""])


def colour_token(hex_value):
    rgb = [round(int(hex_value[i : i + 2], 16) / 255, 3) for i in (1, 3, 5)]
    return {"$value": {"colorSpace": "srgb", "components": rgb, "hex": hex_value}}


def init_tokens(dark):
    roles = {"text": "ink", "brand": "teal", "on-brand": "paper", "brand-text": "teal", "focus": "ink",
             "focus-on-brand": "paper"}
    color = {
        "$type": "color",
        "$description": f"{PLACEHOLDER}: replace these colours with the brand's.",
        "palette": {n: colour_token(h) for n, h in (("paper", PAPER), ("ink", INK), ("teal", TEAL), ("mint", MINT))},
        "context": {"light": {"background": {"$value": "{color.palette.paper}"}}},
        "role": {"light": {r: {"$value": f"{{color.palette.{n}}}"} for r, n in roles.items()}},
    }
    if dark:
        roles = {"text": "paper", "brand": "teal", "on-brand": "paper", "brand-text": "mint", "focus": "paper",
                 "focus-on-brand": "paper"}
        color["context"]["dark"] = {"background": {"$value": "{color.palette.ink}"}}
        color["role"]["dark"] = {r: {"$value": f"{{color.palette.{n}}}"} for r, n in roles.items()}
    return {"color": color}


RELEASE_SCRIPT = "scripts/release"  # of a separate brand; an embedded one is released with its product
COMMANDS_HEADING = re.compile(r"^##\s+Commands\s*$", re.I)


def init_commands(embedded):
    """The lines of the brand's commands for the section Commands of AGENTS.md."""
    tool = "python3 external/brand-base/tools/brand.py"
    dist = "dist/brand/" if embedded else "dist/"
    return [f"- `{tool} check .` – checks the brand: identity file, SVG sources, colours and contrast.",
            f"- `{tool} build .` – builds the release of the brand into `{dist}`.",
            f"- `{tool} build . --check` – confirms that `{dist}` is up to date.",
            *([] if embedded else [f"- `{RELEASE_SCRIPT}` – makes the release of the version in `VERSION`; `--dry-run` "
                                   "tries it, and only `--publish` pushes and publishes."])]


def init_files(args):
    """The files of a new brand by path relative to the target root, and its identity."""
    slug = args.slug or re.sub(r"[^a-z0-9]+", "-", args.dir.resolve().name.lower()).strip("-") or "brand"
    name = args.name or " ".join(part.capitalize() for part in slug.split("-"))
    prefix = args.css_prefix or "".join(part[0] for part in slug.split("-") if part)
    if not re.match(r"^[a-z]", prefix):
        prefix = "b" + prefix
    licence, copyright = args.licence, args.copyright  # the owner's choice, never a default
    home = "design/brand" if args.embedded else "src"
    readme = f"{home}/README.md" if args.embedded else "README.md"
    version_file = "design/VERSION" if args.embedded else "VERSION"
    changelog = "design/CHANGELOG.md" if args.embedded else "CHANGELOG.md"
    # The primary logo: horizontal, stacked, or one form only (layout none), such as a crest or seal.
    shape = args.layout if args.layout != "none" else "square"
    artwork = {
        f"{home}/logo/logo-color.svg": ("logo", shape, (TEAL, PAPER, INK)),
        f"{home}/logo/symbol-color.svg": ("symbol", "square", (TEAL, PAPER, INK)),
        f"{home}/web/favicon.svg": ("favicon", "square", (TEAL, PAPER, INK)),
    }
    assets = []
    for kind in ("logo", "symbol"):
        for treatment, surface in (("color", "light"),):
            asset = {"source": f"{home}/logo/{kind}-{treatment}.svg", "kind": kind}
            if kind == "logo" and args.layout != "none":
                asset["layout"] = args.layout
            asset.update(treatment=treatment, surface=surface, clearSpace=0.5 if kind == "logo" else 0.25)
            assets.append(asset)
    identity = {
        "$schema": IDENTITY_ID,
        "slug": slug, "name": name, "cssPrefix": prefix, "release": args.release or f"{slug}/brand",
        "licence": licence, "copyright": copyright, "assets": assets,
        "web": {"profile": "web-2026", "favicon": f"{home}/web/favicon.svg"},
    }
    known = BASE / "LICENSES" / f"{licence}.txt"
    # The licence text is a placeholder only when init writes one: neither the base ships the text nor
    # does the folder hold it already, as when the people put their terms there before init.
    kept = (args.dir / "LICENSES" / f"{licence}.txt").exists()
    terms = (f"the terms in `LICENSES/{licence}.txt` and " if not known.is_file() and not kept else "")
    if known.is_file():
        licence_text = known.read_text(encoding="utf-8")
    elif oc_tools.own_terms(licence):
        licence_text = (f"{PLACEHOLDER}: the terms of {licence}.\n\nReplace this text with the terms under "
                        f"which others may use the files of the release of {name}, for example\n"
                        f"\"All rights reserved. The files may be used unchanged to refer to {name}.\"\n\n"
                        "This text travels into LICENSES/ of every repository that vendors the release, so it\n"
                        "names the holder of the rights and the terms in full and refers to no other file.\n")
    else:
        licence_text = (f"{PLACEHOLDER}: put the full text of {licence} here, from\n"
                        f"{oc_tools.spdx_url(licence)}\n")
    scope = "`design/` of this product, its brand and its design system if it has one," if args.embedded \
        else f"the brand {name}"
    files = {
        f"{home}/identity.json": json.dumps(identity, indent=2, ensure_ascii=False) + "\n",
        f"{home}/tokens.json": json.dumps(init_tokens(args.dark), indent=2) + "\n",
        **{path: placeholder_svg(name, what, form, colours) for path, (what, form, colours) in artwork.items()},
        version_file: "0.1.0\n",
        changelog: (
            "# Changelog\n\n"
            f"All notable changes to {scope}\nare documented here. The format follows "
            "[Keep a Changelog 1.1.0](https://keepachangelog.com/en/1.1.0/),\nand versions follow "
            "[Semantic Versioning 2.0.0](https://semver.org/spec/v2.0.0.html). Every release has a\n"
            f"section for the version in `{version_file}`; a major version adds a section Migration.\n\n"
            "## [0.1.0]\n\n### Added\n\n"
            "- The first release of the brand: logo and symbol, the colours and the favicon.\n"),
        "RIGHTS.md": (f"# Rights\n\n{PLACEHOLDER}: replace this summary.\n\n"
                      f"- The rights to the artwork of {name} are held by {copyright}.\n"
                      f"- Licence of the release: `{licence}`, see `LICENSES/{licence}.txt`.\n"
                      "- What consumers may do: ...\n- Contact: ...\n"),
        f"LICENSES/{licence}.txt": licence_text,
        ".gitattributes": oc_tools.GITATTRIBUTES,
        "AGENTS.md": "\n".join([
            f"# AGENTS.md – {args.dir.resolve().name if args.embedded else name}", "",
            (f"This product embeds its brand in `{home}/`, built with brand-base into `dist/brand/`." if args.embedded
             else f"The brand {name}, kept as versioned files with brand-base: sources in `src/`, the release in `dist/`."),
            "", "## Commands", "", *init_commands(args.embedded), ""]),
        readme: (
            f"# {name}: brand sources\n\n"
            f"Written by `brand.py init` of brand-base. Everything marked \"{PLACEHOLDER}\" is a placeholder:\n\n"
            f"1. Replace the SVGs in `{home}/logo/` and `{home}/web/favicon.svg` with the brand's artwork: "
            "text as paths, a `<title>` naming the brand, `role=\"img\"`.\n"
            f"2. Replace the colours in `{home}/tokens.json` with the brand's palette and roles.\n"
            f"3. Replace {terms}the summary in `RIGHTS.md`.\n"
            f"4. Describe each release in `{changelog}` before you build it.\n\n"
            "`check` warns about every placeholder that is left; the commands are in `AGENTS.md`. What a\n"
            "designer delivers: `spec/designers.md` of the vendored brand-base.\n"),
    }
    if not args.embedded:
        files[RELEASE_SCRIPT] = oc_publish.script("external/brand-base/tools/oc_publish.py", name)
    return identity, files


def reuse_toml_of_init(home, written, copyright, licence):
    """REUSE.toml of a new brand: its sources and the files init writes in this run."""
    paths = [f"{home}/**", *sorted(p for p in written if not p.startswith((f"{home}/", "LICENSES/"))), "REUSE.toml"]
    return oc_tools.reuse_toml([oc_tools.reuse_annotation(list(dict.fromkeys(paths)), licence, copyright,
                                                          precedence="closest")])


def add_commands(path, embedded, findings):
    """Adds the brand's commands to an AGENTS.md that does not name brand.py yet: at the end of its
    section Commands, or as a new section at its end."""
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        findings.add("AGENTS.md", "is not UTF-8 and was kept without the brand's commands", level="warning",
                     hint="Save AGENTS.md as UTF-8 and run init --force again.")
        return
    if "brand.py" in text:
        return
    lines, commands = text.split("\n"), init_commands(embedded)
    start = next((i for i, line in enumerate(lines) if COMMANDS_HEADING.match(line)), None)
    if start is None:
        lines = (lines[:-1] if lines[-1] == "" else lines) + ["", "## Commands", "", *commands, ""]
        findings.add("AGENTS.md", "appended the section Commands with the brand's commands", level="note")
    else:
        end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
        while end > start + 1 and not lines[end - 1].strip():
            end -= 1
        lines[end:end] = commands
        findings.add("AGENTS.md", "added the brand's commands to the section Commands", level="note")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines))


# What a folder may hold before init: the vendored releases and Git.
VENDORED = {"external", "vendir.yml", "vendir.lock.yml", ".git"}


def blocked_path(root, rel, findings):
    """Adds the folder on the way to a file of init that is a symbolic link, which would lead the file out
    of the brand, or that is no folder."""
    link = oc_tools.link_below(root, root / rel)
    if link and link != root / rel:
        name = link.relative_to(root).as_posix()
        findings.add(name, "is a symbolic link; init writes nothing through it", hint=f"Replace {name} with a folder.")
        return
    for folder in Path(rel).parents:
        if (root / folder).exists() and not (root / folder).is_dir():
            findings.add(folder.as_posix(), "is no folder", hint=f"Move the file {folder} away; init needs a folder of this name.")


def init(args):
    """Writes a minimal brand that checks and builds at once; returns its findings."""
    findings = Problems()
    identity, files = init_files(args)
    schema_problems(identity, "identity.schema.json", "identity.json", findings)
    for finding in findings:
        finding.hint = "Choose --slug, --name, --css-prefix, --release, --licence and --copyright that follow the identity schema."
    if findings:
        return findings
    root = args.dir
    target = root / "design/brand" if args.embedded else root
    if target.is_dir() and any(p.name not in VENDORED for p in target.iterdir()) and not args.force:
        findings.add(shown(target, root), "is not empty", hint="Pass --force to add only the missing files, or choose a folder without files of your own.")
        return findings
    home = "design/brand" if args.embedded else "src"
    for rel in (*files, "REUSE.toml"):
        blocked_path(root, rel, findings)
    if findings:  # nothing is written
        return findings
    new = [rel for rel in files if not ((root / rel).exists() or (root / rel).is_symlink())]
    files["REUSE.toml"] = reuse_toml_of_init(home, new, identity["copyright"], identity["licence"])
    for rel, text in files.items():
        path = root / rel
        if path.exists() or path.is_symlink():
            if rel == "AGENTS.md" and path.is_file() and not path.is_symlink():
                add_commands(path, args.embedded, findings)
            else:
                findings.add(rel, "exists and was kept", level="note")
            continue
        oc_tools.write_new(root, rel, text, executable=rel == RELEASE_SCRIPT)
        findings.add(rel, "written", level="note")
    return findings


def report(args, findings, code):
    """Prints the findings, as one JSON object with --json, and returns the exit code."""
    target = args.dir if args.command == "init" else args.brand_dir
    errors = [f for f in findings if f.level == "error"]
    if args.json:
        print(oc_tools.findings_json("brand.py", base_version(), args.command, target, findings), end="")
    else:  # the text form of the tooling contract: findings to stderr, the summary to stdout
        oc_tools.print_findings(findings)
        print(f"{args.command}: {target}: {'ok' if not errors else f'{len(errors)} problem(s)'}")
    return code


def link_to_out(root, out):
    """The first symbolic link between the brand root and the output folder inside it, or None: a
    dist/ in the brand that is a link would lead the release to another place. An output folder
    elsewhere is the choice of whoever names it."""
    try:
        return oc_tools.link_below(os.path.abspath(root), os.path.abspath(out))
    except ValueError:
        return None


def run_build(args):
    findings = Problems()
    if link := link_to_out(args.brand_dir, args.out):
        rel = link.relative_to(os.path.abspath(args.brand_dir)).as_posix()
        findings.add(rel, "is a symbolic link; the release is a folder of the brand", hint=f"Replace {rel} with a folder, or give --out another one.")
        return findings
    with tempfile.TemporaryDirectory() as tmp:
        fresh, notes = Path(tmp) / "dist", []
        problems = build(args.brand_dir, fresh, notes)
        findings.extend(notes + problems)
        if problems:
            return findings
        if args.check:
            differences = compare_trees(args.out, fresh)
            if differences and (cause := renderer_change(args.out, fresh)):
                findings.add(shown(args.out / oc_release.MANIFEST, args.brand_dir), cause, hint=(
                    "Build with the rsvg-convert and cairo the release was built with, such as those of the "
                    "pinned dev shell; or, for a new renderer, rebuild with brand.py build and commit the release."))
            for difference in differences:
                rel, _, message = difference.partition(": ")
                findings.add(shown(args.out / rel, args.brand_dir), message, hint=f"Run brand.py build "
                             f"{args.brand_dir.as_posix()} --out {args.out.as_posix()} and commit the rebuilt release.")
            return findings
        try:
            replace_dir(fresh, args.out)
        except SystemExit as refusal:
            findings.add(shown(args.out, args.brand_dir), str(refusal), hint="Give --out an empty folder or an earlier release of this brand.")
    return findings


def main(argv=None):
    parser = oc_tools.ArgumentParser(prog="brand.py", description=__doc__.splitlines()[0])  # raises UsageError
    commands = parser.add_subparsers(dest="command", required=True)
    check_parser = commands.add_parser("check", help="check a brand")
    check_parser.add_argument("brand_dir", type=Path)
    build_parser = commands.add_parser("build", help="build the release of a brand")
    build_parser.add_argument("brand_dir", type=Path)
    build_parser.add_argument("--out", type=Path, help="default: dist/, dist/brand/ for an embedded brand")
    build_parser.add_argument("--check", action="store_true", help="compare a rebuild with --out")
    init_parser = commands.add_parser("init", help="write a minimal brand that checks and builds at once")
    init_parser.add_argument("dir", type=Path)
    init_parser.add_argument("--slug", help="default: the folder's name")
    init_parser.add_argument("--name", help="default: the slug in words")
    init_parser.add_argument("--css-prefix", help="default: the initials of the slug")
    init_parser.add_argument("--release", help="the release name <owner>/<repository>; default: <slug>/brand")
    init_parser.add_argument("--layout", choices=("horizontal", "stacked", "none"), default="horizontal",
                             help="the primary logo's layout; none for a mark in one form only, such as a crest")
    init_parser.add_argument("--licence", required=True,
                             help="SPDX identifier or LicenseRef-<name> for own terms; the owner chooses it")
    init_parser.add_argument("--copyright", required=True, help="the holder line, such as 2026 Example Co")
    init_parser.add_argument("--dark", action="store_true", help="add a dark context to the tokens")
    init_parser.add_argument("--embedded", action="store_true", help="write into design/brand/ of a product")
    init_parser.add_argument("--force", action="store_true", help="add only the missing files to a folder with files of your own")
    for sub in (check_parser, build_parser, init_parser):
        sub.add_argument("--json", action="store_true", help="print the findings as one JSON object")
    argv = [str(a) for a in (sys.argv[1:] if argv is None else argv)]
    try:
        args = parser.parse_args(argv)
    except oc_tools.UsageError as error:  # exit code 2 with a finding, also with --json (spec/tooling.md of common)
        where = error.where or "brand.py"
        usage = Finding(where, error.message, level="error", hint=f"Run `{where} --help`.")
        command = next((a for a in argv if a in ("check", "build", "init")), "")
        if "--json" in argv:
            print(oc_tools.findings_json("brand.py", base_version(), command, "", [usage]), end="")
        else:
            oc_tools.print_findings([usage])
        return 2
    target = args.dir if args.command == "init" else args.brand_dir
    if target.exists() and not target.is_dir():
        return report(args, [Finding("brand.py", f"{target} is not a folder", hint="Give the root folder of the brand.")], 2)
    if args.command == "build" and args.out is None:
        args.out = default_out(args.brand_dir)
    try:
        if args.command == "check":
            loaded, problems = check(args.brand_dir)
            findings = loaded["notes"] + problems
        elif args.command == "build":
            findings = run_build(args)
        else:
            findings = init(args)
    except ToolError as error:
        return report(args, [Finding("brand.py", str(error), level="error",
                                     hint="Enter the dev shell, or install librsvg: `apt install librsvg2-bin`, "
                                          "`dnf install librsvg2-tools` or `brew install librsvg`.")], 2)
    except OSError as error:  # an unreadable file, a full disk; the message names the file
        return report(args, [Finding("brand.py", str(error), hint="Correct the file or folder it names, then run the command again.")], 2)
    except Exception as error:  # whatever goes wrong, there is one findings object (spec/tooling.md of common)
        traceback.print_exc()
        return report(args, [Finding("brand.py", f"internal fault, {type(error).__name__}: {error}", hint=(
            "Report this with the traceback on stderr; until then, look at the file it names or that changed last."))], 2)
    return report(args, findings, 1 if any(f.level == "error" for f in findings) else 0)


if __name__ == "__main__":
    os.umask(0o022)
    sys.exit(main())
