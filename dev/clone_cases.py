#!/usr/bin/env python3
"""What a clone and a pull do besides: hooks, Git LFS, and repositories that
mean harm.

    python3 dev/clone_cases.py LIMEN_GIT_REMOTE
"""
import os, shutil, subprocess, sys, tempfile

tool = os.path.abspath(sys.argv[1])
top = os.path.realpath(tempfile.mkdtemp(prefix="cases"))
env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
env.update(HOME=top, GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="Ann", GIT_AUTHOR_EMAIL="ann@example.com", GIT_COMMITTER_NAME="Ann", GIT_COMMITTER_EMAIL="ann@example.com", LC_ALL="C")


def run(cwd, *cmd, ok=True, text=None):
    cwd = os.path.join(top, cwd)
    r = subprocess.run(cmd, cwd=cwd, env=dict(env, PWD=cwd), capture_output=True, input=text)
    r.out, r.err = r.stdout.decode(errors="replace"), r.stderr.decode(errors="replace")
    if ok and r.returncode:
        sys.exit(f"{cmd} in {cwd}: {r.err}\nleft in {top}")
    return r


def check(what, yes, more=""):
    if not yes:
        sys.exit(f"{what}: not so\n{more}\nleft in {top}")
    print("ok", what)


def put(path, text, mode=0o644):
    path = os.path.join(top, path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(text if isinstance(text, bytes) else text.encode())
    os.chmod(path, mode)


def read(path):
    with open(os.path.join(top, path), "rb") as f:
        return f.read()


run(".", "git", "init", "-q", "-b", "main", "up")
put("up/a", "one\n")
run("up", "git", "add", "-A")
run("up", "git", "commit", "-q", "-m", "one")

# hooks from a person's template, and none from the other side
put("template/hooks/post-checkout", '#!/bin/sh\necho "$PWD $@ $(cat a)" >> "$HOME/hook"\n', 0o755)
put("template/hooks/post-merge", '#!/bin/sh\necho "merge $@"; cat a > "$HOME/merged"\n', 0o755)
put("template/config", "[alias]\n\tst = status\n")
put("up/.git/hooks/post-checkout", "#!/bin/sh\ntouch \"$HOME/bad\"\n", 0o755)
run(".", "git", "config", "--global", "init.templateDir", "~/template")
run(".", tool, "clone", "up", "hooked")
id = run("up", "git", "rev-parse", "HEAD").out.strip()
check("post-checkout is run", read("hook").decode() == f"{top}/hooked {'0' * 40} {id} 1 one\n", read("hook"))
check("the hooks of the other side are not", not os.path.exists(top + "/bad"))
check("the settings of the template are there", run("hooked", "git", "config", "alias.st").out == "status\n")
put("up/a", "two\n")
run("up", "git", "commit", "-q", "-am", "two")
r = run("hooked", tool, "pull")
check("post-merge is run", "merge 0" in r.out + r.err and read("merged") == b"two\n", r.out + r.err)
os.remove(top + "/merged")
run("hooked", tool, "pull")
check("but not when there is nothing new", not os.path.exists(top + "/merged"))
put("template/hooks/post-checkout", "#!/bin/sh\necho no; exit 1\n", 0o755)
r = run(".", tool, "clone", "up", "no", ok=False)
check("one that says no is told of", r.returncode == 1 and "post-checkout says no" in r.err and read("no/a") == b"two\n", r.err)
run(".", "git", "config", "--global", "--unset", "init.templateDir")

# without a name only what makes a commit is refused
named = {k: env.pop(k) for k in list(env) if k.startswith("GIT_AUTHOR") or k.startswith("GIT_COMMITTER") or k == "EMAIL"}
run(".", tool, "clone", "up", "nobody")
r = run("nobody", tool, "pull")
check("nobody can pull nothing", "up to date" in r.out, r.err)
run("nobody", "git", "reset", "-q", "--hard", "HEAD~1")
r = run("nobody", tool, "pull")
check("and go forward", "Fast-forward" in r.out and read("nobody/a") == b"two\n", r.err)
env.update(named)

if shutil.which("git-lfs"):
    run(".", "git", "init", "-q", "-b", "main", "large")
    run("large", "git", "lfs", "install")
    put("large/.gitattributes", "*.bin filter=lfs diff=lfs merge=lfs -text\n")
    big = [os.urandom(100_000 + n) for n in range(3)]
    for n in (0, 1):
        put(f"large/x/{n}.bin", big[n])
    run("large", "git", "add", "-A")
    run("large", "git", "commit", "-q", "-m", "large files")
    r = run(".", tool, "clone", f"file://{top}/large", "got")
    check("a clone has the files of Git LFS", all(read(f"got/x/{n}.bin") == big[n] for n in (0, 1)) and run("got", "git", "status", "--porcelain").out == "", r.err)
    check("and its hooks, for a push", b"git lfs pre-push" in read("got/.git/hooks/pre-push"))
    put("large/x/2.bin", big[2])
    run("large", "git", "add", "-A")
    run("large", "git", "commit", "-q", "-m", "one more")
    r = run("got", tool, "pull")
    check("a pull gets them too", read("got/x/2.bin") == big[2] and run("got", "git", "status", "--porcelain").out == "", r.err)
    shutil.rmtree(top + "/large/.git/lfs")
    r = run(".", tool, "clone", f"file://{top}/large", "lost", ok=False)
    check("a clone without them says so", r.returncode == 1 and "Git LFS" in r.err and os.path.exists(top + "/lost/.git/HEAD") and not os.path.exists(top + "/lost/x"), r.err)

# what is not to be written, made by hand as git makes none of it
blob = run("up", "git", "hash-object", "-w", "--stdin", text=b"#!/bin/sh\ntouch $HOME/bad\n").out.strip()
for k, name in enumerate([".git", ".GIT", ".g\u200cit", "git~1", "..", ".git ", ".git::$INDEX_ALLOCATION"]):
    raw = lambda mode, name, id: f"{mode} ".encode() + name.encode() + b"\0" + bytes.fromhex(id)
    tree = lambda data: run("up", "git", "hash-object", "-t", "tree", "-w", "--stdin", "--literally", text=data).out.strip()
    inner = tree(raw("100755", "post-checkout", blob))
    c = run("up", "git", "commit-tree", "-m", "x", tree(raw("40000", name, tree(raw("40000", "hooks", inner))))).out.strip()
    run("up", "git", "update-ref", f"refs/heads/bad{k}", c)
    r = run(".", tool, "clone", "-b", f"bad{k}", "up", f"bad{k}", ok=False)
    check(f"no files in {name!r}", r.returncode == 1 and "must not be made" in r.err and not os.path.exists(top + "/bad"), r.err)

# a link in the way of a folder, which on some disks differ by a letter only
os.symlink(".git", top + "/up/link")
run("up", "git", "add", "link")
link = run("up", "git", "ls-files", "-s", "link").out.split()[1]
run("up", "git", "reset", "-q", "--hard")
tree = run("up", "git", "mktree", text=f"40000 tree {run('up', 'git', 'mktree', text=f'40000 tree {inner}{chr(9)}hooks'.encode()).out.strip()}\tA\n120000 blob {link}\ta\n".encode()).out.strip()
run("up", "git", "update-ref", "refs/heads/linked", run("up", "git", "commit-tree", "-m", "x", tree).out.strip())
r = run(".", tool, "clone", "-b", "linked", "up", "linked", ok=False)
check("nothing is written through a link", not os.path.exists(top + "/linked/.git/hooks/post-checkout") and not os.path.exists(top + "/bad"), r.err)
shutil.rmtree(top)
