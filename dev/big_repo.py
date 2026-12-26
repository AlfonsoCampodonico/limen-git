#!/usr/bin/env python3
"""Makes a large repository, the same each time, for dev/bench.py:

    python3 dev/big_repo.py DIR [FILES] [COMMITS]

50,000 files of made-up code in 2,500 folders, and 40,000 commits that change
one to four of them, unless told otherwise.
"""
import random, subprocess, sys

where = sys.argv[1]
nfiles = int(sys.argv[2]) if len(sys.argv) > 2 else 50000
ncommits = int(sys.argv[3]) if len(sys.argv) > 3 else 40000
rnd = random.Random(1)
words = [a + b for a in "ka lo mi re tu sa ne po vi da".split() for b in "ran tel mos dir pen sol gar bit lum nex".split()]


def line():
    w = rnd.choice(words)
    return rnd.choice([
        f"    let {w} = {rnd.choice(words)}({rnd.randrange(1000)})", f"    if {w} > {rnd.randrange(100)} {{", "    }", "",
        f"    // {' '.join(rnd.choices(words, k=6))}", f"    return {w} + {rnd.choice(words)}", f"fn {w}_{rnd.randrange(1000)}() {{", "}"])


paths = [f"{words[i % 25]}/{words[i // 25 % 10]}_{i // 250 % 10}/{words[i % 97]}_{i}.c" for i in range(nfiles)]
held = [[line() for _ in range(rnd.randrange(20, 200))] for _ in range(nfiles)]
subprocess.run(["git", "init", "-q", "-b", "main", where], check=True)
p = subprocess.Popen(["git", "fast-import", "--quiet"], cwd=where, stdin=subprocess.PIPE)
out = p.stdin.write


def commit(n, files):
    text = " ".join(rnd.choices(words, k=6)).capitalize() + "\n\n" + "\n".join(" ".join(rnd.choices(words, k=10)) for _ in range(rnd.randrange(6))) + "\n"
    when = 1500000000 + n * 3000
    who = f"{rnd.choice(words).capitalize()} <dev{rnd.randrange(40)}@example.com> {when} +0{rnd.randrange(10)}00"
    out(f"commit refs/heads/main\nauthor {who}\ncommitter {who}\ndata {len(text)}\n{text}\n".encode())
    for i in files:
        data = "\n".join(held[i]) + "\n"
        out(f"M 100644 inline {paths[i]}\ndata {len(data)}\n{data}\n".encode())


commit(0, range(nfiles))
for n in range(1, ncommits):
    files = rnd.sample(range(nfiles), rnd.randrange(1, 5))
    for i in files:
        at = rnd.randrange(len(held[i]))
        held[i][at:at + rnd.randrange(4)] = [line() for _ in range(rnd.randrange(1, 5))]
    commit(n, files)
p.stdin.close()
if p.wait():
    sys.exit("git fast-import failed")
subprocess.run(["git", "reset", "-q", "--hard"], cwd=where, check=True)
subprocess.run(["git", "repack", "-adfq", "--window=10"], cwd=where, check=True)
