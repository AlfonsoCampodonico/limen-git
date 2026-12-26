#!/usr/bin/env python3
"""Pushes with limen-git-remote and with git, and holds what they leave
against each other:

    python3 dev/pushes.py LIMEN_GIT_REMOTE [SEED [ROUNDS]]

A repository and its remote go through random changes on both sides. Each push
is done twice, from the same state: by git in a copy, and by limen-git-remote.
The refs of both, their history, the settings, what was said and `git fsck`
have to be the same after it. SSH=1 goes over a made-up ssh.
"""
import os, random, re, shutil, subprocess, sys, tempfile

tool = os.path.abspath(sys.argv[1])
seed = int(sys.argv[2]) if len(sys.argv) > 2 else 1
rounds = int(sys.argv[3]) if len(sys.argv) > 3 else 30
rng = random.Random(seed)
top = os.path.realpath(tempfile.mkdtemp(prefix="pushes"))
here, there = os.path.join(top, "here"), os.path.join(top, "there")
clock = 1700000000
env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
env.update(HOME=top, GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="Ann", GIT_AUTHOR_EMAIL="ann@example.com", GIT_COMMITTER_NAME="Ann", GIT_COMMITTER_EMAIL="ann@example.com", LC_ALL="C")
kind = rng.choice(["sha1", "sha1", "sha256"])
ssh = os.environ.get("SSH")
os.mkdir(here)
if ssh:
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


def refs(d, under="refs/heads/"):
    return git(d, "for-each-ref", "--format=%(refname)", under).splitlines()


def commit(d, *parents, big=False):
    """A commit on some others, without touching a worktree."""
    global clock
    clock += rng.choice([-50, 1, 60, 3600])
    old = parents[0] if parents else None
    files = git(d, "ls-tree", "-r", old).splitlines() if old else []
    for _ in range(rng.randint(1, 60 if big else 4)):
        name = rng.choice(["a", "b", "c d", "x/y", "x/z/w", "deep/er/file"]) + str(rng.randint(0, 90 if big else 9))
        lines = [str(rng.randint(0, 9)) * rng.randint(1, 40) for _ in range(rng.randint(0, 200))]
        was = [f for f in files if f.split("\t")[1] == name]
        if was and rng.random() < 0.8:
            lines = run(d, "git", "cat-file", "blob", was[0].split()[2]).stdout.decode().split("\n")
            for _ in range(rng.randint(1, 5)):
                lines.insert(rng.randint(0, len(lines)), str(rng.randint(0, 99)) * rng.randint(1, 30))
        blob = run(d, "git", "hash-object", "-w", "--stdin", text="\n".join(lines).encode()).stdout.decode().strip()
        files = [f for f in files if f not in was]
        if not was or rng.random() < 0.9:
            files.append(f"100644 blob {blob}\t{name}")
    index = os.path.join(top, "index")
    if os.path.exists(index):
        os.remove(index)
    env["GIT_INDEX_FILE"] = index
    run(d, "git", "update-index", "--add", "--index-info", text=("\n".join(files) + "\n").encode())
    tree = git(d, "write-tree")
    del env["GIT_INDEX_FILE"]
    return git(d, "commit-tree", tree, *sum((["-p", p] for p in parents), []), "-m", f"change {clock}")


def changes(d, names):
    """Something happens on one side."""
    global clock
    for _ in range(rng.randint(0, 4)):
        heads = refs(d)
        what = rng.choice(["commit", "commit", "commit", "many", "branch", "merge", "tag", "tag", "retag", "back", "delete", "undo", "tree"])
        at = rng.choice(heads)
        if what == "commit":
            git(d, "update-ref", at, commit(d, at))
        elif what == "many":
            c = at
            for _ in range(rng.choice([5, 30])):
                c = commit(d, c, big=rng.random() < 0.2)
            git(d, "update-ref", at, c)
        elif what == "branch":
            git(d, "update-ref", "refs/heads/" + rng.choice(names) + str(rng.randint(0, 3)), at)
        elif what == "merge" and len(heads) > 1:
            git(d, "update-ref", at, commit(d, at, rng.choice([h for h in heads if h != at])))
        elif what in ("tag", "retag"):
            clock += 1
            git(d, "tag", "-f", *rng.choice([[], ["-a", "-m", "a tag"]]), rng.choice(["v1", "v2", "old/v1"]) + (f".{rng.randint(0, 9)}" if what == "tag" else ""), at)
        elif what == "tree":
            git(d, "tag", "-f", "t" + str(rng.randint(0, 3)), rng.choice(git(d, "rev-list", "--objects", at).splitlines()).split()[0])
        elif what in ("back", "undo"):
            c = run(d, "git", "rev-parse", "-q", "--verify", at + "~2", ok=False)
            if c.returncode == 0 and what == "back":
                git(d, "update-ref", at, c.stdout.decode().strip())
            elif c.returncode == 0:
                clock += 5
                git(d, "update-ref", at, git(d, "commit-tree", c.stdout.decode().strip() + "^{tree}", "-p", at, "-m", "undone"))
        elif what == "delete" and len(heads) > 1 and at != "refs/heads/main":
            git(d, "update-ref", "-d", at)


def state(top):
    out = {}
    for name in ("mine", "up.git"):
        d = os.path.join(top, name)
        out[name + " refs"] = git(d, "for-each-ref")
        out[name + " fsck"] = git(d, "fsck", "--no-dangling", "--no-reflogs")
        out[name + " settings"] = "\n".join(sorted(git(d, "config", "--local", "--list").splitlines()))
        for at, _, names in os.walk(os.path.join(d, ".git/logs")):
            for n in names:
                p = os.path.join(at, n)
                out[os.path.relpath(p, d)] = open(p).read()
    p = os.path.join(top, "mine/hooked")
    out["hook"] = "\n".join(sorted(open(p).read().splitlines())) if os.path.exists(p) else ""
    return out


mine, up = os.path.join(here, "mine"), os.path.join(here, "up.git")
git(here, "init", "-q", "--bare", f"--object-format={kind}", "-b", "main", up)
git(up, "update-ref", "refs/heads/main", commit(up))
git(here, "clone", "-q", up, mine)
git(mine, "remote", "set-url", "origin", "ann@host:up.git" if ssh else "../up.git")
git(mine, "remote", "add", "other", "../up.git")
for d in (mine, up):
    git(d, "config", "gc.auto", "0")
    git(d, "config", "maintenance.auto", "false")
if rng.random() < 0.3:
    git(up, "config", "receive.denyNonFastForwards", "true")
if rng.random() < 0.3:
    git(up, "config", "receive.unpackLimit", "1")
if rng.random() < 0.7:
    git(mine, "config", "push.default", rng.choice(["simple", "current", "current", "upstream", "matching"] * 3 + ["nothing"]))
if rng.random() < 0.2:
    git(mine, "config", "push.autoSetupRemote", "true")
if rng.random() < 0.2:
    git(mine, "config", "push.followTags", "true")
if rng.random() < 0.2:
    git(mine, "config", "remote.pushDefault", "other")
if rng.random() < 0.5:
    p = os.path.join(mine, ".git/hooks/pre-push")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f:
        f.write('#!/bin/sh\necho "$1" >> hooked; cat >> hooked; ! grep -q "refs/heads/one1 " hooked\n')
    os.chmod(p, 0o755)

# git takes an address for the remote that has it since 2.56
new = tuple(map(int, re.findall(r"\d+", git(top, "version"))[:2])) >= (2, 56)
address = "../up.git" if not ssh else "ann@host:up.git" if new else "ann@host:./up.git"

names = ["one", "two", "far/away", "far/off", "a-very-long-name-for-a-branch"]
counts = {}
for n in range(rounds):
    changes(mine, names)
    if rng.random() < 0.4:
        changes(up, names)
    if rng.random() < 0.3:
        git(mine, "fetch", "-q", "origin", ok=False)
    if rng.random() < 0.15:
        git(mine, "repack", "-q", "-a", "-d")
    if rng.random() < 0.1:
        git(mine, "pack-refs", "--all")
    if rng.random() < 0.3:
        git(mine, "symbolic-ref", "HEAD", rng.choice(refs(mine)))
    hooked = os.path.join(mine, "hooked")
    if os.path.exists(hooked):
        os.remove(hooked)
    clock += 10
    args = []
    for some, how in ((["-u"], 0.2), (["--force"], 0.15), (["--force-with-lease"], 0.15), (["--tags"], 0.1), (["--follow-tags"], 0.1), (["--no-verify"], 0.1), (["--dry-run"], 0.05)):
        if rng.random() < how:
            args += some
    if rng.random() < 0.8:
        args.append(rng.choice(["origin", "origin", "origin", "other", address]))
        short = [h[11:] for h in refs(mine)]
        far = [h[11:] for h in refs(up)]
        pick = rng.random()
        if pick < 0.15:
            args.append("--all")
        elif pick < 0.3:
            args += ["--delete"] + rng.sample(far + refs(up, "refs/tags/") + ["none"], 1)
        elif pick < 0.85:
            some = [rng.choice(short), rng.choice(short), "refs/heads/" + rng.choice(short), "HEAD", "HEAD:" + rng.choice(far), "HEAD:new", "main:refs/heads/new/er", "+" + rng.choice(short), rng.choice(short) + ":" + rng.choice(far), ":" + rng.choice(far), "main~0:refs/heads/by-id", "refs/heads/*:refs/copy/*", ":", "none", "main:refs/tags/as-tag"] + refs(mine, "refs/tags/")[:3]
            args += rng.sample(some, rng.choice([1, 1, 2]))
            if rng.random() < 0.1:
                b = rng.choice(far)
                args.insert(0, f"--force-with-lease={b}:" + rng.choice(["", git(up, "rev-parse", b)]))
    if os.path.exists(there):
        shutil.rmtree(there)
    shutil.copytree(here, there, symlinks=True)
    b = run(os.path.join(there, "mine"), "git", "push", *args, ok=False)
    a = run(mine, tool, "push", *args, ok=False)
    x, y = state(here), state(there)
    said = ["\n".join(l for l in r.stderr.decode().splitlines() if re.match(r" [-+*!] | {3}[0-9a-f]|To \S+$|Everything", l)) for r in (a, b)]
    if (a.returncode != 0) != (b.returncode != 0) or x != y or said[0] != said[1]:
        print(f"seed {seed} ({kind}): round {n}: push {' '.join(args)}: here {a.returncode}, git {b.returncode}")
        print("HERE", a.stderr.decode(), "\nGIT", b.stderr.decode())
        for k in sorted(set(x) | set(y)):
            if x.get(k) != y.get(k):
                p, q = (x.get(k) or "").splitlines(), (y.get(k) or "").splitlines()
                print(f"--- {k}: - is git's, + is here")
                print("\n".join(["-" + l for l in q if l not in p] + ["+" + l for l in p if l not in q]) or "order")
        sys.exit(f"left in {top}")
    how = "done" if a.returncode == 0 else "refused"
    counts[how] = counts.get(how, 0) + 1
shutil.rmtree(top)
print(f"seed {seed} ({kind}): {rounds} pushes the same:", ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
