#!/usr/bin/env python3
"""Have limen-git and git pick, revert and rebase the same commits, and hold
one against the other.

    python3 dev/picks.py LIMEN_GIT [SEED [ROUNDS]]

Makes two equal repositories in a new temporary folder and grows branches in
them. Then commits are picked, taken back and rebased with git in one and
limen-git in the other. What stops at a conflict is gone on with, skipped,
stopped or forgotten, at times by git where limen-git began it. The files, the
index, every commit, the history of the branches and what is kept of something
that is not finished have to be the same after each step. What limen-git leaves
to git is done with git, once it is sure that nothing was touched. Nothing
outside that folder is written.
"""
import difflib, hashlib, os, random, re, shutil, subprocess, sys, tempfile

tool = os.path.abspath(sys.argv[1])
seed = int(sys.argv[2]) if len(sys.argv) > 2 else 1
rounds = int(sys.argv[3]) if len(sys.argv) > 3 else 40
rng = random.Random(seed)
top = os.path.realpath(tempfile.mkdtemp(prefix="picks"))
home = os.path.join(top, "home")
os.mkdir(home)
with open(os.path.join(home, ".gitconfig"), "w") as f:
    f.write("[user]\n\tname = Ann\n\temail = ann@example.com\n[gc]\n\tauto = 0\n[maintenance]\n\tauto = false\n[advice]\n\tdetachedHead = false\n")
    if seed % 4 == 1:
        f.write("[merge]\n\tconflictStyle = diff3\n")
    if seed % 5 == 1:
        f.write("[merge]\n\tdirectoryRenames = false\n")
base = {"PATH": os.environ["PATH"], "HOME": home, "GIT_CONFIG_NOSYSTEM": "1", "TZ": "UTC", "LC_ALL": "C", "GIT_EDITOR": "true"}
clock = 1700000000
mine, theirs = os.path.join(top, "mine"), os.path.join(top, "theirs")
newest = tuple(map(int, re.findall(rb"\d+", subprocess.run(["git", "version"], capture_output=True).stdout)[:2])) >= (2, 55)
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
    for name in "HEAD", "MERGE_HEAD", "MERGE_MODE", "MERGE_MSG", "ORIG_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "REBASE_HEAD", "logs/HEAD", *("logs/refs/heads/" + n for n in names):
        p = os.path.join(where, ".git", name)
        out[name] = open(p, "rb").read() if os.path.exists(p) else b"none"
    for name in "sequencer", "rebase-merge":
        p = os.path.join(where, ".git", name)
        for n in os.listdir(p) if os.path.isdir(p) else []:
            text = open(os.path.join(p, n), "rb").read()
            # git explains its commands there
            out[f"{name}/{n}"] = text.split(b"\n\n#")[0].strip() if n.endswith(".backup") else text
            # newer ones put a # before what a commit is called, and name the conflicts here too
            if name == "rebase-merge" and (n == "done" or n.startswith("git-rebase-todo")):
                out[f"{name}/{n}"] = re.sub(rb"(?m)^(\w+ [0-9a-f]{40,64}) # ", rb"\1 ", out[f"{name}/{n}"])
            if name == "rebase-merge" and n == "message":
                out[f"{name}/{n}"] = re.sub(rb"\n*# Conflicts:\n(#\t.*\n?)*", b"", text).rstrip(b"\n")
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


names = ["main", "one", "two", "three"]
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


def grow():
    """Some changes and a commit, the same in both."""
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
            write(p, edit(read(p)))
    both("add", "-A")
    n = rng.randint(0, 99)
    says = rng.choice([f"change {n}", f"change {n}", f"change {n}", f"change {n}\n\nand why\n# not a comment", f"two\nlines {n}", f"change {n}\n\nSigned-off-by: Ann <ann@example.com>", f"change {n}\n\nFixes: that\nSee-Also: this", f"é {n}'s \"!\""])
    run_as = rng.choice([[], ["--author=Bo O'Neil <bo@example.com>"]])
    both("commit", "-qm", says, "--allow-empty", *run_as)


def bare():
    """The folders without anything in them, which only git would tidy away."""
    return {os.path.relpath(d, mine) for d, ds, fs in os.walk(mine) if not ds and not fs and "/.git" not in d}


def held(what, a, b, sure=True, had=()):
    for d in had:
        for w, o in (mine, theirs), (theirs, mine):
            if os.path.isdir(os.path.join(w, d)) and not os.listdir(os.path.join(w, d)) and not os.path.isdir(os.path.join(o, d)):
                os.removedirs(os.path.join(w, d))
    x, y = state(mine), state(theirs)
    for k in "rebase-merge/rewritten-list", "rebase-merge/rewritten-pending":
        # git 2.56 no longer takes a commit that it drops for one that became another
        if newest and set(y.get(k, b"").splitlines()) <= set(x.get(k, b"").splitlines()):
            x[k] = y.get(k, b"")
            y[k] = x[k]
    wrong = [k for k in sorted({**x, **y}) if x.get(k) != y.get(k)]
    if wrong or sure and (a.returncode == 0) != (b.returncode == 0):
        print(f"seed {seed}: {what}\n here: {a.returncode} {a.stdout.decode()}{a.stderr.decode()}\n git: {b.returncode} {b.stdout.decode()}{b.stderr.decode()}")
        for k in wrong:
            old, new = (v.get(k, b"no such file").decode("utf8", "replace").splitlines() for v in (y, x))
            print(f"--- {k}: - is git's, + is here")
            print("\n".join(l for l in difflib.unified_diff(old, new, n=0, lineterm="") if not l.startswith(("---", "+++", "@@")))[:1200])
        print("left in", top)
        sys.exit(1)


for w in mine, theirs:
    os.mkdir(w)
both("init", "-q", "-b", "main", "--object-format=" + ("sha256" if seed % 3 == 0 else "sha1"))
for _ in range(4):
    grow()
for n in names[1:]:
    both("branch", n)
both("branch", "-q", "--set-upstream-to=main", "one")


def unfinished():
    for name, what in ("rebase-merge", "rebase"), ("CHERRY_PICK_HEAD", "cherry-pick"), ("REVERT_HEAD", "revert"), ("sequencer", ""):
        if os.path.exists(os.path.join(theirs, ".git", name)):
            if what:
                return what
            return "revert" if open(os.path.join(theirs, ".git/sequencer/todo")).read().startswith("revert") else "cherry-pick"
    return ""


def twins(s):
    return sorted(l.split(b" ")[-1] for l in s["files"].splitlines())


def again(why, b):
    counts[why] = counts.get(why, 0) + 1
    shutil.rmtree(mine)
    shutil.copytree(theirs, mine, symlinks=True)
    return b


def step(what):
    """The same in both, by limen-git in one unless it leaves it to git."""
    before, had = state(mine), bare()
    a, b, left = run(mine, tool, *what), run(theirs, "git", *what), False
    if a.returncode and re.search(rb"for git to|not a file on|is on, and a branch can only", a.stderr):
        if state(mine) != before and what[1] not in ("--continue", "--skip"):
            sys.exit(f"seed {seed}: {what} refused, and touched something: {a.stderr.decode()}\nleft in {top}")
        why.append(a.stderr.decode().split("error: ")[-1].strip())
        counts["left to git"] = counts.get("left to git", 0) + 1
        a, left = run(mine, "git", *what), True
        x, y = state(mine), state(theirs)
        if "--skip" in what and all(x.get(k) == y.get(k) for k in {**x, **y} if "logs/" not in k):
            # it had gone back already, and git has done so again
            for name in "HEAD", *("refs/heads/" + n for n in names):
                shutil.copy(os.path.join(theirs, ".git/logs", name), os.path.join(mine, ".git/logs", name))
    if a.returncode and b.returncode == 128 and re.search(rb"fatal: (cherry-pick|revert) failed", b.stderr) and not before.get("sequencer/todo"):
        if not left and state(mine) != before:
            sys.exit(f"seed {seed}: {what} refused, and touched something: {a.stderr.decode()}\nleft in {top}")
        # git does what it can before it finds that it cannot do the rest
        counts[what[0] + " refused"] = counts.get(what[0] + " refused", 0) + 1
        run(theirs, "git", what[0], "--quit")
        run(theirs, "git", "reset", "-q", "--hard")
        shutil.rmtree(mine)
        shutil.copytree(theirs, mine, symlinks=True)
        return b
    if b"would be overwritten by merge" in b.stderr and not a.returncode:
        # of several commits only what comes of them all has to go with the files
        return again("git refused", b)
    # and does not always say what a commit was that it stopped at
    for w, o in (mine, theirs), (theirs, mine):
        p = os.path.join(w, ".git/rebase-merge/patch")
        if os.path.exists(p) and not os.path.getsize(p):
            shutil.copy(p, os.path.join(o, ".git/rebase-merge/patch"))
    x, y = state(mine), state(theirs)
    differ = [k for k in y if x.get(k) != y[k] and "logs/" not in k]
    if what[-1] in ("--skip", "--continue") and a.returncode and b.returncode and x.keys() >= y.keys() and set(x["sequencer/todo"].splitlines()) > set(y["sequencer/todo"].splitlines()) if "sequencer/todo" in y and "sequencer/todo" in x else False:
        # git forgets the one that it could not begin with
        return again("todo", b)
    if set(differ) - {"commits", "refs", "status", "check"} == {"files", "index"} and twins(x) == twins(y):
        # of files that are the same either can be the one that moved
        return again("twins", b)
    how = what[0] + (" stopped" if b.returncode and unfinished() else " refused" if b.returncode else "")
    counts[how] = counts.get(how, 0) + 1
    held(what, a, b, had=had)
    if os.environ.get("WHY") and why:
        print(why.pop())
    return b


def someone():
    other = rng.choice(names)
    return other + rng.choice(["", "", "~1", "~2", "~3"])


for n in range(rounds):
    clock += 60
    here = rng.choice(names)
    both("switch", "-q", here)
    for _ in range(rng.choice([0, 1, 1, 2, 3])):
        grow()
        clock += 60
    if rng.random() < 0.1:
        both("merge", "-q", "--no-edit", rng.choice(names), ok=False)
        both("reset", "-q", "--hard")
    if rng.random() < 0.15:
        p = rng.choice(files())
        write(p, read(p) + "mine\n")
        if rng.random() < 0.3:
            both("add", p)
    r = rng.random()
    if r < 0.35:
        what = ["cherry-pick"]
        if rng.random() < 0.3:
            what.append(rng.choice(["-x", "-n", "--ff", "--allow-empty"]))
        if rng.random() < 0.15:
            what += ["-m", rng.choice("12")]
        if rng.random() < 0.3:
            other = rng.choice(names)
            what.append(rng.choice([f"{other}~3..{other}", f"..{other}", f"{other}~1.."+other]))
        else:
            what += [someone() for _ in range(rng.choice([1, 1, 2, 3]))]
    elif r < 0.6:
        what = ["revert"]
        if rng.random() < 0.2:
            what.append("-n")
        if rng.random() < 0.15:
            what += ["-m", rng.choice("12")]
        what += rng.choice([["HEAD"], ["HEAD~1"], ["HEAD~2"], ["HEAD", "HEAD~1"], ["HEAD~2", "HEAD"], ["HEAD~3..HEAD"], [someone()]])
    else:
        what = ["rebase"]
        if rng.random() < 0.15:
            what.append("--force-rebase")
        if rng.random() < 0.25:
            what += ["--onto", someone()]
        if here != "one" or rng.random() < 0.6:
            what.append(someone())
            if rng.random() < 0.2:
                what.append(rng.choice(names))
    b = step(what)
    for _ in range(12):
        on = unfinished()
        if not on:
            break
        clock += 60
        r = rng.random()
        how = "--abort" if r < 0.12 else "--skip" if r < 0.3 else "--quit" if r < 0.35 else "--continue"
        if how == "--continue" and rng.random() < 0.95:
            for p in set(files()):
                if os.path.isfile(os.path.join(theirs, p)) and "<<<<<<<" in read(p):
                    write(p, re.sub(r"(?m)^(<<<<<<<|=======|>>>>>>>|\|\|\|\|\|\|\|).*\n", "", read(p)))
            both("add", "-A")
            if rng.random() < 0.1:
                step(["commit", "-m", "by hand"])
                clock += 60
                if not unfinished():
                    break
        b = step([on, how])
        if b.returncode and how == "--continue":
            # nothing is left of it
            # git wants to have seen the files itself for this
            both("update-index", "-q", "--refresh", ok=False)
            a, b = both(on, "--skip", ok=False)
            held("--skip with git in both", a, b)
    both("rebase", "--quit", ok=False)
    both("cherry-pick", "--quit", ok=False)
    both("reset", "-q", "--hard")
    both("clean", "-fdq")
shutil.rmtree(top)
print(f"seed {seed}: {rounds} rounds the same:", ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
