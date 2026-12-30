#!/usr/bin/env python3
"""Have limen-git and git set parts of changes aside, with the same answers:

    python3 dev/parts.py LIMEN_GIT [SEED [ROUNDS]]

Two equal repositories in a new temporary folder get the same changes, some of
them staged. `stash push -p` is given the same random answers in both, and the
stash, the index and the files have to be the same after it. Nothing outside
that folder is written.
"""
import difflib, os, random, shutil, subprocess, sys, tempfile

tool = os.path.abspath(sys.argv[1])
seed = int(sys.argv[2]) if len(sys.argv) > 2 else 1
rounds = int(sys.argv[3]) if len(sys.argv) > 3 else 40
rng = random.Random(seed)
top = os.path.realpath(tempfile.mkdtemp(prefix="parts"))
env = {"PATH": os.environ["PATH"], "HOME": top, "GIT_CONFIG_NOSYSTEM": "1", "TZ": "UTC", "LC_ALL": "C"}
mine, theirs = os.path.join(top, "mine"), os.path.join(top, "theirs")
clock = 1700000000
counts = {}
if seed % 4 == 1:
    with open(os.path.join(top, ".gitconfig"), "w") as f:
        f.write("[core]\n\tautocrlf = input\n")


def run(where, *a, text="", ok=True):
    r = subprocess.run(a, cwd=where, env=dict(env, GIT_AUTHOR_DATE=f"{clock} +0100", GIT_COMMITTER_DATE=f"{clock} +0100"), input=text.encode(), capture_output=True)
    if ok and r.returncode:
        sys.exit(f"{a} in {where}: {r.stderr.decode()}{r.stdout.decode()}")
    return r


def talk(where, a, says, walk):
    """Run it, and answer at each question."""
    when = f"{clock} +0100"
    p = subprocess.Popen(a, cwd=where, env=dict(env, GIT_AUTHOR_DATE=when, GIT_COMMITTER_DATE=when), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    way, said, seen, body, n = random.Random(clock), b"", 0, "", 0
    while True:
        more = os.read(p.stdout.fileno(), 65536)
        said += more
        if not more:
            break
        if not said.endswith(b"]? "):
            continue
        new = said[seen:].decode("utf8", "replace")
        seen = len(said)
        lines, ask = new.splitlines()[:-1], new.splitlines()[-1]
        at = [k for k, l in enumerate(lines) if l.startswith("@@ ")]
        if at:
            body = "\n".join(lines[at[-1] + 1:])
        offered = ask[ask.rindex("[") + 1:ask.rindex("]")].split(",")
        if not walk:
            if n == len(says):
                p.stdin.close()
                said += p.stdout.read()
                break
            key = says[n]
        else:
            fate = random.Random(f"{clock} {body}")
            key = "s" if "s" in offered and fate.random() < 0.5 else fate.choice("yn")
            ways = [k for k in offered if k in "jkJKg/"]
            if ways and way.random() < 0.4:
                key = way.choice(ways)
                key = {"g": f"g{way.randint(1, 3)}", "/": "/new"}.get(key, key)
        # git 2.43 forgets a mode that was not picked once the text below it is
        if "mode change" in ask:
            key = "y" if walk or key not in "dq" else key
        n += 1
        p.stdin.write(key.encode() + b"\n")
        p.stdin.flush()
    return subprocess.CompletedProcess(a, p.wait(), said, b"")


def both(*a, ok=True):
    for w in mine, theirs:
        run(w, "git", *a, ok=ok)


def write(path, data, mode=None):
    for w in mine, theirs:
        p = os.path.join(w, path)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(data)
        if mode:
            os.chmod(p, mode)


def read(path):
    with open(os.path.join(theirs, path), "rb") as f:
        return f.read()


def state(w):
    out = {k: run(w, "git", *a, ok=False).stdout.decode("utf8", "replace") for k, a in {
        "index": ["ls-files", "-s"], "status": ["status", "--porcelain", "-uall"], "stash": ["log", "-g", "--format=%H %T %P %gs", "refs/stash"],
        "last": ["show", "--format=raw", "-m", "refs/stash"], "check": ["fsck", "--strict", "--no-dangling"]}.items()}
    files = []
    for d, ds, fs in os.walk(w):
        if ".git" in ds:
            ds.remove(".git")
        if not ds and not fs:
            files.append(os.path.relpath(d, w) + " empty")
        for n in fs:
            p = os.path.join(d, n)
            files.append(f"{os.path.relpath(p, w)} {os.stat(p).st_mode & 0o111:o} {open(p, 'rb').read()!r}")
    out["files"] = "\n".join(sorted(files))
    out["left"] = " ".join(n for n in os.listdir(w + "/.git") if "lock" in n)
    return out


def text(n):
    return b"".join(b"%d %d\n" % (k, rng.randint(0, 3)) for k in range(n))


def change():
    there = sorted(p for p in run(theirs, "git", "ls-files").stdout.decode().splitlines() if os.path.isfile(os.path.join(theirs, p)))
    r = rng.random()
    if r < 0.1 or len(there) < 4:
        write(rng.choice(["", "a/", "a/b/"]) + f"n{rng.randint(0, 40)}", rng.choice([text(9), b"", b"no end"]))
    elif r < 0.18:
        p = rng.choice(there)
        for w in mine, theirs:
            os.unlink(os.path.join(w, p))
    elif r < 0.26:
        p = rng.choice(there)
        write(p, read(p), rng.choice([0o644, 0o755]))
    else:
        p = rng.choice(there)
        lines = read(p).splitlines(True)
        for _ in range(rng.choice([1, 2, 4, 7])):
            at = rng.randint(0, len(lines))
            lines[at:at + rng.choice([0, 1, 1, 2])] = [b"new %d\n" % rng.randint(0, 99) for _ in range(rng.choice([0, 1, 1, 2]))]
        data = b"".join(lines)
        write(p, data[:-1] if rng.random() < 0.1 else data)


for w in mine, theirs:
    os.mkdir(w)
both("init", "-q", "-b", "main", "--object-format=sha1")  # git 2.43 cannot do it with sha256
both("config", "user.name", "Ann")
both("config", "user.email", "ann@example.com")
for k in range(5):
    write(f"f{k}" if k < 3 else f"a/f{k}", text(rng.choice([6, 20, 40])))
both("add", "-A")
both("commit", "-qm", "first")
for n in range(rounds):
    clock += 60
    for _ in range(rng.choice([1, 2, 3, 5])):
        change()
        if rng.random() < 0.25:
            both("add", "-A")
    if rng.random() < 0.05:
        both("add", "-A")
    # either the same keys for both, or a walk through the parts where what is
    # said of each depends only on what is in it: gits differ in where `J` and
    # the like go from the last part
    walk = rng.random() < 0.5
    says = [rng.choice(rng.choice(["yn", "ynsad", "ysn", "ynsq"])) for _ in range(rng.choice([1, 5, 60, 60]))]
    what = ["stash", "push", "-p"] + rng.choice([[], [], [], ["-m", "mine"], ["--no-keep-index"], ["-k"], ["--", "a"], ["--", "f1"]])
    before = state(mine)
    a, b = talk(mine, [tool, *what], says, walk), talk(theirs, ["git", *what], says, walk)
    x, y = state(mine), state(theirs)
    said = a.stdout.decode("utf8", "replace") + a.stderr.decode()
    kind = "left to git" if "for git to" in said else "nothing picked" if "No changes selected" in said else "nothing there" if "No local changes" in said else "refused" if a.returncode else "set aside"
    # git's own patch does not always go into the last commit, or out of the files
    if kind == "set aside" and (b"Cannot remove worktree changes" in b.stdout or b"'git apply' failed" in b.stdout):
        kind = "only here"
    if kind in ("left to git", "only here") or kind == "refused" and b.returncode:
        if kind != "only here" and x != before:
            sys.exit(f"seed {seed}: refused, and touched something: {said}\nleft in {top}")
        shutil.rmtree(mine)
        shutil.copytree(theirs, mine, symlinks=True)
    elif x != y or (a.returncode == 0) != (b.returncode == 0):
        print(f"seed {seed}, round {n}: {what} with {says if not walk else 'a walk'}\n here {a.returncode}: {said[-900:]}\n git {b.returncode}: {b.stdout.decode('utf8', 'replace')[-900:]}{b.stderr.decode()}")
        for k in x:
            if x[k] != y[k]:
                print(f"--- {k}: - is git's, + is here")
                print("\n".join(l for l in difflib.unified_diff(y[k].splitlines(), x[k].splitlines(), n=0, lineterm=""))[:1500])
        sys.exit(f"left in {top}")
    if kind == "refused" and os.environ.get("SHOW"):
        print(said[-300:], "| git:", b.stdout.decode("utf8", "replace")[-300:])
    counts[kind] = counts.get(kind, 0) + 1
    r = rng.random()
    if r < 0.5:
        both("reset", "-q", "--hard")
        both("clean", "-qfd")
    elif r < 0.7:
        both("add", "-A")
        both("commit", "-qm", f"round {n}", ok=False)
shutil.rmtree(top)
print(f"seed {seed}: {rounds} rounds the same:", ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
