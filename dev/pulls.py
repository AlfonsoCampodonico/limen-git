#!/usr/bin/env python3
"""Pulls with limen-git-remote and with git, and holds what they leave against
each other:

    python3 dev/pulls.py LIMEN_GIT_REMOTE [SEED [ROUNDS]]

Two clones of the same repository are taken through the same random changes,
their own and those of someone else. After each pull their refs, the history of
these, the index, the files, FETCH_HEAD, what a merge left and `git fsck` have
to be the same.
"""
import os, random, re, shutil, subprocess, sys, tempfile

tool = os.path.abspath(sys.argv[1])
seed = int(sys.argv[2]) if len(sys.argv) > 2 else 1
rounds = int(sys.argv[3]) if len(sys.argv) > 3 else 25
rng = random.Random(seed)
top = os.path.realpath(tempfile.mkdtemp(prefix="pulls"))
up, other, mine, theirs = (os.path.join(top, d) for d in ("up.git", "other", "mine", "theirs"))
clock = 1700000000
env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
env.update(HOME=top, GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="Ann", GIT_AUTHOR_EMAIL="ann@example.com", GIT_COMMITTER_NAME="Ann", GIT_COMMITTER_EMAIL="ann@example.com", LC_ALL="C")
kind = rng.choice(["sha1", "sha1", "sha256"])


def run(cwd, *cmd, ok=True):
    e = dict(env, GIT_AUTHOR_DATE=f"{clock} +0000", GIT_COMMITTER_DATE=f"{clock} +0000", PWD=cwd)
    r = subprocess.run(cmd, cwd=cwd, env=e, capture_output=True)
    if ok and r.returncode:
        sys.exit(f"{cmd} in {cwd}: {r.stderr.decode()}\nleft in {top}")
    return r


def git(cwd, *a, **k):
    return run(cwd, "git", *a, **k).stdout.decode()


names = ["a", "b.txt", "x/y", "x/z", "deep/er/file", "run.sh"]


def change(dirs, commit=True, some=None):
    """The same change to files in each of these worktrees."""
    global clock
    clock += rng.choice([1, 60, 3600])
    for name in some or rng.sample(names, rng.randint(1, 2)):
        what, at, text = rng.random(), rng.random(), f"{rng.randint(0, 999)}\n"
        for d in dirs:
            p = os.path.join(d, name)
            if what < 0.06 and os.path.exists(p) and not some:
                os.remove(p)
                continue
            lines = open(p).readlines() if os.path.exists(p) else [f"{name} {i}\n" for i in range(40)]
            k = int(at * len(lines))
            lines[k:k + 1] = [text]
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w") as f:
                f.writelines(lines)
    if commit:
        for d in dirs:
            git(d, "add", "-A")
            git(d, "commit", "-q", "--allow-empty", "-m", f"change {clock}")


def upstream():
    global clock
    for _ in range(rng.choice([0, 1, 1, 2, 3])):
        heads = git(up, "for-each-ref", "--format=%(refname:short)", "refs/heads").split()
        git(other, "fetch", "-q", "--prune", "--prune-tags", "--force", "origin", "+refs/heads/*:refs/remotes/origin/*")
        what, at = rng.choice(["commit", "commit", "commit", "branch", "tag", "back"]), rng.choice(heads + ["main"] * 3)
        git(other, "checkout", "-q", "-f", "--detach", f"origin/{at}")
        git(other, "clean", "-qfd")
        if what == "commit":
            change([other])
            git(other, "push", "-q", "origin", f"HEAD:refs/heads/{at}")
        elif what == "branch":
            git(other, "push", "-q", "-f", "origin", f"HEAD:refs/heads/{rng.choice(['one', 'two', 'far/off'])}")
        elif what == "tag":
            clock += 1
            t = f"v{clock}"
            git(other, "tag", *rng.choice([[], ["-a", "-m", "a tag"]]), t)
            git(other, "push", "-q", "origin", t)
        elif what == "back" and at != "main" and run(other, "git", "rev-parse", "-q", "--verify", "HEAD~1", ok=False).returncode == 0:
            git(other, "push", "-q", "-f", "origin", f"HEAD~1:refs/heads/{at}")


def state(d):
    out = {k: git(d, *a, ok=k != "fsck") for k, a in {"refs": ["for-each-ref"], "status": ["status", "--porcelain=v2", "--branch"], "index": ["ls-files", "-s"], "config": ["config", "--local", "--list"], "fsck": ["fsck", "--no-dangling", "--no-reflogs"]}.items()}
    for n in ("HEAD", "ORIG_HEAD", "FETCH_HEAD", "MERGE_HEAD", "MERGE_MODE", "MERGE_MSG"):
        p = os.path.join(d, ".git", n)
        out[n] = open(p).read() if os.path.exists(p) else ""
    for at, _, some in os.walk(d):
        if "/.git" not in at or "/.git/logs" in at:
            for n in some:
                p = os.path.join(at, n)
                out[os.path.relpath(p, d)] = f"{os.stat(p).st_mode}\n{open(p).read()}"
    return out


git(top, "init", "-q", "--bare", f"--object-format={kind}", "-b", "main", up)
git(top, "clone", "-q", up, other)
change([other], some=names)
git(other, "push", "-q", "origin", "HEAD:refs/heads/main")
version = tuple(map(int, re.findall(r"\d+", git(top, "version"))[:2]))
for d in (mine, theirs):
    git(top, "clone", "-q", "../" + os.path.basename(top) + "/up.git", d)
    git(d, "remote", "set-url", "origin", rng.choice(["../up.git"]))
    git(d, "config", "gc.auto", "0")
    # what git says of the ways to merge is told apart below
    git(d, "config", "core.editor", "true")
    if version < (2, 50):
        git(d, "config", "remote.origin.followRemoteHEAD", "never")


def both(*a, **k):
    for d in (mine, theirs):
        git(d, *a, **k)


for key, values in {"pull.rebase": ["false", "false", "false", "true"], "pull.ff": ["only", "false", "true"], "branch.main.rebase": ["false", "true"], "merge.ff": ["false", "only"], "fetch.prune": ["true"]}.items():
    if rng.random() < (0.6 if key == "pull.rebase" else 0.15):
        both("config", key, rng.choice(values))

counts = {}
for n in range(rounds):
    upstream()
    clock += 10
    for _ in range(rng.choice([0, 0, 0, 1, 2])):
        change([mine, theirs])
    if rng.random() < 0.15:
        change([mine, theirs], commit=False)
        if rng.random() < 0.3:
            both("add", "-A")
    if rng.random() < 0.15:
        b = rng.choice(["one", "two", "main", "own", "far/off"])
        for d in (mine, theirs):
            run(d, "git", "reset", "-q", "--hard")
            if run(d, "git", "switch", "-q", b, ok=False).returncode:
                git(d, "switch", "-q", "-c", b, ok=False)
    elif rng.random() < 0.05:
        both("reset", "-q", "--hard")
        both("switch", "-q", "--detach")
    elif rng.random() < 0.04:
        # as after an init
        both("reset", "-q", "--hard")
        both("switch", "-q", "--orphan", f"new{n}")
        for d in (mine, theirs):
            os.remove(os.path.join(d, ".git/index"))
        both("config", f"branch.new{n}.remote", "origin")
        both("config", f"branch.new{n}.merge", "refs/heads/main")
    args = []
    if rng.random() < 0.3:
        args.append(rng.choice(["--ff-only", "--no-ff", "--ff", "--no-rebase", "--no-rebase", "--rebase"]))
    if rng.random() < 0.15:
        args.append(rng.choice(["--tags", "--prune", "--no-tags"]))
    if rng.random() < 0.25:
        args.append(rng.choice(["origin", "origin", "../up.git", up, "."]))
        if rng.random() < 0.7:
            heads = git(up, "for-each-ref", "--format=%(refname:short)", "refs/heads", "refs/tags").split() if args[-1] != "." else ["main"]
            args.append(rng.choice(heads + ["main", "main", "none", "refs/heads/main", "HEAD"]))
    before = git(mine, "rev-parse", "-q", "--verify", "HEAD", ok=False)
    had = git(mine, "for-each-ref")
    a, b = run(mine, tool, "pull", *args, ok=False), run(theirs, "git", "pull", *args, ok=False)
    said = a.stderr.decode() + a.stdout.decode()
    # what is left to git by design
    left = next((w for w in ("for git to do", "which is for git to merge", "with a message of its own") if w in said), "")
    if "up to date" in said and "rebased and updated" in b.stderr.decode():
        # it makes commits anew that are on top already, as when the remote
        # went back or there are merges among them
        left = "rebase"
    kinds = "left to git" if left else "conflicts" if "there are conflicts" in said else "refused" if a.returncode else "merged" if "Merge made" in said else "nothing new" if "up to date" in said else "forward"
    x, y = state(mine), state(theirs)
    if kinds == "refused" and b.returncode:
        # git can get further before it sees that it cannot be
        for k in ("ORIG_HEAD", ".git/logs/HEAD"):
            x.pop(k, None), y.pop(k, None)
    if not left and ((a.returncode != 0) != (b.returncode != 0) or x != y) or left and git(mine, "rev-parse", "-q", "--verify", "HEAD", ok=False) != before:
        print(f"seed {seed} ({kind}): round {n}: pull {' '.join(args)}: here {a.returncode}, git {b.returncode}")
        print("HERE", said, "\nGIT", b.stderr.decode(), b.stdout.decode())
        for k in sorted(set(x) | set(y)):
            if x.get(k) != y.get(k):
                p, q = (x.get(k) or "").splitlines(), (y.get(k) or "").splitlines()
                print(f"--- {k}: - is git's, + is here")
                print("\n".join(["-" + l for l in q if l not in p] + ["+" + l for l in p if l not in q])[:1500] or "order")
        sys.exit(f"left in {top}")
    counts[kinds] = counts.get(kinds, 0) + 1
    if kinds == "refused":
        for k in ("ORIG_HEAD", "logs/HEAD"):
            if os.path.exists(os.path.join(theirs, ".git", k)):
                shutil.copy(os.path.join(theirs, ".git", k), os.path.join(mine, ".git", k))
    if left or git(mine, "ls-files", "-u"):
        # git goes on for both: the one is made as the other is
        for d in (mine, theirs):
            run(d, "git", "merge", "--abort", ok=False), run(d, "git", "rebase", "--abort", ok=False)
        shutil.rmtree(mine)
        shutil.copytree(theirs, mine, symlinks=True)
        both("status")
        both("checkout", "-q", "-f", "main", ok=False)
        if rng.random() < 0.7:
            both("reset", "-q", "--hard", "origin/main")
    elif kinds == "refused" and rng.random() < 0.6:
        both("checkout", "-q", "-f", "main", ok=False)
        both("reset", "-q", "--hard")
        both("clean", "-qfd")
shutil.rmtree(top)
print(f"seed {seed} ({kind}): {rounds} pulls the same:", ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
