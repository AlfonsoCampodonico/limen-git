#!/usr/bin/env python3
"""Fetches with limen-git-remote and with git, and holds what they leave
against each other:

    python3 dev/remotes.py LIMEN_GIT_REMOTE [SEED [ROUNDS]]

Two repositories with the same remotes are taken through the same random
changes on the other side. After each command their refs, the history of
these, FETCH_HEAD, what was said and `git fsck` have to be the same. SSH=1 goes
over a made-up ssh.
"""
import os, random, re, shutil, subprocess, sys, tempfile

tool = os.path.abspath(sys.argv[1])
seed = int(sys.argv[2]) if len(sys.argv) > 2 else 1
rounds = int(sys.argv[3]) if len(sys.argv) > 3 else 30
rng = random.Random(seed)
top = os.path.realpath(tempfile.mkdtemp(prefix="remotes"))
up, mine, theirs = (os.path.join(top, d) for d in ("up.git", "mine", "theirs"))
clock = 1700000000
env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
env.update(HOME=top, GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="Ann", GIT_AUTHOR_EMAIL="ann@example.com", GIT_COMMITTER_NAME="Ann", GIT_COMMITTER_EMAIL="ann@example.com", LC_ALL="C")
kind = rng.choice(["sha1", "sha1", "sha256"])
if os.environ.get("SSH"):
    # runs what it is told to, as a shell on the other side does
    with open(os.path.join(top, "ssh"), "w") as f:
        f.write('#!/bin/sh\nwhile [ $# -gt 0 ]; do case "$1" in -o|-p) shift 2;; *) break;; esac; done\n[ "$1" = ann@host ] || exit 9\ncd "$(dirname "$PWD")" && exec sh -c "$2"\n')
    os.chmod(os.path.join(top, "ssh"), 0o755)
    env["GIT_SSH_COMMAND"] = os.path.join(top, "ssh")


def run(cwd, *cmd, ok=True, text=None):
    e = dict(env, GIT_AUTHOR_DATE=f"{clock} +0000", GIT_COMMITTER_DATE=f"{clock} +0000", PWD=cwd)
    r = subprocess.run(cmd, cwd=cwd, env=e, capture_output=True, input=text)
    if ok and r.returncode:
        sys.exit(f"{cmd} in {cwd}: {r.stderr.decode()}\nleft in {top}")
    return r


def git(cwd, *a, **k):
    return run(cwd, "git", *a, **k).stdout.decode().strip()


def both(*a, **k):
    for d in (mine, theirs):
        git(d, *a, **k)


def refs(d, under="refs/heads/"):
    return git(d, "for-each-ref", "--format=%(refname)", under).splitlines()


def commit(d, *parents, big=False):
    """A commit on some others, without touching a worktree."""
    global clock
    clock += rng.choice([1, 60, 3600])
    old = parents[0] if parents else None
    files = git(d, "ls-tree", "-r", old).splitlines() if old else []
    for _ in range(rng.randint(1, 60 if big else 4)):
        name = rng.choice(["a", "b", "c d", "x/y", "x/z/é", "deep/er/file"]) + str(rng.randint(0, 90 if big else 9))
        text = "\n".join(str(rng.randint(0, 9)) * rng.randint(1, 40) for _ in range(rng.randint(0, 200)))
        blob = run(d, "git", "hash-object", "-w", "--stdin", text=text.encode()).stdout.decode().strip()
        files = [f for f in files if f.split("\t")[1].strip('"') != name] + [f"100644 blob {blob}\t{name}"]
    index = os.path.join(top, "index")
    if os.path.exists(index):
        os.remove(index)
    env["GIT_INDEX_FILE"] = index
    run(d, "git", "-c", "core.quotepath=false", "update-index", "--add", "--index-info", text=("\n".join(files) + "\n").encode())
    tree = git(d, "write-tree")
    del env["GIT_INDEX_FILE"]
    return git(d, "commit-tree", tree, *sum((["-p", p] for p in parents), []), "-m", f"change {clock}")


def upstream():
    """Something happens on the other side."""
    global clock
    for _ in range(rng.randint(0, 5)):
        heads = refs(up)
        what = rng.choice(["commit", "commit", "commit", "many", "branch", "merge", "tag", "tag", "retag", "back", "delete", "untag", "other"])
        at = rng.choice(heads)
        if what == "commit":
            git(up, "update-ref", at, commit(up, at))
        elif what == "many":
            c = at
            for _ in range(rng.choice([5, 40])):
                c = commit(up, c, big=rng.random() < 0.2)
            git(up, "update-ref", at, c)
        elif what == "branch":
            git(up, "update-ref", "refs/heads/" + rng.choice(["one", "two", "far/away", "far/off", "a-very-long-name-for-a-branch"]) + str(rng.randint(0, 3)), at)
        elif what == "merge" and len(heads) > 1:
            git(up, "update-ref", at, commit(up, at, rng.choice([h for h in heads if h != at])))
        elif what in ("tag", "retag"):
            name = rng.choice(["v1", "v2", "v3", "old/v1", "v4", "v5"]) + (f".{rng.randint(0, 9)}" if what == "tag" else "")
            back = rng.choice(["", "", "~1"])
            if back and run(up, "git", "rev-parse", "-q", "--verify", at + back, ok=False).returncode:
                back = ""
            clock += 1
            git(up, "tag", "-f", *rng.choice([[], ["-a", "-m", "a tag"]]), name, at + back)
        elif what == "back":
            c = run(up, "git", "rev-parse", "-q", "--verify", at + "~2", ok=False)
            if c.returncode == 0:
                git(up, "update-ref", at, rng.choice([c.stdout.decode().strip(), commit(up, c.stdout.decode().strip())]))
        elif what == "delete" and len(heads) > 1 and at != "refs/heads/main":
            git(up, "update-ref", "-d", at)
        elif what == "untag" and refs(up, "refs/tags/"):
            git(up, "update-ref", "-d", rng.choice(refs(up, "refs/tags/")))
        elif what == "other":
            git(up, "update-ref", f"refs/pull/{rng.randint(1, 5)}/head", commit(up, at))


def state(d):
    out = {"refs": git(d, "for-each-ref"), "head": git(d, "symbolic-ref", "-q", "HEAD", ok=False), "fsck": git(d, "fsck", "--no-dangling", "--no-reflogs")}
    p = os.path.join(d, ".git/FETCH_HEAD")
    out["FETCH_HEAD"] = open(p).read() if os.path.exists(p) else ""
    for at, _, names in os.walk(os.path.join(d, ".git/logs")):
        for n in names:
            p = os.path.join(at, n)
            out[os.path.relpath(p, d)] = open(p).read()
    return out


version = tuple(map(int, re.findall(r"\d+", git(top, "version"))[:2]))
new = version >= (2, 50)


def held(what, a, b):
    x, y = state(mine), state(theirs)
    said = [r.stderr.decode().replace(d, "HERE") for r, d in ((a, mine), (b, theirs))]
    said = ["\n".join(l for l in s.splitlines() if re.match(r"From | [-+*t! ] |   ", l) or l.startswith("To ")) for s in said]
    # git 2.56 leaves out the room between columns at times
    said = [re.sub(" +", " ", s) for s in said] if new else said
    if (a.returncode != 0) != (b.returncode != 0) or x != y or said[0] != said[1]:
        print(f"seed {seed} ({kind}): {what}: here {a.returncode}, git {b.returncode}")
        print("HERE", a.stderr.decode(), "\nGIT", b.stderr.decode())
        for k in sorted(set(x) | set(y)):
            if x.get(k) != y.get(k):
                m, n = (x.get(k) or "").splitlines(), (y.get(k) or "").splitlines()
                print(f"--- {k}: - is git's, + is here")
                print("\n".join(["-" + l for l in n if l not in m] + ["+" + l for l in m if l not in n]) or "order")
        sys.exit(f"left in {top}")


git(top, "init", "-q", "--bare", f"--object-format={kind}", "-b", "main", up)
git(up, "update-ref", "refs/heads/main", commit(up))
git(up, "config", "uploadpack.allowAnySHA1InWant", "true")
for d in (mine, theirs):
    git(top, "clone", "-q", up, d)
    git(d, "config", "gc.auto", "0")
    git(d, "remote", "add", "other", "../up.git")
    if os.environ.get("SSH"):
        git(d, "remote", "set-url", "origin", "ann@host:up.git")
if rng.random() < 0.3:
    both("config", "remote.origin.tagOpt", rng.choice(["--tags", "--no-tags"]))
if rng.random() < 0.3:
    both("config", "fetch.prune", "true")
if rng.random() < 0.3:
    both("config", "fetch.unpackLimit", rng.choice(["1", "10"]))
if rng.random() < 0.3:
    both("config", "protocol.version", "0")
if version < (2, 50):
    # git has kept what branch a remote is on in this way since then
    for name in ("origin", "other"):
        both("config", f"remote.{name}.followRemoteHEAD", "never")
elif rng.random() < 0.3:
    both("config", "remote.other.followRemoteHEAD", rng.choice(["never", "always"]))

counts = {}
for n in range(rounds):
    upstream()
    clock += 10
    if rng.random() < 0.3:
        c = commit(mine, rng.choice(refs(mine)))
        for d in (theirs,):
            pack = run(mine, "git", "pack-objects", "--stdout", "--revs", "--all", text=(c + "\n").encode()).stdout
            run(d, "git", "unpack-objects", "-q", text=pack)
        both("update-ref", rng.choice(["refs/heads/mine", "refs/heads/more"]), c)
    if rng.random() < 0.2:
        both("pack-refs", "--all")
    args = []
    if rng.random() < 0.2:
        args.append(rng.choice(["--prune", "--no-prune"]))
    if rng.random() < 0.15:
        args.append(rng.choice(["--tags", "--no-tags"]))
    if rng.random() < 0.1:
        args.append("--force")
    if rng.random() < 0.5:
        args.append(rng.choice(["origin", "origin", "other", "../up.git", "file://" + up]))
        if rng.random() < 0.5:
            heads = [h[11:] for h in refs(up)] + ["main"]
            some = [rng.choice(heads), "refs/heads/" + rng.choice(heads), rng.choice(heads) + ":" + rng.choice(["got", "refs/remotes/x/y", "mine", "main"]), "+" + rng.choice(heads) + ":forced", "+refs/pull/*/head:refs/pull/*", "refs/heads/*:refs/copy/*", "HEAD", "none", git(up, "rev-parse", "main~0")]
            args += rng.sample(some, rng.choice([1, 1, 2]))
    a, b = run(mine, tool, "fetch", *args, ok=False), run(theirs, "git", "fetch", *args, ok=False)
    held(f"round {n}: fetch {' '.join(args)}", a, b)
    counts["done" if a.returncode == 0 else "refused"] = counts.get("done" if a.returncode == 0 else "refused", 0) + 1
shutil.rmtree(top)
print(f"seed {seed} ({kind}): {rounds} fetches the same:", ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
