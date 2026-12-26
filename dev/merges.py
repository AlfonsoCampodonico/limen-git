#!/usr/bin/env python3
"""Have limen-git and git merge the same branches, and hold one against the other.

    python3 dev/merges.py LIMEN_GIT [SEED [ROUNDS]]

Makes two equal repositories in a new temporary folder and grows branches in
them: files edited, moved, removed and made executable, some of it the same on
two branches. Then merges them with git in one and limen-git in the other, ends
the merges that have conflicts or stops them, and compares the files, the
index, every commit, the branches and what git is told of an unfinished merge.
Who changed the lines of some files is compared as well. What limen-git leaves
to git is done with git, once it is sure that nothing was touched. Nothing
outside that folder is written.

With a seed of 100 and more git changes the files on the way in and out: line
ends, `$Id$`, and Git LFS where that is installed.
"""
import difflib, hashlib, os, random, re, shutil, subprocess, sys, tempfile

tool = os.path.abspath(sys.argv[1])
seed = int(sys.argv[2]) if len(sys.argv) > 2 else 1
rounds = int(sys.argv[3]) if len(sys.argv) > 3 else 40
rng = random.Random(seed)
top = os.path.realpath(tempfile.mkdtemp(prefix="merges"))
home = os.path.join(top, "home")
os.mkdir(home)
with open(os.path.join(home, ".gitconfig"), "w") as f:
    f.write("[user]\n\tname = Ann\n\temail = ann@example.com\n[gc]\n\tauto = 0\n[maintenance]\n\tauto = false\n[advice]\n\tdetachedHead = false\n")
    if seed % 4 == 1:
        f.write("[merge]\n\tconflictStyle = diff3\n")
    if seed % 5 == 1:
        f.write("[merge]\n\tdirectoryRenames = false\n")
    if seed >= 100:
        f.write(["", "[core]\n\tautocrlf = true\n", "[core]\n\teol = crlf\n"][seed % 3])
        if shutil.which("git-lfs"):
            f.write('[filter "lfs"]\n\tprocess = git-lfs filter-process\n\trequired = true\n')
base = {"PATH": os.environ["PATH"], "HOME": home, "GIT_CONFIG_NOSYSTEM": "1", "TZ": "UTC", "LC_ALL": "C", "GIT_EDITOR": "true"}
clock = 1700000000
touched = 1600000000
mine, theirs = os.path.join(top, "mine"), os.path.join(top, "theirs")
counts = {}
why = []


def run(where, *a, sub="", ok=False):
    env = dict(base, GIT_AUTHOR_DATE=f"{clock} +0100", GIT_COMMITTER_DATE=f"{clock} +0100")
    r = subprocess.run(a, cwd=os.path.join(where, sub), env=env, capture_output=True)
    if ok and r.returncode:
        sys.exit(f"{a} in {where}: {r.stderr.decode()} {r.stdout.decode()}")
    return r


def both(*a, ok=True):
    return [run(w, "git", *a, ok=ok) for w in (mine, theirs)]


def state(where):
    out = {k: run(where, "git", *a, ok=True).stdout for k, a in {
        "index": ["ls-files", "-s"], "status": ["--no-optional-locks", "status", "--porcelain", "-uall"],
        "refs": ["for-each-ref"], "commits": ["log", "--format=raw", "--all"],
        "check": ["fsck", "--strict", "--no-dangling", "--no-reflogs"]}.items()}
    for name in "HEAD", "MERGE_HEAD", "MERGE_MODE", "MERGE_MSG", "ORIG_HEAD", "logs/HEAD", "logs/refs/heads/main":
        p = os.path.join(where, ".git", name)
        out[name] = open(p, "rb").read() if os.path.exists(p) else b"none"
    found = []
    for d, ds, fs in os.walk(where):
        if ".git" in ds:
            ds.remove(".git")
        if not ds and not fs:
            found.append(os.path.relpath(d, where) + " empty")
        for n in fs:
            p = os.path.join(d, n)
            data = open(p, "rb").read()
            # what two commits come from when there is more than one has a name of its own
            data = re.sub(rb"(?m)^\|{7} [0-9a-f]{7,}", b"||||||| base", data)
            found.append(f"{os.path.relpath(p, where)} {os.stat(p).st_mode & 0o111:o} {hashlib.sha1(data).hexdigest()}")
    out["files"] = "\n".join(sorted(found)).encode()
    out["left"] = b"".join(os.fsencode(n) for d, ds, fs in os.walk(os.path.join(where, ".git")) for n in ds + fs if ".lock" in n)
    return out


words = [w * 3 for w in "alpha beta gamma delta one two three four five six seven eight nine ten".split()]


def files():
    return sorted(p for p in run(theirs, "git", "ls-files", "-z", ok=True).stdout.decode().split("\0") if p)


def write(path, text, mode=None):
    for w in mine, theirs:
        p = os.path.join(w, path)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", newline="") as f:
            f.write(text)
        if mode is not None:
            os.chmod(p, mode)


def read(path):
    with open(os.path.join(theirs, path), newline="") as f:
        return f.read()


def edit(text):
    lines = text.splitlines(True)
    for _ in range(rng.choice([1, 1, 2, 4])):
        at = rng.randint(0, len(lines))
        lines[at:at + rng.choice([0, 1, 1, 2])] = [f"{rng.choice(words)} {rng.randint(0, 5)}\n" for _ in range(rng.choice([0, 1, 1, 3]))]
    return "".join(lines)


def touch():
    """Has all files look changed. Whether git takes one for as it was hangs on
    the moment it was written at, and so whether it gets other line ends."""
    global touched
    touched += 1
    for w in mine, theirs:
        for p in files():
            if os.path.lexists(os.path.join(w, p)):
                os.utime(os.path.join(w, p), (touched, touched), follow_symlinks=False)


def grow():
    """Some changes and a commit, the same in both."""
    if seed >= 100 and rng.random() < 0.2:
        says = ["* text=auto", "f1* text eol=crlf", "* ident", "a/** -text", "f2* text", "g* eol=lf", "f3 filter=lfs merge=lfs -text"]
        write(rng.choice([".gitattributes", "a/.gitattributes"]), "".join(l + "\n" for l in rng.sample(says, rng.randint(0, 4))))
    for _ in range(rng.choice([1, 1, 2, 3, 6])):
        there = files()
        there = [p for p in there if os.path.isfile(os.path.join(theirs, p))]
        r = rng.random()
        if r < 0.12 or len(there) < 6:
            path = "/".join(rng.sample(["a", "b", "c", "d", "src", "lib"], rng.randint(1, 3))) + f"/f{rng.randint(0, 30)}"
            if not any(p.startswith(path + "/") for p in there) and not os.path.exists(os.path.join(theirs, path)):
                # no two the same: git takes one of several for the file that
                # moved by the order it happens to meet them in
                write(path, f"{rng.random()}\n" + "".join(f"{rng.choice(words)} {k}\n" for k in range(rng.choice([1, 12, 40]))))
        elif r < 0.17:
            write(rng.choice(there), "\0" + str(rng.random()))
        elif r < 0.25:
            for w in mine, theirs:
                os.unlink(os.path.join(w, there[len(there) // 2]))
        elif r < 0.38:
            old, new = rng.choice(there), rng.choice(["a", "b", "moved", "src/x"]) + f"/g{rng.randint(0, 40)}"
            if not os.path.exists(os.path.join(theirs, new)):
                text = read(old)
                for w in mine, theirs:
                    os.unlink(os.path.join(w, old))
                write(new, edit(text) if rng.random() < 0.5 else text)
        elif r < 0.44:
            p, mode = rng.choice(there), rng.choice([0o644, 0o755])
            for w in mine, theirs:
                os.chmod(os.path.join(w, p), mode)
        else:
            p = rng.choice(there)
            text = edit(read(p))
            if seed >= 100 and rng.random() < 0.3:
                text = rng.choice([text.replace("\r\n", "\n"), text.replace("\r\n", "\n").replace("\n", "\r\n"), text + "$Id$\n"])
            write(p, text)
    if seed >= 100:
        touch()
    both("add", "-A")
    both("commit", "-qm", f"change {rng.randint(0, 99)}", "--allow-empty")


def blamed(n):
    """Who changed the lines of a few files, the same in both."""
    for p in rng.sample(files(), min(n, len(files()))):
        if not os.path.isfile(os.path.join(mine, p)) or os.path.islink(os.path.join(mine, p)):
            continue
        of = rng.choice([[], ["HEAD"], ["HEAD~1"], ["-L2,4"]])
        if rng.random() < 0.3:
            write(p, edit(read(p)))
        a, b = (run(mine, t, "blame", *of, "--", p) for t in (tool, "git"))
        a, b = (re.sub(rb"(Not Committed Yet) \S+ \S+", rb"\1", x.stdout) for x in (a, b))
        # older ones leave room for the ^ of a first commit where none is shown
        if a != b and not re.search(rb"(?m)^\^", a):
            b = re.sub(rb"(?m)^([0-9a-f]{7,})[0-9a-f](?= )", rb"\1", b)
        if a != b:
            print(f"seed {seed}: blame {of} {p}")
            print("\n".join(difflib.unified_diff(b.decode("utf8", "replace").splitlines(), a.decode("utf8", "replace").splitlines(), n=0, lineterm="")))
            sys.exit(f"left in {top}")
        counts["blames"] = counts.get("blames", 0) + 1


def held(what, a, b, sure=True):
    x, y = state(mine), state(theirs)
    wrong = [k for k in y if x[k] != y[k]]
    if wrong or sure and (a.returncode == 0) != (b.returncode == 0):
        print(f"seed {seed}: {what}\n here: {a.returncode} {a.stdout.decode()}{a.stderr.decode()}\n git: {b.returncode} {b.stdout.decode()}{b.stderr.decode()}")
        for k in wrong:
            old, new = (v[k].decode("utf8", "replace").splitlines() for v in (y, x))
            print(f"--- {k}: - is git's, + is here")
            print("\n".join(l for l in difflib.unified_diff(old, new, n=0, lineterm="") if not l.startswith(("---", "+++", "@@")))[:1200])
        print("left in", top)
        sys.exit(1)


for w in mine, theirs:
    os.mkdir(w)
both("init", "-q", "-b", "main", "--object-format=" + ("sha256" if seed % 3 == 0 else "sha1"))
for _ in range(4):
    grow()
names = ["main", "one", "two", "three"]
for n in names[1:]:
    both("branch", n)
for n in range(rounds):
    clock += 60
    here = rng.choice(names)
    # some files are never as git would have them, whoever wrote them
    both("switch", "-q", *(["-f"] if seed >= 100 else []), here)
    # nor written in the moment the index was, which has git look at them again
    for w in (mine, theirs) if seed >= 100 else ():
        os.utime(os.path.join(w, ".git/index"), (2000000000, 2000000000))
    if rng.random() < 0.8:
        for _ in range(rng.choice([1, 1, 2, 3])):
            grow()
            clock += 60
    if rng.random() < 0.2:
        # a change that is in the way, or is not
        there = files()
        p = rng.choice(there)
        write(p, read(p) + "mine\n")
        if rng.random() < 0.3:
            both("add", p)
    other = rng.choice([x for x in names if x != here])
    what = ["merge", "--no-edit", other + rng.choice(["", "", "", "", "~1", "^", "~0"])]
    if rng.random() < 0.15:
        what[1:1] = [rng.choice(["--no-ff", "--ff-only"])]
    if rng.random() < 0.15:
        what[1:1] = ["-m", "Mine\n\n\nand more"]
    before = state(mine)
    a, b = run(mine, tool, *what), run(theirs, "git", *what)
    if a.returncode and b"for git to merge" in a.stderr:
        if state(mine) != {**before, "ORIG_HEAD": state(mine)["ORIG_HEAD"]}:
            sys.exit(f"seed {seed}: {what} refused, and touched something: {a.stderr.decode()}\nleft in {top}")
        why.append(a.stderr.decode().split("error: ")[-1].strip())
        counts["left to git"] = counts.get("left to git", 0) + 1
        a = run(mine, "git", *what)
    how = "refused" if b.returncode and b"CONFLICT" not in b.stdout else "conflict" if b.returncode else "done"
    counts[how] = counts.get(how, 0) + 1
    if how == "refused":
        # git sets this down before it finds that it cannot
        for w in mine, theirs:
            if os.path.exists(os.path.join(w, ".git/ORIG_HEAD")):
                os.unlink(os.path.join(w, ".git/ORIG_HEAD"))
        # and may tell of a merge that never was
        for name in "HEAD", "refs/heads/" + here:
            p = os.path.join(theirs, ".git/logs", name)
            kept = [l for l in open(p) if not l.endswith(": updating HEAD\n")]
            open(p, "w").writelines(kept)
    if seed >= 100 and how == "refused" and a.returncode:
        # git has put the changes away and back, which can change line ends
        both("reset", "-q", "--hard")
    held(what, a, b)
    if os.environ.get("WHY") and why:
        print(why.pop())
    if how == "conflict":
        if rng.random() < 0.4:
            was = b.stdout
            a, b = run(mine, tool, "merge", "--abort"), run(theirs, "git", "merge", "--abort")
            if seed >= 100 and b"not uptodate" in b.stderr:
                # git gave up where this did not
                shutil.copy(os.path.join(theirs, ".git/logs/HEAD"), os.path.join(mine, ".git/logs/HEAD"))
                both("reset", "-q", "--hard")
                a = b
            held("merge --abort of\n" + was.decode(), a, b)
        else:
            for p in set(files()):
                if os.path.isfile(os.path.join(theirs, p)) and "<<<<<<<" in read(p):
                    write(p, re.sub(r"(?m)^(<<<<<<<|=======|>>>>>>>|\|\|\|\|\|\|\|).*\n", "", read(p)))
            # while it is not finished yet
            blamed(2)
            if seed >= 100:
                touch()
            both("add", "-A")
            a, b = run(mine, tool, "commit"), run(theirs, "git", "commit")
            held("commit of a merge", a, b)
    both("reset", "-q", "--hard")
    both("clean", "-fdq")
    blamed(3)
    both("reset", "-q", "--hard")
shutil.rmtree(top)
print(f"seed {seed}: {rounds} merges the same:", ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
