#!/usr/bin/env python3
"""Clones made-up repositories with limen-git-remote and with git, and holds
what they leave against each other:

    python3 dev/clones.py LIMEN_GIT_REMOTE [SEED [ROUNDS]]

After each their refs, settings, the history of refs, the index, the files and
`git fsck` have to be the same.
"""
import os, random, re, shutil, subprocess, sys, tempfile

tool = os.path.abspath(sys.argv[1])
seed = int(sys.argv[2]) if len(sys.argv) > 2 else 1
rounds = int(sys.argv[3]) if len(sys.argv) > 3 else 20
rng = random.Random(seed)
top = os.path.realpath(tempfile.mkdtemp(prefix="clones"))
env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
env.update(HOME=top, GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="Ann", GIT_AUTHOR_EMAIL="ann@example.com", GIT_COMMITTER_NAME="Ann", GIT_COMMITTER_EMAIL="ann@example.com", LC_ALL="C", GIT_AUTHOR_DATE="1700000000 +0000", GIT_COMMITTER_DATE="1700000000 +0000")
with open(os.path.join(top, "ssh"), "w") as f:
    f.write('#!/bin/sh\nwhile [ $# -gt 0 ]; do case "$1" in -o|-p) shift 2;; *) break;; esac; done\n[ "$1" = ann@host ] || exit 9\nexec sh -c "$2"\n')
os.chmod(os.path.join(top, "ssh"), 0o755)
env["GIT_SSH_COMMAND"] = os.path.join(top, "ssh")


def run(cwd, *cmd, ok=True):
    r = subprocess.run(cmd, cwd=cwd, env=dict(env, PWD=cwd), capture_output=True)
    if ok and r.returncode:
        sys.exit(f"{cmd} in {cwd}: {r.stderr.decode()}\nleft in {top}")
    return r


def git(cwd, *a, **k):
    return run(cwd, "git", *a, **k).stdout.decode("utf-8", "surrogateescape")


# what git does since some version after 2.43, seen with 2.54
new = tuple(map(int, re.findall(r"\d+", git(top, "version"))[:2])) >= (2, 44)


def make(d):
    """A repository with a random past."""
    kind = rng.choice(["sha1", "sha1", "sha256"])
    first = rng.choice(["main", "master", "trunk", "a/b"])
    git(top, "init", "-q", f"--object-format={kind}", "-b", first, d)
    if rng.random() < 0.1:
        return kind, [first], []
    heads, tags = [first], []
    names = ["a", "b.txt", "x/y", "x/z/é", "deep/er/file", "run.sh", "sp ace"]
    for n in range(rng.randint(1, 12)):
        for name in rng.sample(names, rng.randint(1, 4)):
            p = os.path.join(d, name)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w") as f:
                f.write("".join(f"{rng.randint(0, 99)}\n" for _ in range(rng.randint(0, 300))))
            os.chmod(p, 0o755 if name == "run.sh" else 0o644)
        if rng.random() < 0.2 and not os.path.lexists(os.path.join(d, "link")):
            os.symlink(rng.choice(["a", "nowhere", "x"]), os.path.join(d, "link"))
        if rng.random() < 0.1:
            with open(os.path.join(d, ".gitattributes"), "w") as f:
                f.write("*.txt text eol=crlf\na ident\n")
        git(d, "add", "-A")
        git(d, "commit", "-q", "--allow-empty", "-m", f"change {n}")
        if rng.random() < 0.3:
            b = rng.choice(["one", "two", "far/off", "far/away"]) + str(n)
            git(d, "switch", "-q", "-c", b)
            heads.append(b)
        elif len(heads) > 1 and rng.random() < 0.3:
            git(d, "switch", "-q", rng.choice(heads))
        if len(heads) > 1 and rng.random() < 0.2:
            git(d, "merge", "-q", "-X", "ours", "--no-edit", rng.choice(heads), ok=False)
            git(d, "reset", "-q", "--hard")
        if rng.random() < 0.3:
            t = f"v{n}"
            git(d, "tag", *rng.choice([[], ["-a", "-m", "a tag"]]), t)
            tags.append(t)
    git(d, "update-ref", "refs/pull/1/head", "HEAD")
    if rng.random() < 0.3:
        git(d, "pack-refs", "--all")
    if rng.random() < 0.15:
        git(d, "switch", "-q", "--detach", rng.choice(["HEAD", "HEAD~1"]), ok=False)
    elif rng.random() < 0.1:
        git(d, "symbolic-ref", "HEAD", "refs/heads/gone")
    else:
        git(d, "switch", "-q", rng.choice(heads))
    return kind, heads, tags


def state(d):
    if not os.path.exists(os.path.join(d, ".git")) and not os.path.exists(os.path.join(d, "HEAD")):
        return {"names": " ".join(os.listdir(d))}
    where = os.path.join(d, ".git") if os.path.isdir(os.path.join(d, ".git")) else d
    out = {"refs": git(d, "for-each-ref", "--format=%(refname) %(objectname) %(symref)"), "head": open(where + "/HEAD").read()}
    # the order of settings is of no matter, but for those of one name
    out["config"] = "\n".join(sorted(git(d, "config", "--local", "--list").splitlines()))
    out["fsck"] = str(run(d, "git", "fsck", "--no-dangling", ok=False).returncode)
    out["shallow"] = "\n".join(sorted(open(where + "/shallow").read().split())) if os.path.exists(where + "/shallow") else ""
    out["objects"] = "\n".join(sorted(git(d, "rev-list", "--all", "--objects").splitlines()))
    if where != d:
        out["status"] = git(d, "status", "--porcelain=v2", "--branch")
        out["index"] = git(d, "ls-files", "-s")
    for at, _, names in os.walk(where + "/logs"):
        for n in names:
            out[os.path.relpath(os.path.join(at, n), where)] = open(os.path.join(at, n)).read()
    for at, _, names in os.walk(d):
        if "/.git" not in at and where != d:
            for n in names:
                p = os.path.join(at, n)
                out["file " + os.path.relpath(p, d)] = os.readlink(p) if os.path.islink(p) else f"{os.stat(p).st_mode} {open(p, 'rb').read()}"
    return out


def held(d):
    """All that is in a folder of clones, whatever that folder is called."""
    out = {"names": "\n".join(sorted(os.listdir(d)))}
    for m in sorted(os.listdir(d)):
        for k, v in state(os.path.join(d, "some/where") if m == "some" else os.path.join(d, m)).items():
            out[f"{m}: {k}"] = v.replace(d + "/", "HERE/")
    return out


counts = {}
for n in range(rounds):
    up = os.path.join(top, f"up{n}.git" if rng.random() < 0.5 else f"up{n}")
    kind, heads, tags = make(up)
    here, there = os.path.join(top, f"h{n}"), os.path.join(top, f"t{n}")
    os.mkdir(here), os.mkdir(there)
    url = rng.choice(["../" + os.path.basename(up), up, "file://" + up, "file://" + up, "ann@host:" + up, "ssh://ann@host" + up])
    # git copies all there is in a folder on the same disk, asked for or not
    args = ["--no-local"] if "://" not in url and "@" not in url else []
    more = []
    if rng.random() < 0.3:
        more += rng.choice([["-b"], ["--branch"]]) + [rng.choice(heads + tags + tags + ["none"] * (rng.random() < 0.2))]
    if rng.random() < 0.25:
        more += [rng.choice(["--single-branch", "--no-single-branch"])]
    if rng.random() < 0.25:
        more += [f"--depth={rng.randint(1, 4)}"]
    if rng.random() < 0.2 and not set(more) & set(tags):
        # with both, git finds the tag only at times, and a newer one brings
        # tags all the same
        if not new or not {"-b", "--branch"} & set(more):
            more += ["--no-tags"]
    if rng.random() < 0.15:
        more += ["--bare"]
    elif rng.random() < 0.15:
        more += ["-o", "up"]
    if rng.random() < 0.1:
        more += ["--no-checkout"]
    if rng.random() < 0.2:
        with open(os.path.join(top, ".gitconfig"), "w") as f:
            # the older way of asking does not say what a HEAD with no commit is on
            old = [] if run(up, "git", "rev-parse", "-q", "--verify", "HEAD", ok=False).returncode else ["[protocol]\n\tversion = 0\n"]
            f.write(rng.choice(old + ["[init]\n\tdefaultBranch = trunk\n", "[clone]\n\tdefaultRemoteName = far\n", "[branch]\n\tautoSetupRebase = always\n"]))
    elif os.path.exists(os.path.join(top, ".gitconfig")):
        os.remove(os.path.join(top, ".gitconfig"))
    to = rng.choice([[], ["made"], ["some/where"], ["empty"], ["full"]]) if rng.random() < 0.5 else []
    for d in (here, there):
        if to == ["empty"] or to == ["full"]:
            os.mkdir(os.path.join(d, to[0]))
        if to == ["full"]:
            open(os.path.join(d, "full/x"), "w").close()
    a, b = run(here, tool, "clone", *more, url, *to, ok=False), run(there, "git", "clone", *args, *more, url, *to, ok=False)
    what = f"clone {' '.join(more + [url] + to)}"
    # git leaves the folder that its own was to be in
    for d in (here, there):
        if os.path.isdir(d + "/some") and not os.listdir(d + "/some"):
            os.rmdir(d + "/some")
    x, y = held(here), held(there)
    if new and {"-b", "--branch"} & set(more) and ("--single-branch" in more or any(a.startswith("--depth") for a in more) and "--no-single-branch" not in more):
        # a newer git does not ask what branch the remote is on then
        for z in (x, y):
            for k in list(z):
                if re.search(r"logs/refs/remotes/\w+/HEAD$", k):
                    del z[k]
                elif k.endswith(": refs"):
                    z[k] = re.sub(r"(?m)^refs/remotes/\w+/HEAD .*\n", "", z[k])
    if (a.returncode != 0) != (b.returncode != 0) or x != y:
        print(f"seed {seed}, round {n} ({kind}): {what}: here {a.returncode}, git {b.returncode}")
        print("HERE", a.stderr.decode(), "\nGIT", b.stderr.decode())
        for k in sorted(set(x) | set(y)):
            if x.get(k) != y.get(k):
                p, q = str(x.get(k)).splitlines(), str(y.get(k)).splitlines()
                print(f"--- {k}: - is git's, + is here")
                print("\n".join(["-" + l for l in q if l not in p] + ["+" + l for l in p if l not in q])[:3000] or "order")
        sys.exit(f"left in {top}")
    counts["done" if a.returncode == 0 else "refused"] = counts.get("done" if a.returncode == 0 else "refused", 0) + 1
    for d in (here, there):
        shutil.rmtree(d)
shutil.rmtree(top)
print(f"seed {seed}: {rounds} clones the same:", ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
