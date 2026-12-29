#!/usr/bin/env python3
"""Compares what blood_pdf reads with what pdftotext reads, file by file.

    python3 tools/compare.py FOLDER [--words N]

Needs pdftotext (poppler) and a built ./blood_pdf. Counts words of two or more letters:
  found     share of pdftotext's words that blood_pdf has too
  extra     share of blood_pdf's words that pdftotext does not have
  order     share of pdftotext's neighbouring words that are neighbours in blood_pdf's text too
--words N shows up to N words that differ. Neither program is always right: look at the file.
"""
import collections, pathlib, re, subprocess, sys, time, unicodedata

HERE = pathlib.Path(__file__).resolve().parent.parent


def words(text):
    return collections.Counter(in_order(text))


def pairs(text):
    w = in_order(text)
    return collections.Counter(zip(w, w[1:]))


def in_order(text):
    text = unicodedata.normalize("NFKC", text)
    text = re.sub(r"-\n\s*(?=[a-zà-ÿ])", "", text).replace("\u00ad", "")
    return re.findall(r"[^\W\d_]{2,}", text)


def ours(path):
    begin = time.time()
    r = subprocess.run([HERE / "blood_pdf", "read", path, "all", "--raw"], capture_output=True, timeout=60)
    took = time.time() - begin
    lines = r.stdout.decode().split("\n")[1:]
    text = "\n".join(l for l in lines if not re.match(r"=== page \d+ ===$", l) and not re.match(r"\[.*(would not see|cannot be read|no text in the file|a scan|does not say|is not known|among its text).*\]$|\[empty\]$", l))
    return r.returncode, text, took, r.stderr.decode().strip()


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    show = int(args.pop()) if "--words" in sys.argv else 0
    files = sorted(pathlib.Path(args[0]).rglob("*.pdf"))
    total = [0] * 6
    print("  found   extra   order   words    time")
    unread = 0
    for f in files:
        code, text, took, error = ours(f)
        other = subprocess.run(["pdftotext", "-enc", "UTF-8", f, "-"], capture_output=True).stdout.decode()
        theirs = words(other)
        if code != 0:
            unread += 1
            print(f"{'-':>7} {'-':>7} {'-':>7} {sum(theirs.values()):7} {took:6.2f}s  {f.name}: {error}")
            continue
        mine = words(text)
        both, a, b = sum((mine & theirs).values()), sum(theirs.values()), sum(mine.values())
        next_to = pairs(other)
        kept, of = sum((pairs(text) & next_to).values()), sum(next_to.values())
        total = [total[0] + both, total[1] + a, total[2] + b, total[3] + took, total[4] + kept, total[5] + of]
        print(f"{both / a if a else 1:7.3f} {1 - both / b if b else 0:7.3f} {kept / of if of else 1:7.3f} {a:7} {took:6.2f}s  {f.name}")
        if show:
            for name, x in (("not found", theirs - mine), ("extra", mine - theirs)):
                if x: print(f"          {name}: {' '.join(w for w, _ in x.most_common(show))}")
    print(f"{total[0] / total[1]:7.3f} {1 - total[0] / total[2]:7.3f} {total[4] / total[5]:7.3f} {total[1]:7} {total[3]:6.2f}s  all {len(files)} files, {unread} of them not read")


main()
