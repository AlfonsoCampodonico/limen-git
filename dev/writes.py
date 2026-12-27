#!/usr/bin/env python3
"""Have limen-git and git write the same things, and hold one against the other.

    python3 dev/writes.py LIMEN_GIT [SEED [ROUNDS]]

Makes two equal repositories in a new temporary folder, changes files in both
at random, stages, unstages, commits, makes branches and goes between them
with git in one and limen-git in the other, and after each command compares
the files, the index, the status, every commit with its message, the branches,
their history and the settings, and has git check all of it.
Nothing outside that folder is touched.

With a seed of 300 and more most of it is about `rm`, `mv`, `clean`, `tag`,
`remote` and `show`. With a seed of 100 to 199 the files are ones that git changes on the way in
and out: line ends, `$Id$`, and Git LFS where that is installed.
"""
import difflib, hashlib, os, random, shutil, subprocess, sys, tempfile

tool = os.path.abspath(sys.argv[1])
seed = int(sys.argv[2]) if len(sys.argv) > 2 else 1
rounds = int(sys.argv[3]) if len(sys.argv) > 3 else 60
rng = random.Random(seed)
# in every other run most of it is about branches
branchy = 0.15 if seed % 2 else 0.6
# from 200 on it is mostly about what is set aside
stashy = 0.75 if 300 > seed >= 200 else 0.2
# and from 300 on about all the small commands
small = 0.7 if seed >= 300 else 0.03
if seed >= 300:
    branchy = 0.3
kind = "sha256" if seed % 3 == 0 else "sha1"
version = str(2 + seed % 3)
top = os.path.realpath(tempfile.mkdtemp(prefix="writes"))
home = os.path.join(top, "home")
os.mkdir(home)
with open(os.path.join(home, ".gitconfig"), "w") as f:
    f.write('[user]\n\tname = "Ann O. Nymous, "\n[include]\n\tpath = more\n[gc]\n\tauto = 0\n[maintenance]\n\tauto = false\n[init]\n\tdefaultBranch = main\n[advice]\n\tdetachedHead = false\n')
with open(os.path.join(home, "more"), "w") as f:
    f.write("[user]\n\temail = ann@example.com\n")
base = {"PATH": os.environ["PATH"], "HOME": home, "GIT_CONFIG_NOSYSTEM": "1", "TZ": "UTC", "LC_ALL": "C"}
clock = 1700000000
changing = 200 > seed >= 100
touched = 1600000000
lfs = changing and seed % 2 == 0 and shutil.which("git-lfs")
if changing:
    with open(os.path.join(home, "more"), "a") as f:
        f.write(["", "[core]\n\tautocrlf = true\n", "[core]\n\tautocrlf = input\n", "[core]\n\teol = crlf\n", "[core]\n\tsafecrlf = true\n"][seed % 5])
        if lfs:
            f.write('[filter "lfs"]\n\tprocess = git-lfs filter-process\n\tclean = git-lfs clean -- %f\n\tsmudge = git-lfs smudge -- %f\n\trequired = true\n')
mine, theirs = os.path.join(top, "mine"), os.path.join(top, "theirs")


def run(where, *a, sub="", ok=None, data=None):
    env = dict(base, GIT_AUTHOR_DATE=f"{clock} +0130", GIT_COMMITTER_DATE=f"{clock + 5} -0800")
    r = subprocess.run(a, cwd=os.path.join(where, sub), env=env, capture_output=True, input=data)
    if ok and r.returncode:
        sys.exit(f"{a} in {where}: {r.stderr.decode()}")
    return r


def git(where, *a, **k):
    return run(where, "git", *a, ok=True, **k).stdout


def look(where):
    for d, ds, fs in os.walk(where):
        if ".git" in ds:
            ds.remove(".git")
        # git leaves no empty folder, and nor should this
        if not ds and not fs:
            yield repr(os.path.relpath(d, where)) + " empty"
        for n in ds + fs:
            p = os.path.join(d, n)
            if os.path.islink(p):
                yield f"{os.path.relpath(p, where)!r} to {os.readlink(p)}"
            elif not os.path.isdir(p):
                yield f"{os.path.relpath(p, where)!r} {os.stat(p).st_mode & 0o111:o} {hashlib.sha1(open(p, 'rb').read()).hexdigest()}"


def sound(where):
    r = run(where, "git", "fsck", "--strict", "--no-dangling", "--no-reflogs")
    # an index without files names a tree that git itself does not always keep
    empty = b"4b825dc642cb6eb9a060e54bf8d69288fbee4904", b"6ef19b41225c5369f1c104d45d8d85efa9b057b53b14b4b9b939dd74decc5321"
    if r.returncode and r.stdout.strip() not in [b"missing tree " + e for e in empty]:
        sys.exit(f"git fsck in {where}: {(r.stdout + r.stderr).decode()}")


def state(where):
    sound(where)
    out = {
        "index": git(where, "ls-files", "-s", "-t"),
        "status": git(where, "--no-optional-locks", "status", "--porcelain", "--untracked-files=all"),
        "refs": git(where, "for-each-ref"),
        "HEAD": open(os.path.join(where, ".git/HEAD"), "rb").read(),
    }
    if run(where, "git", "rev-parse", "-q", "--verify", "HEAD").returncode == 0:
        out["commits"] = git(where, "log", "--format=raw", "--all")
        out["history"] = git(where, "reflog", "show", "--format=%H %gd %gn %ge %gs", "HEAD")
    logs = os.path.join(where, ".git/logs")
    for d, ds, fs in os.walk(logs):
        for f in fs:
            p = os.path.join(d, f)
            out["log " + os.path.relpath(p, logs)] = open(p, "rb").read()
    out["settings"] = open(os.path.join(where, ".git/config"), "rb").read()
    out["files"] = "\n".join(sorted(look(where))).encode()
    if lfs:
        out["large"] = "\n".join(sorted(n for d, ds, fs in os.walk(os.path.join(where, ".git/lfs/objects")) for n in fs)).encode()
    out["left"] = b"".join(os.fsencode(os.path.join(d, n)) for d, ds, fs in os.walk(os.path.join(where, ".git")) for n in ds + fs if ".lock" in n or n.startswith("tmp_obj"))
    return out


names = ["a", "b", "a.x", "a-b", "a0", "with space", "é", "Z", "tab\there", "deep", "lines", "run.sh"]


def some_path():
    return "/".join(rng.choice(names) for _ in range(rng.choice([1, 1, 2, 2, 3, 4])))


def both(f):
    for where in mine, theirs:
        f(where)


def clear(p):
    if os.path.islink(p) or os.path.isfile(p):
        os.unlink(p)
    elif os.path.isdir(p):
        shutil.rmtree(p)


def put(path, data=None, link=None, mode=0o644):
    def f(where):
        # what is in the way goes
        at = where
        for part in path.split("/")[:-1]:
            at = os.path.join(at, part)
            if os.path.islink(at) or os.path.isfile(at):
                os.unlink(at)
            os.makedirs(at, exist_ok=True)
        p = os.path.join(where, path)
        clear(p)
        if link is not None:
            os.symlink(link, p)
        else:
            with open(p, "wb") as f:
                f.write(data)
            os.chmod(p, mode)
    both(f)


def files():
    out = []
    for d, ds, fs in os.walk(mine):
        if ".git" in ds:
            ds.remove(".git")
        out += [os.path.relpath(os.path.join(d, n), mine) for n in fs + [x for x in ds if os.path.islink(os.path.join(d, x))]]
    return sorted(out)


def stir():
    for _ in range(rng.randint(1, 6)):
        there = files()
        what = rng.random()
        if changing and what < 0.12:
            says = ["* text=auto", "*.x text", "a* text eol=crlf", "lines eol=lf", "Z -text", "* ident", "[attr]w text eol=crlf\nb w", "deep/** crlf", "*.sh crlf=input", "* !text", "* text=auto eol=crlf", "a binary", "*.x filter=none"]
            if lfs:
                says += ["Z filter=lfs diff=lfs merge=lfs -text", "deep/* filter=lfs -text", "a filter=lfs"]
            put(rng.choice([".gitattributes", ".gitattributes", "deep/.gitattributes"]), "".join(l + "\n" for l in rng.sample(says, rng.randint(0, 4))).encode())
        elif changing and what < 0.5:
            words = [b"one", b"two", b"$Id$", b"$Id: 0123 $", b"$Id: a b $", b"$Id x", b"", b"\r", b"x" * 30]
            ends = rng.choice([[b"\n"], [b"\r\n"], [b"\n", b"\r\n"], [b"\n", b"\r\n", b"\r", b"\0"]])
            put(some_path(), b"".join(rng.choice(words) + rng.choice(ends) for _ in range(rng.choice([0, 1, 5, 40]))))
        elif what < 0.45 or not there:
            put(some_path(), bytes(rng.choice(b"ab\n\0\r") for _ in range(rng.choice([0, 1, 5, 300, 70000]))), mode=rng.choice([0o644, 0o644, 0o755]))
        elif what < 0.55:
            # none that leads to itself: git stops at those
            p, to = some_path(), rng.choice(["a", "../b", "/nowhere", "deep/a"])
            if not set(p.split("/")) & {"a", "b", "deep"}:
                put(p, link=to)
        elif what < 0.75:
            p = rng.choice(there)
            both(lambda w: clear(os.path.join(w, p)))
        elif what < 0.85:
            p = rng.choice(there)
            mode = rng.choice([0o644, 0o755])
            both(lambda w: os.path.islink(os.path.join(w, p)) or os.chmod(os.path.join(w, p), mode))
        elif what < 0.9:
            put(".gitignore", rng.choice([b"*.x\n", b"deep/\n!deep/a\n", b"/Z\n", b""]))
        else:
            p = rng.choice(there)
            def more(w):
                if not os.path.islink(os.path.join(w, p)):
                    with open(os.path.join(w, p), "ab") as f:
                        f.write(b"more\n")
            both(more)


def touch():
    """Has all files look changed. git takes one for as it was by the second,
    and this by less, so either could pass over one that the other looks at."""
    global touched
    touched += 1
    for w in mine, theirs:
        for p in files():
            if os.path.lexists(os.path.join(w, p)):
                os.utime(os.path.join(w, p), (touched, touched), follow_symlinks=False)


def known():
    return [p for p in git(theirs, "ls-files", "-z").decode().split("\0") if p]


names_of = ["main", "one", "two", "two/deep", "far", "x.y", "-bad", "b..c", "HEAD", "é"]


def turning():
    """A branch command: where to go, what to make, rename or remove."""
    # git tells of a branch renamed to what it is, which changes nothing
    now = open(os.path.join(theirs, ".git/HEAD")).read().strip()[16:]
    a, b = rng.sample([n for n in names_of if n != now], 2)
    if rng.random() < 0.1 and now:
        return rng.choice([["switch", now], ["branch", "-m", now, a], ["branch", "-d", now], ["branch", "-D", now], ["branch", now]])
    start = rng.choice(["HEAD", "HEAD~1", "main", "one", "origin/far", "refs/heads/two", "nowhere", "HEAD~3"])
    return rng.choice([
        ["switch", a], ["switch", a], ["switch", a], ["switch", "-"], ["switch", "-c", a], ["switch", "-c", a, start],
        ["switch", "--detach", start], ["switch", "--detach"], ["branch", a], ["branch", a, start], ["branch"],
        ["branch", "-d", a], ["branch", "-D", a], ["branch", "-m", a, b], ["branch", "-m", a],
    ])


def undoing():
    """Back to how something was."""
    start = rng.choice(["HEAD", "HEAD~1", "main", "one", "HEAD~3", "origin/far", "nowhere"])
    paths = [rng.choice(files() + known() + [some_path(), "deep"]) for _ in range(rng.randint(1, 3))]
    if rng.random() < 0.15:
        paths = ["."]
    return rng.choice([
        ["reset"], ["reset", "--soft", start], ["reset", "--hard"], ["reset", "--hard", start], ["reset", start], ["reset", "-q", start],
        ["reset", "--", *paths], ["reset", start, "--", *paths],
        ["restore", "--", *paths], ["restore", "--", *paths], ["restore", "--", *paths], ["restore", "-s", start, "--", *paths], ["restore", "-s", start, "-SW", "--", *paths],
        ["restore", "-S", "-W", "--", *paths], ["restore", "--staged", "--source=" + start, "--", *paths],
    ])


def stashing():
    # which attributes hold while they are changed themselves is for each to say
    if changing and b".gitattributes" in git(theirs, "status", "--porcelain", "-uall", "--ignored"):
        return ["add", "-A"]
    n = rng.choice([[], [], ["0"], ["1"], ["stash@{1}"], ["stash@{0}"], ["stash"], ["HEAD"]])
    paths = [rng.choice(files() + known() + ["deep"]) for _ in range(rng.randint(1, 2))]
    if rng.random() < 0.5:
        c = ["stash"] + rng.choice([[], ["push"], ["push", "-m", "a  note"], ["-u"], ["push", "-k"], ["push", "-u", "-m", "x"], ["push", "-u", "-k"], ["push", "-m", "some", "--", *paths], ["push", "-u", "--", *paths], ["push", "-k", "--", *paths]])
        # git cannot do -u with SHA-256
        return [x for x in c if x != "-u" or kind == "sha1"]
    # a name that is no place cannot be dropped, which git finds out too late
    p = [] if n in (["stash"], ["HEAD"]) else n
    return ["stash"] + rng.choice([["list"], ["show"] + n, ["show", "-p"] + n, ["pop"], ["pop"], ["pop"] + p, ["pop", "--index"] + p, ["apply"] + n, ["apply", "--index"] + n, ["drop"] + n, ["clear"]])


def tidying():
    """Files that go or move, names for commits, and looks at them."""
    if changing:
        return ["tag"]
    there = files() + known() + ["deep", "a", "b"]
    some = lambda n: [rng.choice(there + [some_path()]) for _ in range(rng.randint(1, n))]
    marks = lambda *m: [x for x in m if rng.random() < 0.3]
    tag, other = rng.sample(["v1", "v1.1", "x/y", "main", "v2", "é", "-x", "a..b"], 2)
    far, new = rng.sample(["origin", "up", "a/b", "x y", "o"], 2)
    at = rng.choice(["HEAD", "HEAD~1", "main", "v1", "v2", "one", "nowhere", "HEAD^{tree}"])
    what = rng.random()
    if what < 0.2:
        return ["rm", *marks("-r", "-r", "-f", "--cached", "-n", "-q", "--ignore-unmatch"), "--", *some(3)]
    if what < 0.4:
        return ["mv", *marks("-f", "-k", "-n", "-v"), "--", *some(2), rng.choice(["deep", "deep/", "new", "a", "deep/new", "nowhere/", some_path(), "."])]
    if what < 0.55:
        return ["clean", *rng.choice([["-f"], ["-f"], ["-n"], [], ["-ff"]]), *marks("-d", "-d", "-q"), *rng.choice([[], ["-x"], ["-X"]]), *rng.choice([[], [], ["--", *some(2)]])]
    if what < 0.7:
        return ["tag", *rng.choice([[tag], [tag, at], ["-f", tag], ["-f", tag, at], ["-a", "-m", "Some\n# not this\n\n\nmore ", tag], ["-m", "a", "-m", "b", tag, at], ["-f", "-m", "x", tag], ["-d", tag], ["-d", tag, other], [], ["-l"], ["-l", "v*"], ["-l", "*y", "v?"], ["-l", "[!v]*"], ["-m", "", tag]])]
    if what < 0.82:
        return ["remote", *rng.choice([[], ["-v"], ["add", far, "/some where/" + str(n)], ["add", far, "https://example.com/x#y"], ["add", "--no-tags", far, "x"], ["remove", far], ["rename", far, new], ["rename", far, new], ["get-url", far], ["get-url", "--push", far], ["get-url", "--all", far], ["set-url", far, "../b;c"], ["set-url", "--push", far, '"q"\\']])]
    return ["show", *rng.choice([[], [], ["-s"], ["--stat"], ["--name-only"], ["--name-status"], ["--no-renames"]]), *marks("--oneline"), *rng.choice([[], [at], [at], [at, tag], [tag, "HEAD"], ["HEAD:" + rng.choice(there)], [":" + rng.choice(there)], ["HEAD:"], ["HEAD:./"]])]


def command():
    if rng.random() < small:
        return tidying()
    if rng.random() < branchy:
        return turning()
    if rng.random() < 0.35:
        return undoing()
    if rng.random() < stashy:
        return stashing()
    r = rng.random()
    paths = [rng.choice(files() + known() + [some_path(), "deep"]) for _ in range(rng.randint(1, 3))]
    if r < 0.25:
        return ["add", "-A"]
    if r < 0.45:
        return ["add", "--", *paths]
    if r < 0.5:
        return ["add", "-u"]
    if r < 0.6:
        return ["restore", "--staged", *paths]
    if r < 0.65:
        return ["restore", "--staged", "."]
    message = rng.choice(["One\n\n\n  two  \n\n", "Short", "é — ü", "# not a comment", "a\n\tb \n", " \n"])
    c = ["commit", "-m", message]
    if rng.random() < 0.3:
        c.append("-a")
    if rng.random() < 0.2:
        c.append("--amend")
    elif rng.random() < 0.1:
        c = ["commit", "--amend", "--no-edit"]
    if rng.random() < 0.15:
        c.append("--allow-empty")
    if rng.random() < 0.1:
        c += ["-m", "and more"]
    return c


for where in mine, theirs:
    os.mkdir(where)
    git(where, "init", "-q", "--object-format=" + kind)
    git(where, "config", "index.version", version)
    git(where, "remote", "add", "origin", "/nowhere")
counts = {}
for n in range(rounds):
    stir()
    if changing:
        touch()
    if n % 9 == 4:
        # git's own work in between: a pack, packed branches, or no branch
        what = rng.choice([["gc", "-q"], ["pack-refs", "--all"], ["checkout", "-q", "--detach"], ["checkout", "-q", "-f", "-B", "main"]])
        a, b = (run(w, "git", *what) for w in (mine, theirs))
    if n % 11 == 6:
        # what a fetch would have brought
        for w in mine, theirs:
            run(w, "git", "update-ref", "refs/remotes/origin/far", "HEAD")
    if branchy > 0.5 and rng.random() < 0.6:
        # tidy, so that there is a way to go
        for w in mine, theirs:
            run(w, "git", "add", "-A")
            run(w, "git", "commit", "-qm", "tidy")
    if n % 13 == 7:
        # a conflict in the index, as a merge leaves it
        ids = [git(w, "hash-object", "-w", "--stdin", data=b"side\n").decode().strip() for w in (mine, theirs)]
        for w, i in zip((mine, theirs), ids):
            git(w, "update-index", "--index-info", data=(f"0 {'0' * len(i)}\tlines\n" + "".join(f"100644 {i} {s}\tlines\n" for s in (1, 2, 3))).encode())
    if n % 17 == 5 and files():
        # not in a folder that is still a file in the index: git loses its way
        p = rng.choice(files())
        for w in mine, theirs:
            if not any(p.startswith(k + "/") for k in known()):
                run(w, "git", "add", "-N", p)
    if changing and seed % 5 != 4:
        # with core.safecrlf git minds the ends of lines of files that are as
        # they were, if they look changed, and this does not
        touch()
    c = command()
    sub = rng.choice(["", "", "deep"])
    if not all(os.path.isdir(os.path.join(w, sub)) for w in (mine, theirs)):
        sub = ""
    knew = known()
    coming = b"flags: 2000" in subprocess.run(["git", "ls-files", "--debug"], cwd=theirs, stdout=subprocess.PIPE).stdout
    if changing and c[0] in ("stash", "reset", "restore"):
        # git keeps what it sees on the way, and what it saw decides which
        # files get other ends of lines
        both(lambda w: run(w, "git", "update-index", "-q", "--refresh"))
    a, b = run(mine, tool, *c, sub=sub), run(theirs, "git", *c, sub=sub)
    if c[0] == "restore" and "--staged" in c and (b"could not resolve HEAD" in b.stderr.replace(b"'", b"") or b"is unmerged" in b.stderr):
        # this unstages before the first commit too, and what is in conflict
        same = ["git", "reset", "-q", *[x[9:] for x in c if x.startswith("--source=")], "--", *[x for x in c[1:] if not x.startswith("--")]]
        b = run(theirs, *same, sub=sub)
        if b"matches no files" in a.stderr:
            a = run(mine, *same, sub=sub)
    if (c[0] == "reset" or c[0] == "stash" and "pop" not in c and "apply" not in c) and a.returncode == b.returncode == 0 and a.stdout != b.stdout.replace(b"Refusing to remove current working directory\n", b""):
        a.returncode, a.stderr = 99, a.stdout + b"rather than\n" + b.stdout
    if c[0] == "mv" and "-n" in c:
        # what it says on the way
        b.stdout = b"".join(l for l in b.stdout.splitlines(True) if not l.startswith(b"Checking rename"))
        if b"there is no folder" in a.stderr and b.returncode == 0:
            # which git finds out only when it is to do it
            a.returncode, a.stdout = 0, b.stdout
    if c[0] == "mv" and coming and "-k" in c:
        b.stdout = a.stdout
    if c[0] in ("rm", "mv", "clean", "tag", "remote", "show") and b"o remove current working" not in b.stdout and b"efuse to remove" not in b.stdout and b"Refusing to remove" not in b.stdout and a.returncode == b.returncode == 0 and a.stdout != b.stdout:
        a.returncode, a.stderr = 99, b"\n".join(l.encode() for l in difflib.unified_diff(b.stdout.decode("utf8", "replace").splitlines(), a.stdout.decode("utf8", "replace").splitlines(), "git", "here", n=1, lineterm=""))[:3000]
    if c == ["branch"] and a.stdout != b.stdout:
        a.returncode, a.stderr = 99, a.stdout + b"rather than\n" + b.stdout
    counts[c[0], b.returncode == 0] = counts.get((c[0], b.returncode == 0), 0) + 1
    if changing:
        # what each makes of the same files
        touch()
        # git takes a file in conflict for one that another was moved to
        plain = ["--no-renames"] if git(mine, "ls-files", "-u") else []
        for asks, same in (["status", *plain], ["status", "--porcelain", *plain]), (["diff"], ["diff"]):
            p, q = run(mine, tool, *asks), run(mine, "git", "--no-optional-locks", *same)
            # this has Git LFS keep what it reads
            run(theirs, "git", "--no-optional-locks", *same)
            if p.stdout != q.stdout:
                print(f"seed {seed}, round {n}: {asks} is not the same: - is git's, + is here {p.stderr.decode()}")
                print("\n".join(difflib.unified_diff(q.stdout.decode("utf8", "replace").splitlines(), p.stdout.decode("utf8", "replace").splitlines(), n=0, lineterm=""))[:1500])
                sys.exit(f"left in {top}")
    # what git does in some odd places is not done here on purpose
    apart = ""
    now = set(known())
    if b"unable to stat" in b.stderr and a.returncode == 0:
        apart = "git trips over a file that is gone"
    elif changing and a.returncode != b.returncode and (b"would be replaced by" in b.stderr or b"commit checked out" in b.stderr or b"left out, as the rules" in a.stderr and b.returncode == 0):
        apart = "git minds the ends of lines in a file that is as it was, and stages a file in what the index has as a file, though the rules leave it out"
    elif c[:2] == ["restore", "-s"] and any(os.path.isdir(os.path.join(mine, p)) and not os.path.islink(os.path.join(mine, p)) for p in knew):
        apart = "git takes a folder it has just written away again, for a file that was there"
    elif any(p[:i] in now for p in now for i, x in enumerate(p) if x == "/"):
        apart = "git has a file and a folder of one name in the index"
    elif c[0] == "reset" and b"Refusing to remove" in b.stderr:
        apart = "git stays off the folder it is in, though it need not go"
    elif c[0] == "stash" and (b"Not a directory" in b.stderr or b"Directory not empty" in b.stderr):
        apart = "git finds out half way that a file is where a folder has to be, or a folder where a file has"
    elif c[:2] in (["stash", "pop"], ["stash", "apply"]) and b"would be overwritten" in b.stderr and a.returncode == 0 and coming:
        apart = "git brings nothing back over what is only coming"
    elif c[0] == "stash" and (b"Cannot save the current" in b.stderr or b"No valid patches" in b.stderr):
        apart = "git sets nothing aside from behind a link, nor with `add -N`"
    elif c[0] == "stash" and b"appears as both a file and as a directory" in b.stderr:
        apart = "git drops a file from the index for one in a folder of that name"
    elif c[0] == "stash" and b"pathspec ':/' did not match" in b.stderr:
        apart = "git sets nothing aside when it knows no files"
    elif changing and c[0] == "add" and any(p.endswith(".gitattributes") and p not in now for p in knew):
        apart = "git goes by rules that go with the same command, for some files"
    elif c[0] == "rm" and any(p[:i] in knew for p in knew for i, x in enumerate(p) if x == "/"):
        apart = "git knew a file and a folder of one name"
    elif c[0] in ("rm", "mv") and (b"is in conflict" in a.stderr or b"is a folder now" in a.stderr):
        apart = "git goes on where a folder is in the place of a file, or a conflict is in the way"
    elif c[0] == "mv" and any(os.path.islink(os.path.join(theirs, c[-1][:i])) for i, x in enumerate(c[-1]) if x == "/"):
        apart = "git moves files to beyond a link"
    elif c[:2] == ["remote", "rename"] and b"root <" in b"".join(state(theirs).values()):
        apart = "git takes no name from the settings there"
    elif c[0] == "mv" and b"is in index and no submodule" in b.stderr:
        apart = "git moves no folder where it knows a file"
    elif c[0] == "mv" and b"bad source" in b.stderr and a.returncode == 0:
        apart = "git moves no folder that a file is gone from"
    elif c[0] == "clean" and sub in knew:
        apart = "git takes the folder it is in for the file it knows by that name"
    elif c[0] == "clean" and "-X" in c and "--" in c:
        apart = "git takes away what only begins with what was named"
    elif c[0] == "show" and b"names nothing" in a.stderr:
        apart = "git takes it for a file, whose commits it shows"
    elif b"is only announced" in a.stderr or c[0] == "mv" and coming and "-k" in c:
        apart = "this moves nothing that was added with -N"
    elif b"is the folder this was started in" in a.stderr:
        apart = "this keeps the folder it is in"
    elif c[0] == "stash" and b"which is for git to merge" in a.stderr:
        apart = "this leaves some conflicts to git"
    elif c[0] == "stash" and (b"would be overwritten" in b.stderr or b"would lose untracked files" in b.stderr) and a.returncode:
        apart = "git may have brought back some of it by then"
    elif c[0] == "stash" and b"could not restore untracked files" in b.stderr:
        apart = "git brings back what it did not know first, where a file is still in the way"
    elif c[0] == "stash" and b"unable to unlink" in b.stderr:
        apart = "git leaves a file that it has set aside, in a folder where a file was"
    if c[0] == "stash" and "-u" in c:
        # it leaves some folders with nothing in them
        both(lambda w: [os.path.isdir(d) and not os.listdir(d) and os.rmdir(d) for d in sorted((d for d, _, _ in os.walk(w) if ".git" not in d.split("/") and d != os.path.join(w, "deep")), reverse=True)])
    x, y = state(mine), state(theirs)
    wrong = [k for k in y if x.get(k) != y[k]]
    # git stages a file that it knows in an ignored folder, and complains of it
    fine = b"pathspec '.' did not match" in b.stderr or c[0] == "add" and b"ignored by one of" in b.stderr and a.returncode == 0
    if apart and ((a.returncode == 0) != (b.returncode == 0) or wrong):
        # and on from there with two that are the same again
        print(f"seed {seed}, round {n}: {c} not held against git: {apart}")
        rounds -= 1
        run(theirs, "git", "reset", "-q", "--hard")
        shutil.rmtree(mine)
        shutil.copytree(theirs, mine, symlinks=True)
        run(mine, "git", "update-index", "-q", "--refresh")
    elif (a.returncode == 0) != (b.returncode == 0) and not fine or wrong:
        print(f"seed {seed}, round {n}: {c} in '{sub}'\n  here: {a.returncode} {a.stderr.decode()}  git:  {b.returncode} {b.stderr.decode()}")
        for k in wrong:
            old, new = (v.get(k, b"").decode("utf8", "replace").splitlines() for v in (y, x))
            print(f"--- {k}: - is git's, + is here")
            print("\n".join(l for l in difflib.unified_diff(old, new, n=0, lineterm="") if k != "history" and not l.startswith(("---", "+++", "@@")))[:1500])
        print("left in", top)
        sys.exit(1)
    clock += 60
shutil.rmtree(top)
print(f"seed {seed}: {kind}, index version {version}, {rounds} commands the same:", ", ".join(f"{k} {'done' if ok else 'refused'} {v}" for (k, ok), v in sorted(counts.items())))
