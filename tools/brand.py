#!/usr/bin/env python3
"""The brand pipeline of Open Conventions: checks a brand and builds its release.

Usage:
    brand.py check <brand-dir>
    brand.py build <brand-dir> --out <dist> [--check]

<brand-dir> is the root of a brand. It holds src/identity.json (or design/brand/identity.json for
a brand embedded in a product) with tokens.json next to it, VERSION and RIGHTS.md. Paths in the
identity file are relative to it. `build --check` rebuilds into a temporary folder and compares it
with <dist> byte for byte.

Needs Python 3.11+, jsonschema and rsvg-convert (librsvg). Exit codes: 0 ok, 1 problems found.
"""

import argparse
import hashlib
import json
import math
import os
import posixpath
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import xml.parsers.expat
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource

TOOLS = Path(__file__).resolve().parent
BASE = TOOLS.parent
sys.dont_write_bytecode = True  # a vendored release must stay exactly as its manifest lists it
for _lib in (TOOLS, BASE / "external" / "handbook-base" / "tools"):
    if (_lib / "oc_release.py").is_file():
        sys.path.insert(0, str(_lib))
        break
import oc_release  # noqa: E402

STANDARD = "openconventions/brand-base"
SCHEMAS = BASE / "schemas" / "v1"
PROFILES = BASE / "profiles"
IDENTITY_FILES = ("src/identity.json", "design/brand/identity.json")
EPOCH = "315532800"  # 1980-01-01, the date of the release archive and of every PDF

NAME_PARTS = ("kind", "layout", "addition", "treatment", "surface")  # values: identity.schema.json
DEFAULT_SHAPES = {"wide": [640, 1280, 2560], "square": [256, 512, 1024]}
WIDE = 2.5
USAGE = ("favicon", "appIcon", "maskable", "onLight", "onDark", "avatar", "openGraph", "print")
WEB_SOURCES = ("favicon", "appIcon", "maskable", "monochrome")
CONTEXTS = ("light", "dark")
ROLES = ("text", "brand", "on-brand", "brand-text", "focus")
PAIRS = (
    ("text", "background", 4.5),
    ("on-brand", "brand", 4.5),
    ("brand-text", "background", 4.5),
    ("focus", "background", 3.0),
    ("focus", "brand", 3.0),
)
MEDIUM = "io.github.openconventions.medium"
MEDIUM_KEYS = {
    "cmyk-coated", "cmyk-uncoated", "cmyk-newsprint", "pantone-coated", "pantone-uncoated",
    "hks", "ral", "ncs", "display-p3",
}
NAME = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
SEMVER = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+(-[0-9A-Za-z.-]+)?$")
REF = re.compile(r"^\{([^{}]+)\}$")
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
MAX_DEPTH = 100  # deeper nesting is no logo, and the serialisation is recursive
# CSS functions that load a resource from a string; a logo needs none of them.
# Properties whose url(#id) names an element of the SVG itself and never fetches anything.
REF_PROPERTIES = {"fill", "stroke", "clip-path", "mask", "filter", "marker", "marker-start",
                  "marker-mid", "marker-end"}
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
PREFIXES = {XML_NS: "xml:", XLINK_NS: "xlink:"}
TEXT_ONLY = {"title", "desc", "style"}  # title and desc are HTML integration points
ANIMATIONS = {"set", "animate", "animateMotion", "animateTransform"}
URL_ATTRIBUTES = {"href", "src", "srcset", "srcdoc", "data", "action", "formaction", "base", "ping"}


class Problems(list):
    def add(self, where, message):
        """Adds a problem once, however often a shared token or source runs into it."""
        if f"{where}: {message}" not in self:
            self.append(f"{where}: {message}")


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def base_version():
    """The version of brand-base: from its release manifest when vendored, else from VERSION."""
    if (BASE / "manifest.json").is_file():
        return read_json(BASE / "manifest.json")["version"]
    return (BASE / "VERSION").read_text(encoding="utf-8").strip()


def registry():
    """Every schema of brand-base and the handbook-base schemas it references, by $id: from
    external/handbook-base/ in this repository, from schemas/handbook-base/ in its release."""
    folders = (BASE / "schemas", BASE / "external" / "handbook-base" / "schemas")
    schemas = (read_json(p) for folder in folders for p in sorted(folder.rglob("*.schema.json")))
    return Registry().with_resources((s["$id"], Resource.from_contents(s)) for s in schemas)


def schema_problems(instance, schema_file, where, problems):
    validator = Draft202012Validator(
        read_json(SCHEMAS / schema_file), registry=registry(), format_checker=FormatChecker()
    )
    for error in sorted(validator.iter_errors(instance), key=lambda e: list(e.absolute_path)):
        path = "/".join(map(str, error.absolute_path)) or "(root)"
        problems.add(where, f"{path}: {error.message}")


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
    except (TypeError, ValueError):
        return None
    return width / height if width > 0 and height > 0 else None


def check_svg(path, where, problems):
    """Checks one SVG source (spec/release.md, Build) and returns its aspect ratio, or None."""
    data = path.read_bytes()
    try:
        if b"\x00" in data:  # UTF-16 and UTF-32 hide every marker from a byte search
            raise UnicodeError
        text = data.decode("utf-8")
    except UnicodeError:
        problems.add(where, "is not UTF-8")
        return None
    declared = re.match(r"""\ufeff?<\?xml[^>]*?\sencoding\s*=\s*["']([^"']*)""", text)
    if declared and declared[1].lower() not in ("utf-8", "utf8"):
        problems.add(where, f"declares the encoding {declared[1]}; only UTF-8 is allowed")
        return None
    for marker in ("<!DOCTYPE", "<!ENTITY"):
        if marker.lower() in text.lower():
            problems.add(where, f"contains {marker}")
            return None
    for target in re.findall(r"<\?([^\s?>]*)", text):
        if target.lower() != "xml":
            problems.add(where, f"contains the processing instruction <?{target}")
            return None
    # An HTML parser ends <!--> early and reads <![CDATA[ as a comment up to the first > outside
    # SVG, so markup in either would run once the SVG is inlined.
    if any(re.search("[<>]", body) for body in re.findall(r"<!--(.*?)-->", text, re.S)):
        problems.add(where, "has a comment with < or >")
    if any(re.search("[<>]", body) for body in re.findall(r"<!\[CDATA\[(.*?)\]\]>", text, re.S)):
        problems.add(where, "has a CDATA section with < or >")
    for namespace in re.findall(r"""\sxmlns\s*=\s*["']([^"']*)""", text):
        if namespace != SVG_NS:
            problems.add(where, f"declares the default namespace {namespace!r}; use a prefix outside SVG")
    try:
        svg = ET.fromstring(data)
    except ET.ParseError as error:
        problems.add(where, f"is not well-formed XML: {error}")
        return None
    if svg.tag != f"{SVG}svg":
        problems.add(where, "the root element is not an SVG <svg>")
        return None
    level, depth = [(svg, 1)], 1
    while level:
        element, d = level.pop()
        depth = max(depth, d)
        level += [(child, d + 1) for child in element]
    if depth > MAX_DEPTH:
        problems.add(where, f"nests elements {depth} deep; at most {MAX_DEPTH} levels are allowed")
        return None
    # An HTML parser knows no prefixes: <s:svg> would be no SVG there, and its content HTML.
    for prefixed in sorted(prefixed_svg_elements(data)):
        problems.add(where, f"writes <{prefixed}> with a prefix; SVG elements are unprefixed")
    if svg.get("role") != "img":
        problems.add(where, 'has no role="img" on <svg>')
    title = svg.find(f"{SVG}title")
    if title is None or not (title.text or "").strip():
        problems.add(where, "has no <title>")
    for element in svg.iter():
        namespace, _, tag = element.tag.lstrip("{").rpartition("}")
        if tag.lower() == "script":
            problems.add(where, "contains a <script>")
        elif tag.lower() == "foreignobject":
            problems.add(where, "contains a <foreignObject>")
        elif tag.lower() in ("text", "tspan", "textpath"):
            problems.add(where, f"contains <{tag}>; convert text to paths, the font that renders it "
                         "differs from host to host")
        elif namespace == SVG_NS and tag not in SVG_ELEMENTS:
            problems.add(where, f"contains <{tag}>, which is not an SVG element a logo may use")
        elif namespace in (XHTML_NS, MATHML_NS):
            problems.add(where, f"contains <{element.tag}>; HTML and MathML are not allowed in a logo")
        if namespace == SVG_NS and tag in TEXT_ONLY and len(element):
            problems.add(where, f"<{tag}> holds an element; it may hold only text")
        css = [("".join(element.itertext()), None)] if tag == "style" else []
        for qualified, value in element.attrib.items():
            name = qualified.rpartition("}")[2].lower()
            if name.startswith("on"):
                problems.add(where, f"has the event attribute {name} on <{tag}>")
            if tag == "image" and name == "href" and value.strip().startswith("#"):
                problems.add(where, "<image> takes only an embedded data: image; use <use> for #id")
            if name in URL_ATTRIBUTES and not local(value.strip()):
                prefix = PREFIXES.get(qualified.lstrip("{").rpartition("}")[0], "")
                problems.add(where, f"references {value!r} in {prefix}{name}")
            if name == "attributename" and tag in ANIMATIONS:
                target = value.rpartition(":")[2].strip().lower()
                if target in URL_ATTRIBUTES or target.startswith("on"):
                    problems.add(where, f"<{tag}> animates {value}")
            if not qualified.startswith("{") and not name.startswith(("aria-", "data-")):
                declarations = name in ("style", "to", "from", "by", "values")
                css.append((value, None if declarations else name))
        for problem in (p for value, prop in css for p in css_problems(value, prop)):
            problems.add(where, problem)
    aspect = svg_aspect(svg)
    if aspect is None:
        problems.add(where, "has no usable viewBox or width and height")
    return aspect


def escape(text, attribute=False):
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\r", "&#13;")
    if attribute:
        text = text.replace('"', "&quot;").replace("\t", "&#9;").replace("\n", "&#10;")
    return text


def sanitise_svg(data):
    """The canonical serialisation of a checked SVG source, which build ships and renders: only SVG
    elements a logo uses, unprefixed in the default namespace, without <metadata>, comments, CDATA,
    processing instructions or DOCTYPE; attributes in no namespace (without on* events) plus xml:lang,
    xml:space, xlink:href and xlink:title, sorted, without data-*; all text escaped. Other vocabularies, such as
    editor metadata, are dropped."""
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
        attrs = "".join(f' {name}="{escape(attributes[name], True)}"' for name in sorted(attributes))
        if tag in TEXT_ONLY:
            body = escape(element.text or "")
        else:
            body = escape(element.text or "") + "".join(
                (write(child) if kept(child) else "") + escape(child.tail or "") for child in element
            )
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
        problems.add(where, f"{dotted} is not a token")
        return None
    value = node["$value"]
    if isinstance(value, str):
        match = REF.match(value)
        if not match:
            problems.add(where, f"{dotted}: {value!r} is neither a colour nor a {{reference}}")
            return None
        if match[1] in seen + (dotted,):
            problems.add(where, f"{dotted}: circular reference")
            return None
        return colour(tokens, match[1], problems, seen + (dotted,))
    if kind != "color":
        problems.add(where, f"{dotted} is not of $type color")
        return None
    if not isinstance(value, dict) or value.get("colorSpace") != "srgb":
        problems.add(where, f"{dotted} is not an sRGB colour object")
        return None
    components = value.get("components")
    rgb = [0 if c == "none" else c for c in components] if isinstance(components, list) else []
    if len(rgb) != 3 or not all(isinstance(c, (int, float)) and 0 <= c <= 1 for c in rgb):
        problems.add(where, f"{dotted}: components must be three numbers from 0 to 1")
        return None
    alpha = value.get("alpha", 1)
    if isinstance(alpha, bool) or not isinstance(alpha, (int, float)) or not 0 <= alpha <= 1:
        problems.add(where, f"{dotted}: alpha must be a number from 0 to 1")
        return None
    computed = "#" + "".join(f"{round(c * 255):02x}" for c in rgb)
    given = value.get("hex", computed)
    if not isinstance(given, str) or not HEX.match(given):
        problems.add(where, f"{dotted}: hex must be #rrggbb")
        return None
    if any(abs(int(given[i : i + 2], 16) - int(computed[i : i + 2], 16)) > 1 for i in (1, 3, 5)):
        problems.add(where, f"{dotted}: hex {given} does not match the components ({computed})")
    hex_value = given.lower() + (f"{round(alpha * 255):02x}" if alpha < 1 else "")
    # Contrast is computed from the value brand.css and the web app manifest ship, not the components.
    return (*(int(given[i : i + 2], 16) / 255 for i in (1, 3, 5)), alpha, hex_value)


def luminance(c):
    """Relative luminance of an sRGB colour (WCAG 2.2)."""
    def channel(v):
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4

    return 0.2126 * channel(c[0]) + 0.7152 * channel(c[1]) + 0.0722 * channel(c[2])


def contrast(a, b):
    """Contrast ratio of two opaque sRGB colours (WCAG 2.2), from 1 to 21."""
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def mapping(value):
    return value if isinstance(value, dict) else {}


def check_tokens(tokens, problems):
    """Checks a token file (spec/colour.md); returns its palette and its colours per context."""
    where = "tokens.json"
    color = mapping(mapping(tokens).get("color"))
    palette_group = mapping(color.get("palette"))
    palette = {}
    for name in sorted(k for k in palette_group if not k.startswith("$")):
        if not NAME.match(name):
            problems.add(where, f"color.palette.{name}: names are lower-case ASCII with hyphens")
        palette[name] = colour(tokens, f"color.palette.{name}", problems)
        medium = mapping(mapping(palette_group[name]).get("$extensions")).get(MEDIUM)
        for key in sorted(set(mapping(medium)) - MEDIUM_KEYS):
            problems.add(where, f"color.palette.{name}: unknown medium {key!r}")
    if not palette:
        problems.add(where, "color.palette is missing or empty")
    groups = {g: mapping(color.get(g)) for g in ("context", "role")}
    names = {k for group in groups.values() for k in group if not k.startswith("$")}
    if "light" not in names:
        problems.add(where, "the light context is missing")
    for name in sorted(names - set(CONTEXTS)):
        problems.add(where, f"unknown context {name!r}; contexts are light and dark")
    contexts = {}
    for ctx in (c for c in CONTEXTS if c in names):
        background = mapping(mapping(groups["context"].get(ctx)).get("background"))
        match = REF.match(str(background.get("$value", "")))
        if not match or not match[1].startswith("color.palette.") or match[1][14:] not in palette:
            problems.add(where, f"color.context.{ctx}.background must reference a colour of color.palette")
        values = {"background": colour(tokens, f"color.context.{ctx}.background", problems)}
        roles = mapping(groups["role"].get(ctx))
        for role in sorted(k for k in roles if not k.startswith("$") and k not in ROLES):
            problems.add(where, f"color.role.{ctx}.{role} is not a brand role")
        for role in ROLES:
            if role not in roles:
                problems.add(where, f"color.role.{ctx}.{role} is missing")
            else:
                values[role] = colour(tokens, f"color.role.{ctx}.{role}", problems)
        for name, value in values.items():
            if value and value[3] < 1:
                problems.add(where, f"{ctx} {name} is translucent; contrast needs opaque colours")
                values[name] = None
        contexts[ctx] = values
    return palette, contexts


def contrast_report(contexts):
    report = {}
    for ctx, values in contexts.items():
        rows = []
        for fg, bg, minimum in PAIRS:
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
    return sources


def check_parent(brand, problems):
    parent = brand["identity"].get("parent")
    if not parent:
        return
    where = f"parent {parent['source']}"
    folder = brand["root"] / parent["source"]
    if not (folder / oc_release.MANIFEST).is_file():
        problems.add(where, "no vendored release (manifest.json is missing)")
        return
    for problem in oc_release.verify(folder):
        problems.add(where, problem)
    try:
        manifest = read_json(folder / oc_release.MANIFEST)
    except ValueError:
        return  # verify has reported it
    before = len(problems)
    schema_problems(manifest, "manifest.schema.json", f"{where}/{oc_release.MANIFEST}", problems)
    if len(problems) > before:
        return
    info = manifest["brand"]
    if manifest.get("version") != parent["version"]:
        problems.add(where, f"is version {manifest.get('version')}, "
                     f"the identity file pins {parent['version']}")
    if info.get("slug") != parent["brand"]:
        problems.add(where, f"is the brand {info.get('slug')!r}, not {parent['brand']!r}")
    identity = brand["identity"]
    if info.get("slug") == identity["slug"] or info.get("cssPrefix") == identity["cssPrefix"]:
        problems.add(where, "a child brand keeps its own slug and cssPrefix")
    brand["parent"] = {"dir": folder, "relation": parent["relation"], "manifest": manifest}


def check_fonts(brand, problems):
    identity, parent = brand["identity"], brand.get("parent")
    if "fonts" not in identity and parent and parent["relation"] in ("sub", "endorsed"):
        brand["fonts"], brand["font_dir"], own = parent["manifest"].get("fonts", []), parent["dir"], False
    else:
        brand["fonts"], brand["font_dir"], own = identity.get("fonts", []), brand["identity_dir"], True
    base = brand["font_dir"]
    for i, font in enumerate(brand["fonts"]):
        if not font.get("redistribute", True):
            continue
        where = f"fonts[{i}] {font['family']} {font['style']}"
        path = base / font["file"]
        if not path.is_file():
            problems.add(where, f"{font['file']} is missing")
        elif sha256(path) != font["sha256"]:
            problems.add(where, f"the SHA-256 of {font['file']} does not match")
        if not (base / "fonts" / f"{font['licence']}.txt").is_file():
            problems.add(where, f"the licence text fonts/{font['licence']}.txt is missing")
    if own and (base / "fonts").is_dir():
        listed = {font.get("file") for font in brand["fonts"]}
        for path in sorted((base / "fonts").rglob("*")):
            rel = path.relative_to(base).as_posix()
            if path.suffix in (".woff2", ".ttf") and rel not in listed:
                problems.add("fonts", f"{rel} is not listed in the identity file")


def check_web(brand, problems):
    web = brand["identity"].get("web")
    if not web:
        return
    profile_path = PROFILES / f"{web['profile']}.json"
    if not profile_path.is_file():
        problems.add("web.profile", f"unknown platform profile {web['profile']!r}")
        return
    profile = read_json(profile_path)
    before = len(problems)
    schema_problems(profile, "profile.schema.json", f"profiles/{profile_path.name}", problems)
    if len(problems) > before:
        return
    sources = web_sources(brand["identity"])
    for output in profile["outputs"]:
        key = next((k for k in output["source"] if k in sources), None)
        if key is None:
            if output.get("required"):
                problems.add("web", f"{output['path']} needs one of {', '.join(output['source'])}")
            continue
        aspect = brand["aspects"].get(sources[key])
        target = output["width"] / output["height"] if "width" in output else 1
        if aspect and abs(aspect / target - 1) > 0.01:
            problems.add(f"web.{key}", f"aspect {aspect:.3f} does not fit {output['path']} ({target:.3f})")
    brand["profile"] = profile


def check(root):
    """Checks a brand; returns the loaded brand and the list of problems."""
    root = Path(root)
    problems = Problems()
    brand = {"root": root, "aspects": {}}
    found = next((root / f for f in IDENTITY_FILES if (root / f).is_file()), None)
    if found is None:
        problems.add(root, f"no identity file ({' or '.join(IDENTITY_FILES)})")
        return brand, problems
    try:
        identity = read_json(found)
    except json.JSONDecodeError as error:
        problems.add(found.relative_to(root), f"does not parse: {error}")
        return brand, problems
    schema_problems(identity, "identity.schema.json", "identity.json", problems)
    if problems:
        return brand, problems
    brand.update(identity=identity, identity_dir=found.parent)

    version = root / "VERSION"
    brand["version"] = version.read_text(encoding="utf-8").strip() if version.is_file() else ""
    if not SEMVER.match(brand["version"]):
        problems.add("VERSION", "missing or not a semantic version")
    if not (root / "RIGHTS.md").is_file():
        problems.add("RIGHTS.md", "is missing")

    check_parent(brand, problems)
    parent = brand.get("parent")
    tokens_path = found.parent / "tokens.json"
    try:
        tokens = read_json(tokens_path) if tokens_path.is_file() else None
    except json.JSONDecodeError as error:
        problems.add("tokens.json", f"does not parse: {error}")
        return brand, problems
    brand["tokens_merged"] = bool(parent and parent["relation"] == "sub")
    if brand["tokens_merged"]:
        try:
            tokens = merge(read_json(parent["dir"] / "tokens" / "tokens.json"), tokens or {})
        except (OSError, ValueError) as error:
            problems.add(f"parent {identity['parent']['source']}", f"tokens/tokens.json: {error}")
            return brand, problems
    if tokens is None:
        problems.add("tokens.json", f"is missing next to {found.relative_to(root)}")
        tokens = {}
    brand["tokens"], brand["tokens_path"] = tokens, tokens_path
    brand["palette"], brand["contexts"] = check_tokens(tokens, problems)
    for ctx, rows in contrast_report(brand["contexts"]).items():
        for row in rows:
            if not row["pass"]:
                problems.add("contrast", f"{ctx}: {row['foreground']} on {row['background']} is "
                             f"{row['ratio']}:1, needs {row['minimum']}:1")

    names = {}
    for i, asset in enumerate(identity["assets"]):
        where = f"assets[{i}] {asset['source']}"
        for part in NAME_PARTS:
            value = asset.get(part)
            if value and value.startswith("x-") and value not in identity.get("vocabulary", {}).get(part, []):
                problems.add(where, f"{part} {value!r} is not declared in vocabulary.{part}")
        surface = asset["surface"]
        if surface.startswith("brand-") and surface[6:] not in brand["palette"]:
            problems.add(where, f"surface {surface!r} names no colour of color.palette")
        name = asset_name(asset)
        if name in names:
            problems.add(where, f"gives the same file name as assets[{names[name]}]: "
                         f"{identity['slug']}-{name}")
        names.setdefault(name, i)
    if not any(a["surface"] == "light" for a in identity["assets"]):
        problems.add("assets", "no asset on the surface light (usage.onLight)")

    sources = [a["source"] for a in identity["assets"]] + list(web_sources(identity).values())
    for source in dict.fromkeys(sources):
        path = (root / source).resolve()
        if not path.is_relative_to(root.resolve()) or not path.is_file():
            problems.add(source, "is missing or outside the brand")
            continue
        brand["aspects"][source] = check_svg(path, source, problems)
    check_web(brand, problems)
    check_fonts(brand, problems)
    return brand, problems


# Building ---------------------------------------------------------------------------------------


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
    lines += block(":root", {f"palette-{n}": c for n, c in palette.items()}) + [""]
    lines += block(':root,\n[data-theme="light"]', contexts["light"])
    if "dark" in contexts:
        lines += ["", "@media (prefers-color-scheme: dark) {"]
        lines += block(':root:not([data-theme="light"])', contexts["dark"], "  ")
        lines += ["}", ""] + block('[data-theme="dark"]', contexts["dark"])
    return "\n".join(lines) + "\n"


def css_string(text):
    """A CSS string literal: quotes, backslashes and control characters escaped."""
    return '"' + re.sub(r'["\\\x00-\x1f\x7f]', lambda m: f"\\{ord(m[0]):x} ", text) + '"'


def fonts_css(fonts):
    rules = []
    for font in fonts:
        url = font["file"].removeprefix("fonts/")
        fmt = "woff2" if url.endswith(".woff2") else "truetype"
        rules.append(
            f'@font-face {{\n  font-family: {css_string(font["family"])};\n  font-style: {font["style"]};\n'
            f'  font-weight: {font.get("weight", 400)};\n  font-display: swap;\n'
            f'  src: url("{url}") format("{fmt}");\n}}\n'
        )
    return "\n".join(rules)


def build(root, out):
    """Builds the release of a brand into out (a new or empty folder); returns the problems."""
    root, out = Path(root), Path(out)
    brand, problems = check(root)
    if problems:
        return problems
    if not shutil.which("rsvg-convert"):
        return ["rsvg-convert: not found; it comes with librsvg in the dev shell"]
    with tempfile.TemporaryDirectory() as tmp:
        return write_release(brand, root, out, Path(tmp))


def write_release(brand, root, out, tmp):
    """Writes the release of a checked brand into out; tmp holds the sanitised SVG sources."""
    identity, slug = brand["identity"], brand["identity"]["slug"]
    problems = Problems()
    cleaned = {}

    def clean(rel):
        """The sanitised copy of a source: every SVG ships as it, and PNG and PDF render from it."""
        if rel not in cleaned:
            cleaned[rel] = tmp / f"{len(cleaned)}.svg"
            cleaned[rel].write_bytes(sanitise_svg((root / rel).read_bytes()))
        return cleaned[rel]

    def put(rel, data):
        path = out / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))

    shapes = {**DEFAULT_SHAPES, **identity.get("shapes", {})}
    assets, usage = {}, {}
    for asset in identity["assets"]:
        name, source = asset_name(asset), clean(asset["source"])
        aspect = brand["aspects"][asset["source"]]
        entry = {"svg": f"logo/svg/{slug}-{name}.svg", "png": {}, "pdf": f"logo/pdf/{slug}-{name}.pdf"}
        put(entry["svg"], source.read_bytes())
        series = shapes["wide" if aspect >= WIDE else "square"]
        for width in sorted(set(series) | set(asset.get("widths", []))):
            entry["png"][str(width)] = f"logo/png/{slug}-{name}-{width}.png"
            put(entry["png"][str(width)], render(source, "png", width, max(1, round(width / aspect))))
        put(entry["pdf"], render(source, "pdf"))
        entry.update(aspect=round(aspect, 4), minWidth=asset["minWidth"]["px"], surface=asset["surface"])
        assets[name] = entry

    def pick(surface):
        found = [a for a in identity["assets"] if a["surface"] == surface]
        found.sort(key=lambda a: (a["kind"] != "logo", a["treatment"] != "color"))
        return assets[asset_name(found[0])] if found else None

    usage["onLight"], usage["print"] = pick("light")["svg"], pick("light")["pdf"]
    if pick("dark"):
        usage["onDark"] = pick("dark")["svg"]

    alt, icons, profile = {}, [], brand.get("profile")
    sources = web_sources(identity)
    for output in profile["outputs"] if profile else []:
        key = next((k for k in output["source"] if k in sources), None)
        if key is None:
            continue
        path, source = output["path"].replace("{slug}", slug), clean(sources[key])
        if output["format"] == "svg":
            put(path, source.read_bytes())
        elif output["format"] == "png":
            put(path, render(source, "png", output["width"], output["height"]))
        else:
            put(path, ico([render(source, "png", size, size) for size in output["sizes"]]))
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
    light = brand["contexts"]["light"]
    if icons:
        webmanifest = {
            "name": identity["name"],
            "short_name": identity["web"].get("shortName", identity["name"]),
            "icons": icons,
            "theme_color": light["brand"][4],
            "background_color": light["background"][4],
        }
        put(profile["webmanifest"], json.dumps(webmanifest, indent=2) + "\n")

    if brand["tokens_merged"]:
        put("tokens/tokens.json", json.dumps(brand["tokens"], indent=2, ensure_ascii=False) + "\n")
    else:
        put("tokens/tokens.json", brand["tokens_path"].read_bytes())
    put("tokens/brand.css", brand_css(identity, brand["palette"], brand["contexts"]))
    put("tokens/contrast.json", json.dumps(contrast_report(brand["contexts"]), indent=2) + "\n")

    shipped = [f for f in brand["fonts"] if f.get("redistribute", True)]
    for font in shipped:
        put(font["file"], (brand["font_dir"] / font["file"]).read_bytes())
        licence = f"fonts/{font['licence']}.txt"
        put(licence, (brand["font_dir"] / licence).read_bytes())
    if shipped:
        put("fonts/fonts.css", fonts_css(shipped))
    put("RIGHTS.md", (root / "RIGHTS.md").read_bytes())

    extra = {
        "brand": {"slug": slug, "name": identity["name"], "cssPrefix": identity["cssPrefix"]},
        "usage": {key: usage[key] for key in USAGE if key in usage},
        "assets": assets,
    }
    if brand["fonts"]:
        extra["fonts"] = brand["fonts"]
    if alt:
        extra["alt"] = alt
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
    def listing(folder):
        folder = Path(folder)
        found = folder.rglob("*") if folder.is_dir() else []
        return {p.relative_to(folder).as_posix(): p for p in found if p.is_file()}

    old, new = listing(current), listing(rebuilt)
    return sorted(
        [f"{rel}: missing, the rebuild has it" for rel in set(new) - set(old)]
        + [f"{rel}: stray, the rebuild does not have it" for rel in set(old) - set(new)]
        + [f"{rel}: differs from the rebuild" for rel in set(old) & set(new)
           if old[rel].read_bytes() != new[rel].read_bytes()]
    )


def replace_dir(fresh, out):
    """Replaces out with the release in fresh; refuses anything but a missing or empty folder or an
    earlier release of the same name (oc_release.replace_problem)."""
    out = Path(out)
    if out.is_symlink():
        raise SystemExit(f"{out} is a symbolic link; refusing to replace it")
    problem = oc_release.replace_problem(out, read_json(Path(fresh) / oc_release.MANIFEST)["name"])
    if problem:
        raise SystemExit(problem)
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(fresh, out)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="brand.py", description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="check a brand").add_argument("brand_dir", type=Path)
    build_parser = commands.add_parser("build", help="build the release of a brand")
    build_parser.add_argument("brand_dir", type=Path)
    build_parser.add_argument("--out", type=Path, required=True)
    build_parser.add_argument("--check", action="store_true", help="compare a rebuild with --out")
    args = parser.parse_args(argv)

    if args.command == "check":
        _, problems = check(args.brand_dir)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            fresh = Path(tmp) / "dist"
            try:
                problems = build(args.brand_dir, fresh)
            except subprocess.CalledProcessError as error:
                problems = [f"rsvg-convert: {error.stderr.decode(errors='replace').strip()}"]
            if not problems and args.check:
                problems = [f"{args.out}/{p}" for p in compare_trees(args.out, fresh)]
            elif not problems:
                replace_dir(fresh, args.out)
    for problem in problems:
        print(problem)
    print(f"{args.command}: {args.brand_dir}: {'ok' if not problems else f'{len(problems)} problem(s)'}")
    return 1 if problems else 0


if __name__ == "__main__":
    os.umask(0o022)
    sys.exit(main())
