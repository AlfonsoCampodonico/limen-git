#!/usr/bin/env python3
"""Has worktrees with only some of the files in them go through the same random
steps with git and with limen-git, and looks for differences.

    python3 dev/sparse.py LIMEN_GIT [SEED [ROUNDS]]
"""
import os, random, shutil, subprocess, sys, tempfile

tool = os.path.abspath(sys.argv[1])
seed = int(sys.argv[2]) if len(sys.argv) > 2 else 1
rounds = int(sys.argv[3]) if len(sys.argv) > 3 else 60
rng = random.Random(seed)
top = os.path.realpath(tempfile.mkdtemp(prefix="sparse"))
env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
env.update(HOME=top, GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="Ann", GIT_AUTHOR_EMAIL="ann@example.com", GIT_COMMITTER_NAME="Ann", GIT_COMMITTER_EMAIL="ann@example.com", LC_ALL="C", GIT_EDITOR="true")
sides = {"git": os.path.join(top, "git"), "limen": os.path.join(top, "limen")}
clock = 1700000000
FOLDERS = ["a", "a/b", "a/b/c", "d", "d/e", "f g", "h", "h/i/j"]
FILES = ["top", "x.md"] + [f"{d}/{n}" for d in FOLDERS for n in ("one", "two.md")]


def run(side, *args, plain=False, cwd=None, ok=False):
    e = dict(env, GIT_AUTHOR_DATE=f"{clock} +0100", GIT_COMMITTER_DATE=f"{clock} +0100")
    r = subprocess.run(["git" if side == "git" or plain else tool, *args], cwd=cwd or sides[side], env=e, capture_output=True, text=True, errors="replace", timeout=60)
    if ok and r.returncode:
        sys.exit(f"{side} {args}: {r.stdout}{r.stderr}")
    return r


def put(path, text):
    for at in sides.values():
        full = os.path.join(at, path)
        if text is None:
            if os.path.exists(full):
                os.remove(full)
            continue
        if not os.path.isdir(os.path.dirname(full)):
            os.makedirs(os.path.dirname(full))
        with open(full, "w") as f:
            f.write(text)


def state(side, at=None):
    at = at or sides[side]
    see = lambda *a: run(side, *a, plain=True, cwd=at).stdout
    out = {"tags": see("ls-files", "-t"), "index": see("ls-files", "-s"), "head": see("log", "--format=%H %s", "-3"), "own": run(side, "status", "--porcelain", plain=True, cwd=at).stdout}
    disk = []
    for up, folders, files in os.walk(at):
        folders[:] = sorted(f for f in folders if f != ".git")
        for f in sorted(files):
            if f != ".git":
                disk.append((os.path.relpath(os.path.join(up, f), at), open(os.path.join(up, f)).read()))
    out["disk"] = "\n".join(f"{p}: {t[:60]!r}" for p, t in disk)
    git = see("rev-parse", "--absolute-git-dir").strip()
    for name in ("info/sparse-checkout", "config.worktree"):
        path = os.path.join(git, name)
        out[name] = open(path).read() if os.path.exists(path) else ""
    out["config"] = see("config", "--local", "--list")
    out["fsck"] = str(run(side, "fsck", plain=True, cwd=at).returncode)
    return out


for side, at in sides.items():
    os.makedirs(at)
    run(side, "init", "-q", "-b", "main", plain=True, ok=True)
for p in FILES:
    put(p, f"{p}\n" + "".join(f"line {n}\n" for n in range(12)))
for side in sides:
    run(side, "add", "-A", plain=True, ok=True)
    run(side, "commit", "-qm", "start", plain=True, ok=True)
heads = ["main"]
count = 0
trees = 0
for n in range(rounds):
    clock += 60
    what = rng.choice(["set", "set", "add", "plain", "reapply", "disable", "init", "switch", "switch", "switch", "commit", "commit", "edit", "stray", "merge", "reset", "rm", "mv", "stage", "stage", "restore", "pick", "worktree", "gone"])
    some = rng.sample(FOLDERS, rng.choice([1, 1, 2, 3]))
    file = rng.choice(FILES)
    steps = []
    cwd = None
    if what == "set":
        steps = [("sparse-checkout", "set", *rng.choice([[], ["--cone"]]), *some)]
    elif what == "add":
        steps = [("sparse-checkout", "add", *some)]
    elif what == "plain":
        steps = [("sparse-checkout", "set", "--no-cone", *rng.choice([["/*", "!/a/"], ["*.md"], ["/a/", "!/a/b/", "/a/b/c/"], ["one"], ["/top", "h"], ["d/*"]]))]
    elif what in ("reapply", "disable", "init"):
        steps = [("sparse-checkout", what)]
    elif what == "switch":
        if rng.random() < 0.5 or len(heads) < 2:
            heads.append(f"b{n}")
            steps = [("switch", "-q", "-c", f"b{n}", *rng.choice([[], ["HEAD~1"], ["HEAD~2"]]))]
        else:
            steps = [("switch", "-q", rng.choice(heads))]
    elif what in ("commit", "edit"):
        there = [f for f in FILES if os.path.exists(os.path.join(sides["git"], f))]
        for f in rng.sample(there, min(len(there), 2)):
            text = open(os.path.join(sides["git"], f)).read().split("\n")
            text[rng.randrange(len(text))] = f"changed {n}"
            put(f, "\n".join(text))
        if what == "commit":
            steps = [("commit", "-am", f"change {n}")] if rng.random() < 0.7 else [("add", "-u"), ("commit", "-m", f"change {n}")]
    elif what == "stray":
        # one that is not to be there, or one that is, or a new one
        put(rng.choice([file, file, os.path.dirname(file) + "/new" if "/" in file else "new"]), rng.choice([f"{file}\n" + "".join(f"line {k}\n" for k in range(12)), f"stray {n}\n"]))
    elif what == "gone":
        put(file, None)
    elif what == "merge":
        steps = [("merge", *rng.choice([[], ["--no-ff"]]), "-m", f"joined {n}", rng.choice(heads))]
    elif what == "pick":
        steps = [("cherry-pick", rng.choice(heads))]
    elif what == "reset":
        steps = [("reset", "-q", rng.choice(["--hard", "--hard", "--mixed", "--soft"]), rng.choice(["HEAD", "HEAD", "HEAD~1"]))]
    elif what == "rm":
        steps = [("rm", "-q", "-r", file if rng.random() < 0.7 else some[0])]
    elif what == "mv":
        steps = [("mv", file, rng.choice([f"moved{n}", f"a/moved{n}", f"h/moved{n}"]))]
    elif what == "stage":
        steps = [("add", *rng.choice([["-A"], ["-u"], [file], ["."], ["--sparse", "-A"]]))]
    elif what == "restore":
        steps = [("restore", *rng.choice([[file], ["."], ["--staged", "."], ["--staged", "--worktree", "."]]))]
    elif what == "worktree":
        trees += 1
        for side in sides:
            run(side, "worktree", "add", "--detach", os.path.join(top, side + f"-tree{trees}"), ok=False)
        a, b = (state(side, os.path.join(top, side + f"-tree{trees}")) for side in sides)
        if a != b:
            print(f"seed {seed}, round {n}: a worktree")
            for k in a:
                if a[k] != b[k]:
                    print(f"=== {k}\n--- git\n{a[k]}\n--- limen\n{b[k]}")
            sys.exit(f"left in {top}")
        continue
    for step in steps:
        # git takes a file that was written again for changed until it looks
        for side in sides:
            run(side, "update-index", "-q", "--refresh", plain=True)
        got = {side: run(side, *step) for side in sides}
        a, b = state("git"), state("limen")
        if step[:2] == ("restore", "--staged") and a != b:
            # git has files that are not to be there count as gone after that
            for side in sides:
                run(side, "sparse-checkout", "reapply", plain=True)
            a, b = state("git"), state("limen")
        if "CONFLICT" in got["git"].stdout + got["git"].stderr:
            for side in sides:
                # limen-git leaves some conflicts to git, and begins nothing then
                run(side, step[0], "--abort", plain=True, ok=side == "git" or got[side].returncode == 0)
            continue
        if what == "pick" and os.path.exists(os.path.join(sides["git"], ".git/CHERRY_PICK_HEAD")):
            # nothing was left of it; git would begin another one over it
            for side in sides:
                run(side, "cherry-pick", "--quit", plain=True, ok=True)
        if a == b and (got["git"].returncode == 0) == (got["limen"].returncode == 0):
            count += got["git"].returncode == 0
            continue
        print(f"seed {seed}, round {n}: {' '.join(step)}")
        for side in sides:
            print(f"--- {side} {got[side].returncode}\n{got[side].stdout}{got[side].stderr}")
        for k in a:
            if a[k] != b[k]:
                print(f"=== {k}\n--- git\n{a[k]}\n--- limen\n{b[k]}")
        sys.exit(f"left in {top}")
shutil.rmtree(top)
print(f"seed {seed}: {rounds} rounds the same, {count} steps done")
