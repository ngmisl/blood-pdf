"""Writes tables.blood: letter names, old character sets and widths.

Needs `pip install fonttools pypdf`. Run it only when the tables change:

    python3 tools/make_tables.py > tables.blood
"""
import unicodedata

from fontTools.agl import LEGACY_AGL2UV
from fontTools.cffLib import cffStandardStrings
from fontTools.encodings.StandardEncoding import StandardEncoding
from fontTools.ttLib.standardGlyphOrder import standardGlyphOrder
from pypdf._codecs.core_font_metrics import CORE_FONT_METRICS
from pypdf._codecs.symbol import _symbol_encoding
from pypdf._codecs.zapfding import _zapfding_encoding


def plain(cp):
    # Adobe's private codes for small capitals and old-style digits.
    if 0xF720 <= cp <= 0xF7FF:
        return cp - 0xF700
    return None if 0xE000 <= cp <= 0xF8FF else cp


# Signs of the AMS and Computer Modern fonts, by the names those fonts use.
AMS = """
lessornotequal ≨ greaterornotequal ≩ notlessequal ≰ notgreaterequal ≱ notless ≮ notgreater ≯ notprecedes ⊀ notfollows ⊁
notsimilar ≁ notapproxequal ≇ notsubseteql ⊈ notsupersetequal ⊉ subsetnoteql ⊊ supersetnoteql ⊋ notparallel ∦ notbar ∤
notturnstileleft ⊬ notforces ⊮ notsatisfies ⊭ notforcesextra ⊯ nottriangeqlright ⋭ nottriangeqlleft ⋬ nottriangleleft ⋪
nottriangleright ⋫ notarrowleft ↚ notarrowright ↛ notdblarrowleft ⇍ notdblarrowright ⇏ notdblarrowboth ⇎ notarrowboth ↮
notprecedesoreql ⋠ notfollowsoreql ⋡ notexistential ∄ Finv Ⅎ Gmir ⅁ beth ℶ gimel ℷ daleth ℸ lessdot ⋖ greaterdot ⋗
multicloseleft ⋉ multicloseright ⋊ shortbar ∣ shortparallel ∥ integerdivide ∖ planckover2pi ℏ planckover2pi1 ℏ kappa1 ϰ
squaredot ⊡ squareplus ⊞ squaremultiply ⊠ squareminus ⊟ squaresmallsolid ▪ clockwise ↻ anticlockwise ↺ harpoonleftright ⇌
harpoonrightleft ⇋ forces ⊩ forcesbar ⊪ satisfies ⊨ dblarrowheadright ↠ dblarrowheadleft ↞ dblarrowleft ⇇ dblarrowright ⇉
dblarrowup ⇈ dblarrowdwn ⇊ harpoonupright ↾ harpoondownright ⇂ harpoonupleft ↿ harpoondownleft ⇃ arrowtailright ↣
arrowtailleft ↢ arrowparrleftright ⇆ arrowparrrightleft ⇄ shiftleft ↰ shiftright ↱ squiggleright ⇝ squiggleleftright ↭
curlyleft ↫ curlyright ↬ ringinequal ≖ followsorequal ≿ greaterorsimilar ≳ multimap ⊸ therefore ∴ because ∵ equalsdots ≑
defines ≜ precedesorequal ≾ lessorsimilar ≲ equalorprecedes ⋞ equalorfollows ⋟ precedesorcurly ≼ followsorcurly ≽
lessdblequal ≦ greaterdblequal ≧ lessorequalslant ⩽ greaterorequalslant ⩾ lessorgreater ≶ greaterorless ≷ primereverse ‵
equaldotrightleft ≓ equaldotleftright ≒ squareimage ⊏ squareoriginal ⊐ trianglerightequal ⊵ triangleleftequal ⊴ between ≬
trianglesolid ▲ triangledownsld ▼ trianglerightsld ▶ triangleleftsld ◀ triangle △ triangleinv ▽ lessequalgreater ⋚
greaterlessequal ⋛ arrowtripleright ⇛ arrowtripleleft ⇚ check ✓ orunderscore ⊻ nand ⊼ measuredangle ∡ sphericalangle ∢
smile ⌣ frown ⌢ subsetdbl ⋐ supersetdbl ⋑ uniondbl ⋓ intersectiondbl ⋒ uprise ⋏ downfall ⋎ multiopenleft ⋋ multiopenright ⋌
difference ≏ geomequivalent ≎ muchless ⋘ muchgreater ⋙ circleR ® circleS Ⓢ fork ⋔ dotplus ∔ revsimilar ∽ revasymptequal ⋍
maltesecross ✠ complement ∁ intercal ⊺ circlering ⊚ circleasterisk ⊛ circleequal ⊜ subsetsqequal ⊑ supersetsqequal ⊒
dblbracketleft ⟦ dblbracketright ⟧ arrowlefttophalf ↼ arrowleftbothalf ↽ arrowrighttophalf ⇀ arrowrightbothalf ⇁ flat ♭
natural ♮ sharp ♯ diamondmath ⋄ asteriskcentered ∗ epsiloninv ϶ Digamma Ϝ digamma ϝ ng ŋ Ng Ŋ pertenthousand ‱ 
tildewide ˜ tildewider ˜ tildewidest ˜ hatwide ˆ hatwider ˆ hatwidest ˆ
""".split()

# Names TeX fonts use that Adobe's list leaves out.
TEX = dict(zip(AMS[::2], AMS[1::2])) | {
    "integral": "∫", "summation": "∑", "product": "∏", "coproduct": "∐", "contintegral": "∮",
    "unionmulti": "⊎", "unionsq": "⊔", "intersectionsq": "⊓", "logicalandtext": "⋀",
    "bracehtipdownleft": "", "bracehtipdownright": "", "bracehtipupleft": "", "bracehtipupright": "",
    "braceex": "", "bracelefttp": "", "braceleftbt": "", "braceleftmid": "", "bracerighttp": "",
    "bracerightbt": "", "bracerightmid": "", "parenlefttp": "", "parenleftbt": "", "parenleftex": "",
    "parenrighttp": "", "parenrightbt": "", "parenrightex": "", "radicalbt": "√", "radicaltp": "", "radicalvertex": "",
    "vextendsingle": "", "vextenddouble": "", "arrowvertex": "", "arrowvertexdbl": "", "slurabove": "", "slurbelow": "",
    "arrownortheast": "↗", "arrownorthwest": "↖", "arrowsoutheast": "↘", "arrowsouthwest": "↙",
    "arrowhookleft": "", "arrowhookright": "", "mapsto": "↦", "mapsto1": "↦", "follows": "≻", "precedes": "≺",
    "followsequal": "⪰", "precedesequal": "⪯", "similarequal": "≃", "asteriskmath": "∗", "periodcentered": "·",
    "openbullet": "◦", "bardbl": "‖", "turnstileleft": "⊢", "turnstileright": "⊣", "latticetop": "⊤",
    "perpendicular": "⊥", "floorleft": "⌊", "floorright": "⌋", "ceilingleft": "⌈", "ceilingright": "⌉",
    "angbracketleft": "⟨", "angbracketright": "⟩", "nabla": "∇", "wreathproduct": "≀", "reflexsubset": "⊆",
    "reflexsuperset": "⊇", "owner": "∋", "negationslash": "̸", "universal": "∀", "existential": "∃", "logicalnot": "¬",
    "emptyset": "∅", "Rfractur": "ℜ", "Ifractur": "ℑ", "prime": "′", "spade": "♠", "lscript": "ℓ", "weierstrass": "℘",
    "dotlessj": "ȷ", "vector": "⃗", "tie": "⁀", "star": "⋆", "triangleright": "▹", "triangleleft": "◃",
    "epsilon1": "ε", "theta1": "ϑ", "pi1": "ϖ", "rho1": "ϱ", "sigma1": "ς", "phi1": "φ", "slashbig": "/", "backslashbig": "\\",
    "visiblespace": "␣", "suppress": "̸", "visualspace": "␣", "square": "□", "squaresolid": "■", "Dbar": "Đ", "circledot": "⊙",
    "circleplus": "⊕", "circlemultiply": "⊗", "circleminus": "⊖", "circledivide": "⊘", "circlecopyrt": "©",
    "equivasymptotic": "≍", "lessmuch": "≪", "greatermuch": "≫", "arrowdblleft": "⇐", "arrowdblright": "⇒", "arrowdblboth": "⇔",
    "arrowdblup": "⇑", "arrowdbldown": "⇓", "arrowdblbothv": "⇕", "arrowbothv": "↕", "ff": "ff", "fi": "fi", "fl": "fl",
    "ffi": "ffi", "ffl": "ffl", "Germandbls": "ẞ", "hyphenchar": "-", "sfthyphen": "-", "nbspace": " ", "perthousandzero": "",
}


def out(name, kind, body):
    print(f"priv const {name}: {kind} = {body}\n")


def text(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("$", "$$").replace("\n", "\\n") + '"'


def table16(name, values):
    values = [v if v and v < 0x10000 else 0 for v in values]
    rows = [", ".join(str(v) for v in values[i:i + 16]) for i in range(0, 256, 16)]
    out(name, "[u16; 256]", "[\n    " + ",\n    ".join(rows) + ",\n]")


def codec(name):
    r = []
    for i in range(256):
        try:
            c = ord(bytes([i]).decode(name))
        except UnicodeDecodeError:
            c = 0
        r.append(0 if c < 32 or 127 <= c < 160 else c)
    return r


print("/// Letter names, old character sets and widths of the fonts every reader knows.")
print("/// Written by tools/make_tables.py, see THIRD_PARTY.md for where they come from.")
print("namespace blood_pdf\n")

names = {}
for n, cps in LEGACY_AGL2UV.items():
    cps = cps if isinstance(cps, (tuple, list)) else (cps,)
    cps = [plain(c) for c in cps]
    if None not in cps:
        names[n] = "".join(chr(c) for c in cps)
names.update(TEX)
lines = sorted(((n.encode(), t) for n, t in names.items()))
out("GLYPH_NAMES", "str", text("\n".join(f"{n.decode()} " + " ".join(f"{ord(c):X}" for c in t) for n, t in lines) + "\n"))

shapes = []
for cp in list(range(0xFB00, 0xFDFE)) + list(range(0xFE70, 0xFEFD)):
    t = unicodedata.normalize("NFKC", chr(cp)).strip()
    if t and t != chr(cp):
        shapes.append(f"{cp:X} " + " ".join(f"{ord(c):X}" for c in t))
out("SHAPES", "str", text("\n".join(shapes) + "\n"))

out("CFF_NAMES", "str", text("\n".join(cffStandardStrings)))

out("MAC_NAMES", "str", text("\n".join(standardGlyphOrder)))

std = [LEGACY_AGL2UV.get(n, 0) for n in StandardEncoding]
std = [(v[0] if isinstance(v, (tuple, list)) else v) for v in std]
table16("STANDARD", std)
win = codec("cp1252")
for i in (0x7F, 0x81, 0x8D, 0x8F, 0x90, 0x9D):
    win[i] = 0x2022
win[0xA0], win[0xAD] = 0x20, 0x2D
table16("WIN_ANSI", win)
mac = codec("mac_roman")
mac[0xCA] = 0x20
table16("MAC_ROMAN", mac)
table16("SYMBOL", [ord(c) if len(c) == 1 and ord(c) >= 32 else 0 for c in _symbol_encoding])
table16("DINGBATS", [ord(c) if len(c) == 1 and ord(c) >= 32 else 0 for c in _zapfding_encoding])

for const, font in (("HELVETICA", "Helvetica"), ("HELVETICA_BOLD", "Helvetica-Bold"), ("TIMES", "Times-Roman"), ("TIMES_BOLD", "Times-Bold")):
    w = CORE_FONT_METRICS[font].character_widths
    out(const, "[u16; 95]", "[" + ", ".join(str(int(w.get(chr(c), w["default"]))) for c in range(32, 127)) + "]")
