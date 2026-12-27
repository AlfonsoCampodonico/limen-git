#!/usr/bin/env python3
"""Clones that leave objects out, as with --filter=blob:none, made and used by
git and by limen-git-remote in the same way, and held against each other.

    python3 dev/partial.py LIMEN_GIT_REMOTE [SEED [ROUNDS]]

After each step the files, the index, the refs, `git fsck` and, for the clone
itself, which objects are missing have to be the same.
"""
import os, random, shutil, subprocess, sys, tempfile

tool = os.path.abspath(sys.argv[1])
seed = int(sys.argv[2]) if len(sys.argv) > 2 else 1
rounds = int(sys.argv[3]) if len(sys.argv) > 3 else 25
rng = random.Random(seed)
top = os.path.realpath(tempfile.mkdtemp(prefix="partial"))
up = os.path.join(top, "up")
sides = {"git": os.path.join(top, "git"), "limen": os.path.join(top, "limen")}
clock = 1700000000
env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
env.update(HOME=top, GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="Ann", GIT_AUTHOR_EMAIL="ann@example.com", GIT_COMMITTER_NAME="Ann", GIT_COMMITTER_EMAIL="ann@example.com", LC_ALL="C", GIT_EDITOR="true")
FILES = ["top", "a/one", "a/two", "a/b/three", "c/four", "c/big", "run.sh"]
version = tuple(int(x) for x in subprocess.run(["git", "version"], capture_output=True, text=True).stdout.split()[2].split(".")[:2])


def run(cwd, *cmd, ok=True):
    e = dict(env, GIT_AUTHOR_DATE=f"{clock} +0100", GIT_COMMITTER_DATE=f"{clock} +0100", PWD=cwd)
    r = subprocess.run(cmd, cwd=cwd, env=e, capture_output=True, text=True, errors="replace", timeout=120)
    if ok and r.returncode:
        sys.exit(f"seed {seed}: {cmd} in {cwd}: {r.stdout}{r.stderr}\nleft in {top}")
    return r


def change(at, some=None):
    for f in some or rng.sample(FILES, rng.randint(1, 3)):
        path = os.path.join(at, f)
        lines = open(path).read().split("\n") if os.path.exists(path) else [f"{f} {i}" for i in range(900 if f == "c/big" else 30)]
        lines[rng.randrange(len(lines))] = f"changed {rng.randrange(10**6)}"
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as out:
            out.write("\n".join(lines))


def grow(n, first=False):
    global clock
    for k in range(n):
        clock += 60
        if (not first or k > 3) and rng.random() < 0.2:
            names = run(up, "git", "for-each-ref", "--format=%(refname:short)", "refs/heads").stdout.split()
            if rng.random() < 0.5 and len(names) < 6:
                run(up, "git", "switch", "-q", "-c", f"b{clock}", *rng.choice([[], ["HEAD~1"]]))
            else:
                run(up, "git", "switch", "-q", rng.choice(names))
        change(up)
        run(up, "git", "add", "-A")
        run(up, "git", "commit", "-q", "-m", f"change {clock}")
    run(up, "git", "switch", "-q", "main")


def state(at):
    out = {
        "refs": run(at, "git", "for-each-ref", "--format=%(refname) %(objectname)").stdout,
        "index": run(at, "git", "ls-files", "-s", "-t").stdout,
        "status": run(at, "git", "status", "--porcelain=v2", "--branch").stdout,
        "stashed": run(at, "git", "stash", "list").stdout,
        "fsck": str(run(at, "git", "fsck", "--connectivity-only", ok=False).returncode),
    }
    files = {}
    for folder, _, names in os.walk(at):
        if "/.git" in folder:
            continue
        for n in names:
            files[os.path.relpath(os.path.join(folder, n), at)] = open(os.path.join(folder, n)).read()
    out["files"] = "\n".join(f"{k}: {v!r}" for k, v in sorted(files.items()))
    return out


def missing(at):
    return "\n".join(sorted(l for l in run(at, "git", "rev-list", "--objects", "--all", "--missing=print").stdout.split("\n") if l.startswith("?")))


def same(what, a, b, got):
    if a == b:
        return
    print(f"seed {seed}: {what}")
    for side in got:
        print(f"--- {side} {got[side].returncode}\n{got[side].stdout[-2000:]}{got[side].stderr[-2000:]}")
    for k in a:
        if a[k] != b[k]:
            print(f"=== {k}\n--- git\n{a[k]}\n--- limen\n{b[k]}")
    sys.exit(f"left in {top}")


run(top, "git", "init", "-q", "-b", "main", up, *rng.choice([[], [], ["--object-format=sha256"]]))
# what is got later is not asked for by a person, which git lets no file:// do
run(up, "git", "config", "--global", "protocol.file.allow", "always")
run(up, "git", "config", "uploadpack.allowFilter", "true")
run(up, "git", "config", "receive.denyCurrentBranch", "ignore")
change(up, FILES)
run(up, "git", "add", "-A")
run(up, "git", "commit", "-q", "-m", "start")
grow(9, True)
run(up, "git", "tag", "-a", "-m", "one", "v1", "HEAD~2")
how = rng.choice(["blob:none", "blob:none", "blob:limit=1k", "blob:limit=700", "tree:0", "tree:1"])
more = rng.choice([[], [], [], ["--no-checkout"], ["--sparse"], ["--depth=3"], ["--branch", "v1"]])
got = {side: run(top, "git" if side == "git" else tool, "clone", f"--filter={how}", *more, f"file://{up}", at) for side, at in sides.items()}
a, b = ({**state(at), "missing": missing(at), "config": sorted(run(at, "git", "config", "-l", "--local").stdout.split("\n")), "ends": str(os.path.exists(at + "/.git/shallow"))} for at in sides.values())
same(f"clone --filter={how} {' '.join(more)}", a, b, got)
if "--no-checkout" in more:
    for side, at in sides.items():
        run(at, "git" if side == "git" else tool, "reset", "--hard")
count = 0
for n in range(rounds):
    clock += 60
    what = rng.choice(["grow", "pull", "pull", "fetch", "switch", "switch", "commit", "commit", "merge", "pick", "restore", "reset", "log", "push", "show", "stash", "blame", "sparse"])
    refs = run(sides["git"], "git", "for-each-ref", "--format=%(refname:short)", "refs/heads", "refs/remotes").stdout.split()
    refs = [r for r in refs if r not in ("origin", "origin/HEAD")]
    one = rng.choice(refs)
    file = rng.choice(FILES)
    talks = False
    if what == "grow":
        grow(rng.randint(1, 4))
        continue
    if what in ("pull", "fetch"):
        cmd = [what, *(["--no-rebase"] if what == "pull" else [])]
    elif what == "switch":
        cmd = ["switch", "--detach", one] if one.startswith("origin/") else ["switch", one]
    elif what == "commit":
        state_of = rng.getstate()
        for at in sides.values():
            rng.setstate(state_of)
            change(at)
        for at in sides.values():
            run(at, "git", "add", "-A", ok=False)
        cmd = ["commit", "-m", f"mine {n}"]
    elif what == "merge":
        cmd = ["merge", "-m", f"joined {n}", one]
    elif what == "pick":
        cmd = ["cherry-pick", one]
    elif what == "restore":
        cmd = ["restore", "--source", one, file]
    elif what == "reset":
        cmd = ["reset", "-q", rng.choice(["--hard", "--mixed"]), rng.choice([one, "HEAD", "HEAD~1"])]
    elif what == "log":
        cmd, talks = ["log", "-p", rng.choice([one, "--all"])], True
    elif what == "show":
        cmd, talks = ["show", one], True
    elif what == "blame":
        cmd, talks = ["blame", file], True
    elif what == "push":
        cmd = ["push", "origin", f"HEAD:refs/heads/p{n}"]
    elif what == "stash":
        state_of = rng.getstate()
        for at in sides.values():
            rng.setstate(state_of)
            change(at)
        cmd = ["stash", rng.choice(["push", "push", "pop"])]
    else:
        cmd = ["sparse-checkout", *rng.choice([["set", "a"], ["set", "c"], ["disable"]])]
    if cmd[0] == "push":
        # one after the other, to where they do not meet
        for side in sides:
            run(up, "git", "update-ref", "-d", f"refs/heads/p{n}", ok=False)
            r = run(sides[side], "git" if side == "git" else tool, *cmd, ok=False)
            got[side] = r
            if r.returncode == 0:
                run(sides[side], "git", "fsck", "--connectivity-only")
    else:
        got = {side: run(at, "git" if side == "git" else tool, *cmd, ok=False) for side, at in sides.items()}
    if cmd[0] == "stash" and "not our ref" in got["git"].stderr:
        # git asks the remote for what is only here so far, and gives up
        break
    a, b = (state(at) for at in sides.values())
    # what is said is for compare.py; here it is that all was there to say it
    if talks and got["git"].returncode == 0:
        a["said"], b["said"] = got["git"].stdout, got["limen"].stdout
    torn = "CONFLICT" in got["git"].stdout + got["git"].stderr
    if not torn:
        a["went"], b["went"] = str(got["git"].returncode == 0), str(got["limen"].returncode == 0)
        same(f"round {n}: {' '.join(cmd)}", a, b, got)
        count += got["git"].returncode == 0
    for at in sides.values():
        for left, stop in (("MERGE_HEAD", "merge"), ("CHERRY_PICK_HEAD", "cherry-pick")):
            if os.path.exists(f"{at}/.git/{left}"):
                run(at, "git", stop, "--abort", ok=False)
        if torn or cmd[0] in ("cherry-pick", "stash", "restore", "commit"):
            run(at, "git", "reset", "-q", "--hard")
shutil.rmtree(top)
print(f"seed {seed}: clone --filter={how} {' '.join(more)}, {rounds} rounds the same, {count} steps done")
