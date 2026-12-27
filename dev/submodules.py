#!/usr/bin/env python3
"""Clones repositories with submodules, theirs too, by git and by
limen-git-remote, goes on in both in the same way, and holds them against each
other. Then some that mean harm.

    python3 dev/submodules.py LIMEN_GIT_REMOTE
"""
import os, shutil, subprocess, sys, tempfile

tool = os.path.abspath(sys.argv[1])
top = os.path.realpath(tempfile.mkdtemp(prefix="modules"))
env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
env.update(HOME=top, GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="Ann", GIT_AUTHOR_EMAIL="ann@example.com", GIT_COMMITTER_NAME="Ann", GIT_COMMITTER_EMAIL="ann@example.com", LC_ALL="C", GIT_AUTHOR_DATE="1700000000 +0100", GIT_COMMITTER_DATE="1700000000 +0100")


def run(at, *cmd, ok=True):
    r = subprocess.run(cmd, cwd=os.path.join(top, at), env=env, capture_output=True, text=True, errors="replace", timeout=60)
    if ok and r.returncode:
        sys.exit(f"{cmd} in {at}: {r.stdout}{r.stderr}\nleft in {top}")
    return r


def git(at, *a, **k):
    return run(at, "git", *a, **k).stdout


def put(path, text):
    with open(os.path.join(top, path), "a") as f:
        f.write(text)


def commit(at, name):
    put(f"{at}/f", name + "\n")
    git(at, "add", "f")
    git(at, "commit", "-qam", name)


def check(what, yes, more=""):
    if not yes:
        sys.exit(f"{what}: not so\n{more}\nleft in {top}")
    print("ok", what)


def look(at):
    out = {}
    for d in [""] + [m for m in git(at, "submodule", "--quiet", "foreach", "--recursive", "echo $displaypath").split("\n") if m]:
        p = os.path.join(at, d)
        file = os.path.join(top, p, ".git")
        out[d] = {
            "config": sorted(git(p, "config", "-l", "--local").split("\n")),
            "refs": git(p, "for-each-ref"),
            "status": git(p, "status", "--porcelain=v2", "--branch", "--ignore-submodules=none"),
            "reflog": git(p, "reflog", ok=False),
            "way": open(file).read() if os.path.isfile(file) else "",
            "fsck": run(p, "git", "fsck", ok=False).returncode,
        }
    return out


def same(what, got=""):
    a, b = look("g"), look("l")
    check(what, a == b, "\n".join(f"{d} {k}\n--- git\n{a[d][k]}\n--- limen\n{b.get(d, {}).get(k)}" for d in a for k in a[d] if a[d][k] != b.get(d, {}).get(k)) + f"\n{got}")


def both(what, *cmd):
    got = [run("g", "git", *cmd, ok=False), run("l", tool, *cmd, ok=False)]
    check(f"{what}: both or none", (got[0].returncode == 0) == (got[1].returncode == 0), got)
    same(what, got)


git("", "config", "--global", "protocol.file.allow", "always")
git("", "config", "--global", "init.defaultBranch", "main")
git("", "config", "--global", "advice.detachedHead", "false")
for name in ("deep", "one", "two", "up"):
    git("", "init", "-q", name)
    commit(name, name)
git("one", "submodule", "--quiet", "add", "../deep", "in/deep")
git("one", "commit", "-qm", "deep")
git("up", "submodule", "--quiet", "add", "--name", "odd/name", "../one", "libs/one")
git("up", "submodule", "--quiet", "add", f"file://{top}/two", "two")
git("up", "submodule", "--quiet", "add", "../two", "a folder/three")
git("up", "config", "-f", ".gitmodules", "submodule.a folder/three.shallow", "true")
git("up", "commit", "-qam", "submodules")

git("", "clone", "-q", "--recurse-submodules", f"file://{top}/up", "g")
r = run("", tool, "clone", "--recurse-submodules", f"file://{top}/up", "l")
same("a clone with all of them", r)
commit("deep", "more")
git("one/in/deep", "pull", "-q")
git("one", "commit", "-qam", "deeper")
commit("two", "more")
for at in ("up/libs/one", "up/two"):
    git(at, "pull", "-q")
git("up", "commit", "-qam", "newer")
for at in ("g", "l"):
    git(at, "pull", "-q", "--no-recurse-submodules")
both("one of them", "submodule", "update", "two")
both("the others", "submodule", "update", "--recursive")
for at in ("g", "l"):
    put(f"{at}/two/f", "changed here\n")
both("changes stay", "submodule", "update", "two")
both("changes go with --force", "submodule", "update", "--force", "--recursive")
for at in ("g", "l"):
    git(at, "submodule", "--quiet", "deinit", "-f", "two")
both("one that was put away", "submodule", "update")
both("and comes back", "submodule", "update", "--init", "two")
# a commit that no branch has
git("two", "checkout", "-q", "--detach")
commit("two", "loose")
loose = git("two", "rev-parse", "HEAD").strip()
git("two", "update-ref", "refs/other/loose", loose)
git("two", "switch", "-q", "main")
git("two", "config", "uploadpack.allowAnySHA1InWant", "true")
for at in ("g", "l"):
    git(at, "update-index", "--cacheinfo", f"160000,{loose},two")
both("a commit that no branch has", "submodule", "update", "two")

shutil.rmtree(os.path.join(top, "g"))
shutil.rmtree(os.path.join(top, "l"))
git("", "clone", "-q", f"file://{top}/up", "g")
run("", tool, "clone", f"file://{top}/up", "l")
both("none without a word", "submodule", "update")
both("init of one", "submodule", "init", "libs/one")
both("update of what is set up", "submodule", "update")
both("all, and theirs", "submodule", "update", "--init", "--recursive")
shutil.rmtree(os.path.join(top, "g"))
shutil.rmtree(os.path.join(top, "l"))
git("", "clone", "-q", "--recurse-submodules=libs", f"file://{top}/up", "g")
run("", tool, "clone", "--recurse-submodules=libs", f"file://{top}/up", "l")
same("only those in a folder")

# from here on by limen-git-remote alone
git("", "config", "--global", "--unset", "protocol.file.allow")
r = run("", tool, "clone", "--recurse-submodules", f"file://{top}/up", "no", ok=False)
check("no folder of this disk unless that is set", r.returncode == 1 and "protocol.file.allow" in r.stderr and not os.path.exists(f"{top}/no/two/.git"), r)
git("", "config", "--global", "protocol.file.allow", "always")


def bad(what, name, path, url, link=""):
    git("", "init", "-q", what)
    commit(what, "x")
    with open(f"{top}/{what}/.gitmodules", "w") as f:
        f.write(f'[submodule "{name}"]\n\tpath = {path}\n\turl = {url}\n')
    head = git("two", "rev-parse", "HEAD").strip()
    git(what, "add", ".gitmodules")
    if link:
        os.symlink(link, f"{top}/{what}/{path.split('/')[0]}")
        git(what, "add", path.split("/")[0])
    else:
        git(what, "update-index", "--add", "--cacheinfo", f"160000,{head},{path}")
    git(what, "commit", "-qm", "bad")
    r = run("", tool, "clone", "--recurse-submodules", f"file://{top}/{what}", f"{what}-l", ok=False)
    return r


r = bad("name", "../../x", "two", f"file://{top}/two")
check("a name that leads out", r.returncode == 1 and "cannot be called" in r.stderr, r)
r = bad("dash", "two", "two", "--upload-pack=touch${IFS}here")
check("an address that is an option", r.returncode == 1 and "does not say where" in r.stderr, r)
r = bad("ext", "two", "two", "ext::sh -c touch% here")
check("an address that is a command", r.returncode == 1 and not os.path.exists(f"{top}/here") and not os.path.exists(f"{top}/ext-l/here"), r)
# a link in the way, which came after
git("", "clone", "-q", f"file://{top}/up", "tied")
shutil.rmtree(f"{top}/tied/libs")
os.mkdir(f"{top}/else")
os.symlink(f"{top}/else", f"{top}/tied/libs")
r = run("tied", tool, "submodule", "update", "--init", "libs/one", ok=False)
check("a path through a link", r.returncode == 1 and "goes through a link" in r.stderr and not os.listdir(f"{top}/else"), r)
shutil.rmtree(top)
