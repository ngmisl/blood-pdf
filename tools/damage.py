#!/usr/bin/env python3
"""Damages PDF files at random and looks for crashes and endless runs.

    python3 tools/damage.py FOLDER [SECONDS] [SEED]

Every run must end with exit code 0, 1 or 2 within a minute. Pictures of noise take the longest.
"""
import concurrent.futures, os, pathlib, random, re, subprocess, sys, tempfile, time

HERE = pathlib.Path(__file__).resolve().parent.parent
folder, seconds, seed = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 45, int(sys.argv[3]) if len(sys.argv) > 3 else 1
files = [f.read_bytes() for f in sorted(pathlib.Path(folder).rglob("*.pdf")) if f.stat().st_size < 900_000]
end = time.time() + seconds
out = pathlib.Path(tempfile.mkdtemp(prefix="damaged-"))


def damage(rnd):
    b = bytearray(rnd.choice(files))
    kind = rnd.randrange(6)
    if kind == 0:
        for _ in range(rnd.randrange(1, 40)): b[rnd.randrange(len(b))] = rnd.randrange(256)
    elif kind == 1: del b[rnd.randrange(len(b)):]
    elif kind == 2:
        a = rnd.randrange(len(b)); del b[a:a + rnd.randrange(1, 2000)]
    elif kind in (3, 4):  # Numbers are what lengths, counts and places are made of.
        spots = list(re.finditer(rb"-?\d+(\.\d+)?", b))
        for m in sorted(rnd.sample(spots, min(len(spots), rnd.randrange(1, 9))), key=lambda m: -m.start()):
            b[m.start():m.end()] = rnd.choice([b"0", b"-1", b"1", b"2147483647", b"4294967296", b"-99999999999", b"18446744073709551615", b"9e99", b"0.00001", b"7", str(rnd.randrange(60)).encode()])
    else:
        a, c = rnd.randrange(len(b)), rnd.randrange(len(b)); n = rnd.randrange(1, 3000); b[a:a + n] = b[c:c + n]
    return bytes(b)


def work(k):
    rnd = random.Random(seed * 1000 + k)
    runs, codes, bad = 0, {}, []
    while time.time() < end:
        data = damage(rnd)
        f = out / f"{k}.pdf"
        f.write_bytes(data)
        cmd = rnd.choice([["map", f], ["read", f, "all"], ["read", f, "all"], ["check", f], ["find", f, "the"]])
        try: code = subprocess.run([HERE / "blood_pdf", *cmd], capture_output=True, timeout=60).returncode
        except subprocess.TimeoutExpired: code = "too long"
        runs += 1
        codes[code] = codes.get(code, 0) + 1
        if code not in (0, 1, 2):
            keep = out / f"bad-{k}-{runs}-{cmd[0]}-{code}.pdf"
            keep.write_bytes(data)
            bad.append(str(keep))
    return runs, codes, bad


with concurrent.futures.ThreadPoolExecutor(3) as pool: results = list(pool.map(work, range(3)))
codes = {}
for _, c, _ in results:
    for k, v in c.items(): codes[k] = codes.get(k, 0) + v
bad = [b for r in results for b in r[2]]
print(f"{sum(r[0] for r in results)} damaged files, exit codes {codes}, {len(bad)} crashes or endless runs")
for b in bad[:20]: print(b)
sys.exit(1 if bad else 0)
