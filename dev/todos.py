#!/usr/bin/env python3
"""Have limen-git-remote and git do the same interactive rebases, and hold one
against the other.

    python3 dev/todos.py LIMEN_GIT_REMOTE [SEED [ROUNDS]]

Makes two equal repositories in a new temporary folder and grows branches with
commits that are for others (`fixup!`, `squash!`, `amend!`). They are rebased
with `-i`, `--autosquash` and `--autostash`, by git in one and limen-git-remote
in the other. The editors are programs that write down what they were shown and
change it at random, the same in both: the order of the steps, what is done for
each, and the messages. What stops is gone on with, skipped, stopped or
forgotten, at times by git where limen-git-remote began it. What the editors
saw, the files, the index, every commit, the history of the branches, the stash
and what is kept of a rebase that is not finished have to be the same after
each step. Nothing outside that folder is written.
"""
import difflib, hashlib, os, random, re, shutil, subprocess, sys, tempfile

tool = os.path.abspath(sys.argv[1])
seed = int(sys.argv[2]) if len(sys.argv) > 2 else 1
rounds = int(sys.argv[3]) if len(sys.argv) > 3 else 40
rng = random.Random(seed)
top = os.path.realpath(tempfile.mkdtemp(prefix="todos"))
home = os.path.join(top, "home")
os.mkdir(home)
with open(os.path.join(home, ".gitconfig"), "w") as f:
    f.write("[user]\n\tname = Ann\n\temail = ann@example.com\n[gc]\n\tauto = 0\n[maintenance]\n\tauto = false\n[advice]\n\tdetachedHead = false\n")
    if seed % 3 == 1:
        f.write("[rebase]\n\tautoSquash = true\n")
    if seed % 4 == 1:
        f.write("[rebase]\n\tautoStash = true\n")
    if seed % 5 == 1:
        f.write("[rebase]\n\tmissingCommitsCheck = error\n")
EDIT = r'''#!/usr/bin/env python3
import os, random, re, sys
kind, path = sys.argv[1], sys.argv[2]
seen = open("../saw").read().count("\n") if os.path.exists("../saw") else 0
rng = random.Random(f"{open('../seed').read()} {kind} {seen}")
text = open(path).read()
if kind == "list":
    lines = [l for l in text.splitlines() if l and not l.startswith("#")]
    # newer ones put a # before what a commit is called
    lines = [re.sub(r"^((?:fixup -[cC] |\w+ )[0-9a-f]+) # ", r"\1 ", l).rstrip(" #") for l in lines]
    seen = "\n".join(lines)
else:
    # newer ones show the files that had conflicts, too
    # and older ones wonder about a CHERRY_PICK_HEAD that was left behind
    seen = re.sub(r"\n*# Conflicts:\n(#\t.*\n?)*", "", re.split(r"\n#\n# It looks like you may be|\n# Please enter", text)[0]).rstrip("\n")
with open("../saw", "a") as f:
    f.write(f"{kind}: {seen!r}\n")
r = rng.random()
if r < 0.04:
    sys.exit(3)
if kind == "list":
    if r < 0.07:
        lines = []
    if rng.random() < 0.4:
        for _ in range(rng.choice([1, 1, 3])):
            if len(lines) > 1:
                k = rng.randrange(len(lines) - 1)
                lines[k], lines[k + 1] = lines[k + 1], lines[k]
    out = []
    for l in lines:
        if rng.random() < 0.5 and re.match(r"pick ", l):
            word = rng.choice(["pick", "p", "reword", "r", "edit", "e", "squash", "s", "fixup", "f", "fixup -C", "fixup -c", "drop", "d"])
            if not any(not x.startswith(("d", "b", "noop")) for x in out) and word[0] in "sf" and rng.random() < 0.9:
                word = "pick"
            l = word + l[4:]
        elif rng.random() < 0.05:
            continue
        out.append(l)
        if rng.random() < 0.06:
            out.append(rng.choice(["break", "b"]))
    text = "\n".join(out) + "\n"
else:
    if r < 0.07:
        text = "# nothing\n"
    elif r < 0.5:
        text = f"said {rng.randint(0, 99)}\n\n\n" + text
    elif r < 0.6:
        text = text.replace("change", "Change  ") + "\nand more  \n"
open(path, "w").write(text)
'''
with open(os.path.join(top, "edit"), "w") as f:
    f.write(EDIT)
os.chmod(os.path.join(top, "edit"), 0o755)
edit_with = os.path.join(top, "edit")
base = {"PATH": os.environ["PATH"], "HOME": home, "GIT_CONFIG_NOSYSTEM": "1", "TZ": "UTC", "LC_ALL": "C", "GIT_SEQUENCE_EDITOR": edit_with + " list", "GIT_EDITOR": edit_with + " text"}
clock = 1700000000
mine, theirs = os.path.join(top, "mine", "r"), os.path.join(top, "theirs", "r")
version = tuple(map(int, re.findall(rb"\d+", subprocess.run(["git", "version"], capture_output=True).stdout)[:2]))
counts = {}
names = ["main", "one", "two"]


def run(where, *a, ok=False):
    with open(os.path.join(where, "../seed"), "w") as f:
        f.write(f"{seed} {clock}")
    env = dict(base, GIT_AUTHOR_DATE=f"{clock} +0100", GIT_COMMITTER_DATE=f"{clock} +0100")
    r = subprocess.run(a, cwd=where, env=env, capture_output=True, stdin=subprocess.DEVNULL, start_new_session=True)
    if ok and r.returncode:
        sys.exit(f"{a} in {where}: {r.stderr.decode()} {r.stdout.decode()}")
    return r


def both(*a, ok=True):
    return [run(w, "git", *a, ok=ok) for w in (mine, theirs)]


def state(where):
    out = {k: run(where, "git", *a, ok=True).stdout for k, a in {
        "index": ["ls-files", "-s"], "status": ["--no-optional-locks", "status", "--porcelain", "-uall"],
        "refs": ["for-each-ref"], "commits": ["log", "--format=raw", "--all"], "stash": ["reflog", "show", "--format=%H %gs", "--all"],
        "check": ["fsck", "--strict", "--no-dangling", "--no-reflogs"]}.items()}
    for name in "HEAD", "MERGE_HEAD", "MERGE_MODE", "MERGE_MSG", "ORIG_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "REBASE_HEAD", "logs/HEAD", "logs/refs/stash", "../../saw", *("logs/refs/heads/" + n for n in names):
        p = os.path.join(where, ".git", name)
        out[name] = open(p, "rb").read() if os.path.exists(p) else b"none"
    p = os.path.join(where, ".git/rebase-merge")
    for n in os.listdir(p) if os.path.isdir(p) else []:
        text = open(os.path.join(p, n), "rb").read()
        if n == "done" or n.startswith("git-rebase-todo"):
            # git explains its commands there, and newer ones put a # before
            # what a commit is called
            text = b"\n".join(l.rstrip(b" #") for l in text.splitlines() if l and not l.startswith(b"#"))
            text = re.sub(rb"(?m)^((?:fixup -[cC]|\w+) [0-9a-f]{7,64}) # ", rb"\1 ", text)
        if n in ("git-rebase-todo", "done"):
            # which stay short when the editor failed
            text = re.sub(rb"(?m)^((?:fixup -[cC]|\w+) [0-9a-f]{7})[0-9a-f]*", rb"\1", text)
        if n == "current-fixups":
            # git 2.56 says there which kind of fixup it was
            text = b"\n".join(re.sub(rb"^fixup -[cC] ", b"fixup ", l) for l in text.splitlines() if l)
        if n == "message":
            text = re.sub(rb"\n*# Conflicts:\n(#\t.*\n?)*", b"", text).rstrip(b"\n")
        out[f"rebase-merge/{n}"] = text
    if not out.get("rebase-merge/current-fixups"):
        # what git forgot to tidy away, and does not look at
        out.pop("rebase-merge/message-squash", 0), out.pop("rebase-merge/message-fixup", 0), out.pop("rebase-merge/current-fixups", 0)
    found = []
    for d, ds, fs in os.walk(where):
        if ".git" in ds:
            ds.remove(".git")
        for n in fs:
            p = os.path.join(d, n)
            found.append(f"{os.path.relpath(p, where)} {os.stat(p).st_mode & 0o111:o} {hashlib.sha1(open(p, 'rb').read()).hexdigest()}")
    out["files"] = "\n".join(sorted(found)).encode()
    if not begun(where):
        # git leaves these behind at times
        out["REBASE_HEAD"] = out["MERGE_MSG"] = b"over"
    out["left"] = b"".join(os.fsencode(n) for d, ds, fs in os.walk(os.path.join(where, ".git")) for n in ds + fs if ".lock" in n or n.startswith("limen_"))
    return out


def files():
    return sorted(p for p in run(theirs, "git", "ls-files", ok=True).stdout.decode().splitlines() if os.path.isfile(os.path.join(theirs, p)))


def write(path, text):
    for w in mine, theirs:
        with open(os.path.join(w, path), "w") as f:
            f.write(text)


def read(path):
    with open(os.path.join(theirs, path)) as f:
        return f.read()


def change(few=True):
    """Something else in a file or two, or a new one."""
    for _ in range(rng.choice([1, 1, 2])):
        r = rng.random()
        there = files()
        if r < 0.15 or len(there) < 4:
            # with lines that are all the same older ones have larger conflicts
            name, line = f"n{rng.randint(0, 60)}", rng.random()
            write(name, "".join(f"{line if version >= (2, 54) else line + k}\n" for k in range(rng.randint(1, 9))))
        elif r < 0.2:
            p = rng.choice(there)
            for w in mine, theirs:
                os.unlink(os.path.join(w, p))
        else:
            p = rng.choice(there)
            lines = read(p).splitlines(True)
            at = rng.randint(0, len(lines))
            lines[at:at + rng.choice([0, 1])] = [f"{rng.randint(0, 9999)}\n"]
            write(p, "".join(lines))


def grow():
    global clock
    clock += 60
    if rng.random() < 0.93:
        change()
    both("add", "-A")
    n = rng.randint(0, 99)
    last = run(theirs, "git", "log", "-n", "6", "--format=%s%x00%h").stdout.decode().splitlines()
    says = rng.choice([f"change {n}", f"change {n}", f"change {n}\n\nand why\n\nin two", f"change {n}\n\nSigned-off-by: Ann <ann@example.com>", f"two\nlines {n}", f"change {n} "])
    if last and rng.random() < 0.45:
        title, name = rng.choice(last).split("\0")
        lead = rng.choice(["fixup", "fixup", "squash", "amend"])
        says = f"{lead}! {rng.choice([title, title, title, title[:7], name])}" + rng.choice(["", "", f"\n\nmore {n}", f"\n\n{title}\n\nmore {n}"])
    both("commit", "-qm", says, "--allow-empty", *rng.choice([[], ["--author=Bo O'Neil <bo@example.com>"]]))


def again(why):
    counts[why] = counts.get(why, 0) + 1
    shutil.rmtree(os.path.dirname(mine))
    shutil.copytree(os.path.dirname(theirs), os.path.dirname(mine), symlinks=True)


def held(what, a, b):
    x, y = state(mine), state(theirs)
    if version >= (2, 55):
        for k in "rebase-merge/rewritten-list", "rebase-merge/rewritten-pending":
            # git 2.56 no longer takes a commit that it drops for one that became another
            if set(y.get(k, b"").splitlines()) <= set(x.get(k, b"").splitlines()):
                x[k] = y[k] = b""
    # after a skip git may count one that is no longer in the message
    plain = lambda t: re.sub(rb"combination of \d+|message #\d+", b"", t)
    miscounted = [k for k in ("MERGE_MSG", "rebase-merge/message", "rebase-merge/message-squash", "../../saw") if x.get(k, b"") != y.get(k, b"") and plain(x.get(k, b"")) == plain(y.get(k, b""))]
    for k in miscounted:
        x[k] = y[k]
    wrong = [k for k in sorted({**x, **y}) if x.get(k) != y.get(k)]
    if wrong or (a.returncode == 0) != (b.returncode == 0):
        print(f"seed {seed}: {what}\n here: {a.returncode} {a.stdout.decode()}{a.stderr.decode()}\n git: {b.returncode} {b.stdout.decode()}{b.stderr.decode()}")
        for k in wrong:
            old, new = (v.get(k, b"no such file").decode("utf8", "replace").splitlines() for v in (y, x))
            print(f"--- {k}: - is git's, + is here")
            print("\n".join(l for l in difflib.unified_diff(old, new, n=0, lineterm="") if not l.startswith(("---", "+++", "@@")))[:1500])
        print("left in", top)
        sys.exit(1)
    if miscounted:
        again("git miscounted")


def begun(where=None):
    return os.path.exists(os.path.join(where or theirs, ".git/rebase-merge"))


def step(what, by=None):
    for w in mine, theirs:
        # git takes what it forgot to tidy away for a part of the next ones
        at = os.path.join(w, ".git/rebase-merge/")
        if not os.path.exists(at + "current-fixups") or not open(at + "current-fixups").read().strip():
            for n in "message-squash", "message-fixup":
                if os.path.exists(at + n):
                    os.unlink(at + n)
    before = state(mine)
    a, b = run(mine, by or tool, *what), run(theirs, "git", *what)
    if a.returncode and re.search(rb"for git to", a.stderr):
        after = state(mine)
        if any(after.get(k) != before.get(k) for k in {**after, **before} if "saw" not in k):
            sys.exit(f"seed {seed}: {what} refused, and touched something: {a.stderr.decode()}\nleft in {top}")
        again("left to git")
        return b
    if b"You can fix this with 'git rebase --edit-todo'" in b.stderr and a.returncode and "--continue" not in what:
        # a list that makes no sense ends it here, before anything is done
        after = state(mine)
        after["rebase-merge/git-rebase-todo.backup"] = before.setdefault("rebase-merge/git-rebase-todo.backup", b"")
        for k in "REBASE_HEAD", "MERGE_MSG", "../../saw", "index", "status", "stash", "logs/HEAD":
            after[k] = before[k]
        if after != before:
            sys.exit(f"seed {seed}: {what} refused, and touched something: {a.stderr.decode()}\nleft in {top}")
        if what[1] != "--edit-todo":
            run(theirs, "git", "rebase", "--abort", ok=True)
        again("made no sense")
        return b
    if b"doing so would make" in b.stderr and a.returncode == 0:
        # git does not write the message of an empty commit again
        return again("git stopped at an empty one") or b
    if b"some commits may have been dropped" in b.stderr and what[1] in ("--continue", "--skip"):
        # git took the list, and only now has something against it
        return again("dropped") or b
    x, y = (state(w)["../../saw"] for w in (mine, theirs))
    if what[1] in ("--continue", "--skip") and before.get("rebase-merge/current-fixups") and y.startswith(x) and re.match(rb"text: .# This is a combination of \d+ commits.\\n# The 1st commit message will be skipped", y[len(x):]):
        # the same, within one go
        return again("git asked for a message that is known") or b
    how = what[1] + (" stopped" if begun() else " refused" if b.returncode else "")
    counts[how] = counts.get(how, 0) + 1
    held(what, a, b)
    return b


for w in mine, theirs:
    os.makedirs(w)
both("init", "-q", "-b", "main", "--object-format=" + ("sha256" if seed % 3 == 0 else "sha1"))
for k in range(5):
    write(f"f{k}", "".join(f"{k} {n}\n" for n in range(12)))
for _ in range(3):
    grow()
for n in names[1:]:
    both("branch", n)

for n in range(rounds):
    clock += 60
    both("switch", "-q", rng.choice(names))
    for _ in range(rng.choice([1, 2, 4, 6])):
        grow()
    dirty = rng.random()
    if dirty < 0.3:
        p = rng.choice(files())
        write(p, read(p) + "mine\n" if rng.random() < 0.5 else "mine\n" + read(p))
        if rng.random() < 0.3:
            both("add", p)
    what = ["rebase"] + rng.choice([["-i"], ["-i"], ["-i", "--autosquash"], ["-i", "--no-autosquash"], ["--autosquash"] if version >= (2, 44) else ["-i"], ["--autostash"], ["-i", "--autostash"]])
    if seed % 3 == 1 and "-i" not in what and version < (2, 44):
        # older ones make more of the setting than of the option
        what.append("-i")
    if rng.random() < 0.1:
        what.append("--force-rebase")
    if dirty < 0.3 and rng.random() < 0.5 and "--autostash" not in what:
        what.append("--autostash")
    what.append(rng.choice([f"HEAD~{rng.randint(1, 5)}", f"HEAD~{rng.randint(1, 3)}", rng.choice(names)]))
    if run(theirs, "git", "rev-parse", "-q", "--verify", what[-1] + "^0").returncode:
        both("reset", "-q", "--hard")
        continue
    step(what)
    for _ in range(14):
        if not begun():
            break
        clock += 60
        r = rng.random()
        how = "--abort" if r < 0.07 else "--skip" if r < 0.2 else "--quit" if r < 0.24 else "--edit-todo" if r < 0.3 else "--continue"
        if how == "--continue" and rng.random() < 0.95:
            for p in files():
                if "<<<<<<<" in read(p):
                    write(p, re.sub(r"(?m)^(<<<<<<<|=======|>>>>>>>).*\n", "", read(p)))
            if rng.random() < 0.3:
                change()
            both("add", "-A")
            if rng.random() < 0.25:
                both("commit", "-q", *rng.choice([["--amend", "--no-edit"], ["-m", "by hand"]]), ok=False)
                clock += 60
        step(["rebase", how], by="git" if rng.random() < 0.1 else None)
    both("rebase", "--quit", ok=False)
    both("reset", "-q", "--hard")
    both("clean", "-fdq")
shutil.rmtree(top)
print(f"seed {seed}: {rounds} rounds the same:", ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
