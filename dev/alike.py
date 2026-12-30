#!/usr/bin/env python3
"""Have limen-git and git merge files that have the same few lines many times.

    python3 dev/alike.py LIMEN_GIT [SEED [FILES]]

Two branches in a new temporary folder change many such files, and both merge
one into the other. Every file has to be the same after it. Since 2.53 or 2.54
git compares changes again once they slid to each other, as limen-git does, so
older ones only have the number of files that differ told.
"""
import os, random, re, shutil, subprocess, sys, tempfile

tool = os.path.abspath(sys.argv[1])
seed = int(sys.argv[2]) if len(sys.argv) > 2 else 1
files = int(sys.argv[3]) if len(sys.argv) > 3 else 1000
rng = random.Random(seed)
top = os.path.realpath(tempfile.mkdtemp(prefix="alike"))
env = {"PATH": os.environ["PATH"], "HOME": top, "GIT_CONFIG_NOSYSTEM": "1", "LC_ALL": "C", "GIT_AUTHOR_DATE": "1700000000 +0100", "GIT_COMMITTER_DATE": "1700000000 +0100"}
version = tuple(map(int, re.findall(rb"\d+", subprocess.run(["git", "version"], capture_output=True).stdout)[:2]))
mine, theirs = os.path.join(top, "mine"), os.path.join(top, "theirs")


def git(*a):
    subprocess.run(["git", *a], cwd=theirs, env=env, check=True, capture_output=True)


def write(all):
    for k, lines in enumerate(all):
        with open(os.path.join(theirs, f"f{k}"), "w") as f:
            f.write("".join(l + "\n" for l in lines))


def change(lines, kinds):
    lines = list(lines)
    for _ in range(rng.choice([1, 1, 2, 3, 5])):
        at = rng.randint(0, len(lines))
        lines[at:at + rng.choice([0, 0, 1, 2, 4])] = [rng.choice(kinds + [str(rng.randint(100, 999))]) for _ in range(rng.choice([0, 1, 1, 2, 3]))]
    return lines


os.mkdir(theirs)
git("init", "-q", "-b", "main")
git("config", "user.name", "Ann")
git("config", "gc.auto", "0")
git("config", "maintenance.auto", "false")
git("config", "user.email", "ann@example.com")
base, one, two = [], [], []
for _ in range(files):
    kinds = ["a", "b", "c", "}", ""][:rng.choice([1, 1, 2, 3, 5])]
    base.append([rng.choice(kinds) for _ in range(rng.choice([3, 8, 12, 30]))])
    one.append(change(base[-1], kinds))
    two.append(change(base[-1], kinds))
write(base)
git("add", "-A")
git("commit", "-qm", "base")
git("switch", "-qc", "two")
write(two)
git("commit", "-qam", "two", "--allow-empty")
git("switch", "-q", "main")
write(one)
git("commit", "-qam", "one", "--allow-empty")
shutil.copytree(theirs, mine)
a = subprocess.run([tool, "merge", "two"], cwd=mine, env=env, capture_output=True, text=True)
b = subprocess.run(["git", "merge", "--no-edit", "two"], cwd=theirs, env=env, capture_output=True, text=True)
wrong, torn = [], 0
for k in range(files):
    x, y = (open(os.path.join(w, f"f{k}")).read() for w in (mine, theirs))
    torn += "<<<<<<<" in y
    if x != y:
        wrong.append(k)
if wrong and version >= (2, 54) or a.returncode != b.returncode:
    k = (wrong or [0])[0]
    print(f"seed {seed}: {len(wrong)} of {files} files differ; here {a.returncode} {a.stderr[-300:]}, git {b.returncode} {b.stderr[-300:]}")
    print("the first:", {"base": base[k], "ours": one[k], "theirs": two[k]})
    for w in mine, theirs:
        print(f"--- {os.path.basename(w)}:\n{open(os.path.join(w, f'f{k}')).read()}")
    sys.exit(f"left in {top}")
shutil.rmtree(top)
print(f"seed {seed}: {files} files merged, {torn} with conflicts, {len(wrong)} otherwise than this git does")
