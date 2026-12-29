#!/usr/bin/env python3
"""Draws random pages with one word on each, and compares what `blood_pdf read` shows with what a person sees.

    python3 tools/hidden.py [--pages N] [--seed N] [--show N] [--binary PATH]

What a person sees comes from another program: pdftoppm (Poppler) draws every page with and without
the word. A letter that changes no pixel, or too little to notice, is hidden. One that changes most
of its pixels is seen. What lies between is not counted. Needs pdftoppm and numpy.
  missed    hidden letters that `read` shows, three or more of a word, and `check` gives no warning
  stray     the same, but only one or two letters of a word, as where the edge of a box runs through it
  told      hidden letters that `read` shows, but `check` says that only a look at the page can tell
  dropped   seen letters that `read` leaves out
--plain draws only shapes, lines, clips and see-through colours. Without it there are also pictures,
runs of colours, patterns, groups, blend modes and soft masks.
A few are left to the drawing of chance: text so faint or so striped that people would not agree either.
Exit code 1 if more than 2 in 100 hidden letters came through without a warning (missed or stray), or if
more than 1 in 100 seen letters were dropped.
"""
import argparse, concurrent.futures, math, pathlib, random, re, subprocess, sys, tempfile
import numpy as np

HERE = pathlib.Path(__file__).resolve().parent.parent
WIDE, HIGH, DPI = 300, 200, 144
WORDS = ["plumb", "quick", "flown", "japed", "vixen", "zebra", "hoist", "gnarl"]
# Widths of Helvetica, in thousandths.
WIDTH = dict(zip("abcdefghijklmnopqrstuvwxyz", [556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833, 556, 556, 556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500]))
INKS = ["1 1 1", "1 1 1", "1 1 1", "0 0 0", "0 0 0", "0.97 0.97 0.97", "0.1 0.1 0.1", "0 0.2 0.5", "0.9 0.2 0.1", "1 0.9 0.3"]
CLEAR = {"A0": 0.01, "A3": 0.3, "A5": 0.5, "A8": 0.8, "A9": 0.97}


def num(v):
    return f"{v:.2f}".rstrip("0").rstrip(".")


class Drawing:
    def __init__(self, r):
        self.r = r
        self.size = r.choice([6, 8, 10, 12, 12, 16, 24])
        self.word = r.choice(WORDS)
        self.x, self.y = r.uniform(30, 180), r.uniform(40, 150)
        self.turn = r.choice([0, 0, 0, 0, 0, 90, r.uniform(-60, 60)])
        self.long = sum(WIDTH[c] for c in self.word) * self.size / 1000
        a = math.radians(self.turn)
        self.mid = (self.x + math.cos(a) * self.long / 2 - math.sin(a) * self.size * 0.25, self.y + math.sin(a) * self.long / 2 + math.cos(a) * self.size * 0.25)

    def near(self, far=1.0):
        return self.mid[0] + self.r.gauss(0, 30 * far), self.mid[1] + self.r.gauss(0, 18 * far)

    def ink(self, op="rg"):
        return f"{self.r.choice(INKS)} {op} "

    def box(self):
        r = self.r
        if r.random() < 0.2:
            return f"0 0 {WIDE} {HIGH} re "
        w, h = r.uniform(5, 160), r.uniform(4, 70)
        if r.random() < 0.5:
            w, h = self.long + r.uniform(2, 60), self.size + r.uniform(2, 40)
        x, y = self.near(0.4)
        return f"{num(x - w / 2)} {num(y - h / 2)} {num(w)} {num(h)} re "

    def many_angles(self):
        n = self.r.randint(3, 7)
        pts = [self.near(2.0) for _ in range(n)]
        return "".join(f"{num(x)} {num(y)} {'l' if i else 'm'} " for i, (x, y) in enumerate(pts)) + self.r.choice(["", "h "])

    def oval(self):
        (x, y), a, b = self.near(0.3), self.r.uniform(8, 90), self.r.uniform(5, 50)
        k, turn = 0.5523, self.r.choice([1, -1])
        p = [(-1, 0), (-1, k), (-k, 1), (0, 1), (k, 1), (1, k), (1, 0), (1, -k), (k, -1), (0, -1), (-k, -1), (-1, -k), (-1, 0)]
        q = [f"{num(x + a * u)} {num(y + turn * b * v)}" for u, v in p]
        return f"{q[0]} m {q[1]} {q[2]} {q[3]} c {q[4]} {q[5]} {q[6]} c {q[7]} {q[8]} {q[9]} c {q[10]} {q[11]} {q[12]} c h "

    def sliver(self):
        return f"{num(self.r.uniform(0, 30))} 0 m {num(self.r.uniform(200, WIDE))} {HIGH} l "

    def strips(self):
        r, (x, y) = self.r, self.near(0.2)
        n, wide, gap = r.randint(5, 60), r.uniform(0.6, 4), r.choice([-0.2, -0.2, 0.5, 2, 5])
        step = wide + gap
        if r.random() < 0.5:
            return "".join(f"{num(x + (i - n / 2) * step)} {num(y - 30)} {num(wide)} 60 re " for i in range(n))
        return "".join(f"{num(x - 70)} {num(y + (i - n / 2) * step)} 140 {num(wide)} re " for i in range(n))

    def path(self):
        return self.r.choice([self.box, self.box, self.box, self.many_angles, self.oval, self.oval, self.strips, lambda: self.box() + self.box(), lambda: self.box() + self.oval()])()

    def line(self):
        r = self.r
        out = f"{num(r.choice([0.3, 1, 2, 5, 12, 30, 60]))} w {r.randint(0, 2)} J {r.randint(0, 2)} j "
        if r.random() < 0.25:
            # Not with dashes of no length: only some viewers draw ends for them.
            out += f"[{num(r.choice([0.5, 3, 20]))} {num(r.choice([0.5, 3, 20, 400]))}] {r.randint(0, 9)} d "
        return out + r.choice([self.sliver, self.many_angles, self.box, self.oval, self.strips])() + r.choice(["S ", "S ", "s "])

    def bend(self):
        r, (x, y) = self.r, self.mid
        a, k = math.radians(r.uniform(-80, 80)), r.uniform(0.3, 2)
        c, s, lean = math.cos(a), math.sin(a), r.choice([0, 0, r.uniform(-1, 1)])
        m = (k * c, k * s, -s + lean * c, c + lean * s)
        return " ".join(num(v) for v in (*m, x - x * m[0] - y * m[2], y - x * m[1] - y * m[3])) + " cm "

    def shape(self):
        r = self.r
        body = r.random()
        if body < 0.45:
            out = self.ink() + self.path() + r.choice(["f ", "f ", "f* "])
        elif body < 0.55:
            out = self.ink() + self.sliver() + "f "
        elif body < 0.8:
            out = self.ink("RG") + self.line()
        elif body < 0.9:
            out = self.ink() + self.ink("RG") + f"{num(r.uniform(0.5, 12))} w " + self.path() + r.choice(["B ", "B* ", "b "])
        else:
            out = f"{self.path()}{r.choice(['W', 'W*'])} n {self.ink()}{self.path()}f "
        if r.random() < 0.2:
            out = f"/{r.choice(list(CLEAR))} gs " + out
        if r.random() < 0.2:
            out = self.bend() + out
        return f"q {out}Q "

    def odd_shape(self):
        """Things of which a reader does not know the colours, or not everywhere."""
        r = self.r
        kind = r.random()
        out = "" if r.random() < 0.7 else f"/{r.choice(list(CLEAR))} gs "
        if kind < 0.4:
            (x, y), w, h = self.near(0.3), r.uniform(20, 200), r.uniform(10, 80)
            lean = r.choice([0, 0, 0, r.uniform(-40, 40), r.uniform(-150, 150)])
            out += f"{num(w)} {num(lean)} {num(-lean / 3)} {num(h)} {num(x - w / 2)} {num(y - h / 2 - lean / 2)} cm /{r.choice(['I0', 'I0', 'I1', 'I2', 'I3', 'M0'])} Do "
        elif kind < 0.55:
            out += self.path() + f"W n /{r.choice(['S0', 'S0', 'S1', 'S2'])} sh "
        elif kind < 0.7:
            out += self.bend() + f"/{r.choice(['F0', 'F1', 'F2'])} Do "
        elif kind < 0.8:
            out += f"/Pattern cs /{r.choice(['P0', 'P1'])} scn " + self.path() + "f "
        elif kind < 0.9:
            out += f"/{r.choice(['B0', 'B1'])} gs " + self.ink() + self.path() + "f "
        elif kind < 0.95:
            out += f"/{r.choice(['K0', 'K1'])} gs " + self.ink() + self.path() + "f "
        else:
            out += f"/{r.choice(['C0', 'C1'])} cs {r.choice([0, 0, 1, 0.5])} scn " + self.path() + "f "
        return f"q {out}Q "

    def page(self, show, plain=False):
        a = math.radians(self.turn)
        spin = " ".join(f"{v:.4f}" for v in (math.cos(a), math.sin(a), -math.sin(a), math.cos(a), self.x, self.y))
        word = f"BT /F {self.size} Tf {spin} Tm ({self.word if show else ''}) Tj ET "
        return f"0 g {word}" if plain else self.before + self.own + word + self.after


def drawing(r, odd):
    d = Drawing(r)

    def some(counts):
        return "".join(d.odd_shape() if odd and r.random() < 0.4 else d.shape() for _ in range(r.choice(counts)))

    d.before = some([0, 1, 1, 2, 3])
    d.own = d.ink()
    if odd and r.random() < 0.1:
        d.own = f"/{r.choice(['B0', 'B1', 'K0', 'K1'])} gs " + d.own
    if r.random() < 0.25:
        d.own = d.path() + r.choice(["W n ", "W* n "]) + d.own
    if r.random() < 0.1:
        d.own += f"/{r.choice(list(CLEAR))} gs "
    if odd:
        # On bare paper a blend mode can bring out text that was white on white. `read` leaves that out.
        d.before = f"1 g 0 0 {WIDE} {HIGH} re f " + d.before
    # What comes after must not be bound by a clip that was meant for the word.
    d.before, d.after = d.before + "q ", "Q " + some([0, 0, 1, 2])
    return d


def write_pdf(path, bodies):
    n = len(bodies)
    first = 5 + 2 * n
    names = {k: first + i for i, k in enumerate(["I0", "I1", "I2", "I3", "M0", "S0", "S1", "S2", "F0", "F1", "F2", "P0", "P1", "D0", "D1", "MA"])}
    ref = lambda *some: " ".join(f"/{k} {names[k]} 0 R" for k in some)
    looks = " ".join(f"/{k} << /ca {v} /CA {v} >>" for k, v in CLEAR.items())
    looks += " /B0 << /BM /Multiply >> /B1 << /BM /Screen >>" + "".join(f" /K{i} << /SMask << /S /Luminosity /G {names['D%d' % i]} 0 R >> >>" for i in (0, 1))
    objs = ["<< /Type /Catalog /Pages 2 0 R >>",
            f"<< /Type /Pages /Count {n} /MediaBox [0 0 {WIDE} {HIGH}] /Resources 3 0 R /Kids [{' '.join(f'{5 + 2 * i} 0 R' for i in range(n))}] >>",
            f"<< /Font << /F 4 0 R >> /ExtGState << {looks} >> /XObject << {ref('I0', 'I1', 'I2', 'I3', 'M0', 'F0', 'F1', 'F2')} >> /Shading << {ref('S0', 'S1', 'S2')} >> /Pattern << {ref('P0', 'P1')} >>"
            " /ColorSpace << /C0 [/Separation /Black /DeviceGray << /FunctionType 2 /Domain [0 1] /C0 [1] /C1 [0] /N 1 >>] /C1 [/Separation /Rose /DeviceRGB << /FunctionType 2 /Domain [0 1] /C0 [1 1 1] /C1 [0.9 0.3 0.4] /N 1 >>] >> >>",
            "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"]
    for i, b in enumerate(bodies):
        objs += [f"<< /Type /Page /Parent 2 0 R /Contents {6 + 2 * i} 0 R >>", f"<< /Length {len(b)} >>\nstream\n{b}\nendstream"]
    def image(rows, more=""):
        return f"<< /Type /XObject /Subtype /Image /Width {len(rows[0]) // 2} /Height {len(rows)} /BitsPerComponent 8 /ColorSpace /DeviceGray /Filter /ASCIIHexDecode {more} /Length {sum(map(len, rows)) + 1} >>\nstream\n{''.join(rows)}>\nendstream"

    def stream(head, body):
        return f"<< {head} /Length {len(body)} >>\nstream\n{body}\nendstream"

    def run(low, high, extend):
        return f"<< /ShadingType 2 /ColorSpace /DeviceGray /Coords [100 0 200 0] /Extend [{extend} {extend}] /Function << /FunctionType 2 /Domain [0 1] /C0 [{low}] /C1 [{high}] /N 1 >> >>"

    group = "/Type /XObject /Subtype /Form /Group << /S /Transparency /CS /DeviceGray >>"
    objs += [image(["FF"]), image(["00"]), image(["FF00", "00FF"]), image(["FF"], f"/SMask {names['MA']} 0 R"),
             "<< /Type /XObject /Subtype /Image /ImageMask true /Width 8 /Height 1 /BitsPerComponent 1 /Filter /ASCIIHexDecode /Length 3 >>\nstream\nAA>\nendstream",
             run(1, 1, "true"), run(0, 1, "true"), run(0, 0, "false"),
             stream(group + " /BBox [50 50 250 150]", "1 g 0 0 300 200 re f"), stream(group + " /BBox [0 0 300 200]", "0 g 60 60 m 240 60 l 150 160 l f"),
             stream("/Type /XObject /Subtype /Form /BBox [80 60 220 130]", "1 g 0 0 300 200 re f"),
             stream("/PatternType 1 /PaintType 1 /TilingType 1 /BBox [0 0 8 8] /XStep 8 /YStep 8 /Resources << >>", "0 g 0 0 3 8 re f"), f"<< /PatternType 2 /Shading {names['S1']} 0 R >>",
             stream(group + f" /BBox [0 0 {WIDE} {HIGH}]", f"0 g 0 0 {WIDE} {HIGH} re f"), stream(group + f" /BBox [0 0 {WIDE} {HIGH}]", f"1 g 0 0 150 {HIGH} re f"), image(["00FF"])]
    out, places = bytearray(b"%PDF-1.7\n"), []
    for i, o in enumerate(objs):
        places.append(len(out))
        out += f"{i + 1} 0 obj\n{o}\nendobj\n".encode()
    table = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode() + b"".join(b"%010d 00000 n \n" % p for p in places)
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{table}\n%%EOF\n".encode()
    path.write_bytes(out)


def pictures(path):
    data = subprocess.run(["pdftoppm", "-r", str(DPI), path], capture_output=True, check=True).stdout
    out, at = [], 0
    while at < len(data):
        head = re.match(rb"P6\s+(\d+)\s+(\d+)\s+255\s", data[at:at + 40])
        w, h = int(head[1]), int(head[2])
        at += head.end()
        out.append(np.frombuffer(data, np.uint8, w * h * 3, at).reshape(h, w, 3))
        at += w * h * 3
    return out


def light(p):
    v = np.where(p <= 0.04045, p / 12.92, ((p + 0.055) / 1.055) ** 2.4)
    return v @ np.array([0.2126, 0.7152, 0.0722])


def seen_share(d, with_it, without, alone):
    """For every letter, how many of its pixels differ enough to be noticed."""
    ys, xs = np.nonzero(alone[:, :, 0] < 100)
    one, two = with_it[ys, xs] / 255.0, without[ys, xs] / 255.0
    a, b = light(one) + 0.05, light(two) + 0.05
    noticed = (np.abs(one - two).max(axis=1) >= 0.1) | (np.maximum(a, b) / np.minimum(a, b) >= 1.25)
    px, py = (xs + 0.5) * 72 / DPI - d.x, HIGH - (ys + 0.5) * 72 / DPI - d.y
    t = math.radians(d.turn)
    along = px * math.cos(t) + py * math.sin(t)
    out, at = [], 0.0
    for c in d.word:
        end = at + WIDTH[c] * d.size / 1000
        mine = (along >= at) & (along < end)
        out.append(noticed[mine].mean() if mine.sum() >= 4 else None)
        at = end
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--pages", type=int, default=2000)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--show", type=int, default=5)
    p.add_argument("--plain", action="store_true")
    p.add_argument("--binary", default=str(HERE / "blood_pdf"))
    o = p.parse_args()
    r = random.Random(o.seed)
    count = dict.fromkeys(["hidden", "seen", "between", "missed", "stray", "told", "dropped"], 0)
    bad = []
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        for start in range(0, o.pages, 250):
            some = [drawing(r, not o.plain) for _ in range(min(250, o.pages - start))]
            names = [tmp / f"{k}.pdf" for k in ("with", "without", "alone")]
            for f, bodies in zip(names, ([d.page(True) for d in some], [d.page(False) for d in some], [d.page(True, True) for d in some])):
                write_pdf(f, bodies)
            run = subprocess.run([o.binary, "read", names[0], "all", "--raw"], capture_output=True, timeout=120)
            pages = re.split(r"=== page \d+ ===\n", run.stdout.decode())[1:]
            if len(pages) != len(some):
                sys.exit(f"{o.binary} read {len(pages)} of {len(some)} pages: {run.stderr.decode()}")
            with concurrent.futures.ThreadPoolExecutor() as pool:
                shown = list(pool.map(pictures, names))
            for i, (d, text, *pics) in enumerate(zip(some, pages, *shown)):
                text = "".join(l for l in text.split("\n") if not l.startswith("["))
                shown, gone = [], []
                for c, share in zip(d.word, seen_share(d, *pics)):
                    if share is None:
                        continue
                    kind = "hidden" if share < 0.05 else "seen" if share > 0.6 else "between"
                    count[kind] += 1
                    if kind == "hidden" and c in text:
                        shown.append(c)
                    if kind == "seen" and c not in text:
                        gone.append(c)
                if shown:
                    said = subprocess.run([o.binary, "check", names[0], str(i + 1)], capture_output=True, timeout=60).stdout.decode()
                    kind = "told" if "only a look at the page" in said else "stray" if len(shown) < 3 else "missed"
                    count[kind] += len(shown)
                    if kind == "missed":
                        bad.append((kind, start + i, d, shown, text.strip()))
                if gone:
                    count["dropped"] += len(gone)
                    bad.append(("dropped", start + i, d, gone, text.strip()))
    print(f"seed {o.seed}, {o.pages} pages: {count['hidden']} hidden letters, {count['missed']} missed, {count['stray']} stray, {count['told']} told. {count['seen']} seen letters, {count['dropped']} dropped. {count['between']} in between")
    for kind, i, d, letters, text in bad[:o.show]:
        print(f"  {kind} on page {i + 1}: {' '.join(letters)} of '{d.word}', read says '{text}'\n    {d.page(True)}")
    sys.exit(1 if count["missed"] + count["stray"] > 0.02 * count["hidden"] or count["dropped"] > 0.01 * count["seen"] else 0)


if __name__ == "__main__":
    main()
