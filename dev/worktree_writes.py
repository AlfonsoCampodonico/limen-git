#!/usr/bin/env python3
"""Have limen-git and git make and remove the same worktrees, and compare.

    python3 dev/worktree_writes.py LIMEN_GIT [sha256]

Two equal repositories in a new temporary folder get the same commands, with
git in one and limen-git in the other. After each, git tells of both what
worktrees there are and in what state, and the files are compared.
"""
import os, shutil, stat, subprocess, sys, tempfile

tool = os.path.abspath(sys.argv[1])
kind = sys.argv[2] if len(sys.argv) > 2 else "sha1"
top = os.path.realpath(tempfile.mkdtemp(prefix="trees"))
home = os.path.join(top, "home")
os.mkdir(home)
with open(os.path.join(home, ".gitconfig"), "w") as f:
    f.write("[user]\n\tname = Ann\n\temail = ann@example.com\n[gc]\n\tauto = 0\n[maintenance]\n\tauto = false\n[init]\n\tdefaultBranch = main\n[protocol \"file\"]\n\tallow = always\n")
env = {"PATH": os.environ["PATH"], "HOME": home, "GIT_CONFIG_NOSYSTEM": "1", "TZ": "UTC", "LC_ALL": "C", "GIT_AUTHOR_DATE": "1700000000 +0000", "GIT_COMMITTER_DATE": "1700000000 +0000"}
bad = 0


def run(where, *a, ok=True):
    r = subprocess.run(a, cwd=where, env=env, capture_output=True)
    if ok and r.returncode:
        sys.exit(f"{a} in {where}: {r.stderr.decode()}")
    return r


def sh(where, text):
    return run(where, "sh", "-ec", text)


setup = """
git init -q --object-format=KIND lib; cd lib; echo l > l; git add .; git commit -qm lib; cd ..
git init -q --object-format=KIND main; cd main
mkdir -p src/deep a-b; seq 1 2000 > lines; echo x > src/deep/x; echo a > a; echo b > a-b/b; : > empty
printf '#!/bin/sh\\n' > src/run.sh; chmod +x src/run.sh; ln -s ../lines src/link; ln -s /nowhere away
for i in $(seq 1 300); do echo $i > src/deep/f$i; done
echo '*.log' > .gitignore; echo e > 'src/with space'; echo f > 'src/\u00e9'
git add -A; git commit -qm 'First'
git submodule add -q ../lib mods/lib; git commit -qm 'A submodule'
git branch side; git branch feature/long HEAD~1; git tag old HEAD~1; echo y > y; git add y; git commit -qm 'Third'
git pack-refs --all; git gc -q; git branch loose; git branch busy
""".replace("KIND", kind)

both = [os.path.join(top, "mine"), os.path.join(top, "theirs")]
for d in both:
    os.mkdir(d)
    sh(d, setup)


def files(root):
    out = {}
    for d, ds, fs in os.walk(root):
        for n in ds + fs:
            p = os.path.join(d, n)
            rel = os.path.relpath(p, root)
            s = os.lstat(p)
            if stat.S_ISLNK(s.st_mode):
                out[rel] = "link " + os.readlink(p)
            elif stat.S_ISDIR(s.st_mode):
                out[rel] = "folder"
            else:
                with open(p, "rb") as f:
                    out[rel] = (oct(s.st_mode), f.read().replace(root.encode(), b"ROOT"))
        ds[:] = [x for x in ds if x != "main" and x != "lib" or d != root]
    return out


def state(root):
    main = os.path.join(root, "main")
    plain = lambda b: b.replace(root.encode(), b"ROOT")
    out = {"files": files(root)}
    trees = run(main, "git", "worktree", "list", "--porcelain").stdout
    out["list"] = plain(trees)
    out["would forget"] = plain(run(main, "git", "worktree", "prune", "-n", "-v").stdout)
    out["branches"] = run(main, "git", "for-each-ref").stdout
    out["check"] = run(main, "git", "fsck", "--strict", "--no-dangling").stdout
    for l in trees.decode().splitlines():
        if l.startswith("worktree ") and os.path.isdir(l[9:]):
            at = l[9:]
            out["status " + at[len(root):]] = run(at, "git", "status", "--porcelain", "--untracked-files=all").stdout
            out["index " + at[len(root):]] = run(at, "git", "ls-files", "-s").stdout
    folder = os.path.join(main, ".git/worktrees")
    # git keeps where HEAD was as well
    out["kept"] = sorted((n, sorted(set(os.listdir(os.path.join(folder, n))) - {"ORIG_HEAD", "refs"})) for n in os.listdir(folder)) if os.path.isdir(folder) else None
    return out


def every(text):
    for d in both:
        sh(d, text)


def step(*c, sub="main", then=None):
    global bad
    a, b = run(os.path.join(both[0], sub), tool, "worktree", *c, ok=False), run(os.path.join(both[1], sub), "git", "worktree", *c, ok=False)
    if then:
        every(then)
    x, y = state(both[0]), state(both[1])
    wrong = [k for k in {**x, **y} if x.get(k) != y.get(k)]
    if (a.returncode == 0) != (b.returncode == 0) or wrong:
        bad += 1
        print("DIFFERENT", *c, "in", sub, "\n  here:", a.returncode, a.stderr.decode().strip(), "\n  git: ", b.returncode, b.stderr.decode().strip())
        for k in wrong:
            p, q = x.get(k), y.get(k)
            if isinstance(p, dict):
                p, q = ({n: v for n, v in m.items() if o.get(n) != v} for m, o in ((p, q), (q, p)))
            print("---", k, "\n  here:", str(p)[:700], "\n  git: ", str(q)[:700])
        sys.exit(1)
    print("same     ", *c, "" if sub == "main" else f"in {sub}", "" if a.returncode == 0 else f"(refused: {a.stderr.decode().strip()})")


step("add", "../side")
step("add", "../again", "side")
step("add", "../new")
step("add", "-b", "made", "../deep/er/made", "old")
step("add", "../loose-one", "HEAD~1")
step("add", "--detach", "../d1", "loose")
step("add", "../d/new", "loose")
step("add", "../feature", "feature/long")
step("add", "inner", "busy", sub="side")
step("add", "../main")
step("add", "-b", "main", "../x1")
step("add", "-b", "bad..name", "../x1")
step("add", "../x1", "nothing-of-the-kind")
step("add", "../full/there")
every("mkdir empty full2; echo x > full2/x")
step("add", "-b", "e", "../empty")
# git makes the branch and leaves it there when the rest does not work out
step("add", "-b", "f", "../full2", then="git -C main branch -q -D f 2>/dev/null || true")
step("add", "-b", "s", "../with space")
step("remove", "../side")
every("cd side; git worktree remove inner")
step("remove", "../side")
step("remove", "--force", "../side")
every("echo x > new/x.log")
step("remove", "../empty")
step("remove", "../deep/er/made")
every("echo x > d1/untracked; echo x >> feature/a; cd loose-one; echo z > a; git add a; cd ..; git -C main worktree lock --reason 'a stick' ../d/new")
for t in "../d1", "../feature", "../loose-one", "../d/new":
    step("remove", t)
step("remove", "--force", "../d/new")
step("remove", "--force", "--force", "../d/new")
step("remove", "--force", "../d1")
step("remove", "../main")
step("remove", "../nowhere")
every("rm -rf feature")
step("remove", "../feature")
every("cd loose-one; git reset -q --hard; git submodule update -q --init")
step("remove", "loose-one")
step("remove", "--force", "loose-one")
step("remove", "../with space")
step("remove", "--force", "../new")
step("add", "../side", "side")
step("remove", "--force", "../side")
if not bad:
    shutil.rmtree(top)
    print("ok")
