#!/usr/bin/env python3
"""Makes a repository whose commits move and change files at random, for
dev/compare.py:

    python3 dev/moved_repo.py DIR [SEED] [COMMITS]

Files share many of their lines and names, so that which of them moved where
is often a close call.
"""
import os, random, subprocess, sys

repo = sys.argv[1]
rand = random.Random(int(sys.argv[2]) if len(sys.argv) > 2 else 1)
os.makedirs(repo)


def git(*a):
    subprocess.run(["git", "-c", "gc.auto=0", *a], cwd=repo, check=True, stdout=subprocess.DEVNULL)


def line():
    if rand.random() < 0.02:
        return "long " * rand.randint(10, 60)
    return " ".join(rand.choice(words) for _ in range(rand.randint(0, 6))) + rand.choice(["", "", "", "\r"])


def path():
    return "/".join(rand.choice(["a", "b", "c dir", "d"]) for _ in range(rand.randint(0, 3))) .strip("/") + "/" + rand.choice(["mod.rs", "index", "x.c", f"f{rand.randint(0, 60)}"])


def edit(lines):
    how = rand.choice([0, 0, 0.05, 0.2, 0.3, 0.4, 0.5, 0.6])
    out = []
    for l in lines:
        r = rand.random()
        if r < how / 2:
            continue
        out.append(line() if r < how else l)
        if rand.random() < how / 3:
            out.append(line())
    return out


words = [f"w{i}" for i in range(40)]
shared = [[line() for _ in range(rand.randint(5, 80))] for _ in range(6)]
files = {}
git("init", "-q", "-b", "main")
git("config", "user.name", "Someone")
git("config", "user.email", "someone@example.com")
for n in range(int(sys.argv[3]) if len(sys.argv) > 3 else 60):
    before = dict(files)
    for _ in range(rand.randint(1, 12)):
        files[path()] = edit(rand.choice(shared)) if rand.random() < 0.7 else [line() for _ in range(rand.randint(0, 40))]
    for p in rand.sample(sorted(before), min(len(before), rand.randint(0, 25))):
        if p in files:
            files[path()] = edit(files.pop(p))
    for p in before:
        if p not in files:
            os.unlink(f"{repo}/{p}")
    for p, lines in files.items():
        if before.get(p) != lines:
            os.makedirs(os.path.dirname(f"{repo}/{p}") or repo, exist_ok=True)
            with open(f"{repo}/{p}", "w", newline="") as f:
                f.write("\n".join(lines) + ("\n" if lines and len(lines) % 7 else ""))
    git("add", "-A")
    git("commit", "-q", "--allow-empty", "-m", f"commit {n}")
