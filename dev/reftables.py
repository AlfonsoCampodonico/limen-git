#!/usr/bin/env python3
"""Holds limen-git in a repository with reftables against itself in one with files.

    python3 dev/reftables.py build/limen-git-remote [SEED [ROUNDS]]

The same commands go to two copies of a repository. After each, what they say
and what the refs, their histories and the rest of the git data are has to be
the same. The tables are read here by a second reader, written from git's
description of the format, which is also what makes the first of them.

Where git knows reftables, since 2.45, it makes them instead, reads all that is
written, and does some of the commands itself.
"""
import os
import random
import re
import struct
import subprocess
import sys
import tempfile
import zlib

tool = os.path.abspath(sys.argv[1])
seed = int(sys.argv[2]) if len(sys.argv) > 2 else 1
rounds = int(sys.argv[3]) if len(sys.argv) > 3 else 60
rnd = random.Random(seed)
top = os.path.realpath(tempfile.mkdtemp(prefix="reftables"))
WIDE = 32 if seed % 4 == 0 else 20
now = [1700000000]
env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
env.update(HOME=top, GIT_CONFIG_NOSYSTEM="1", LC_ALL="C", GIT_AUTHOR_NAME="Ann", GIT_AUTHOR_EMAIL="ann@example.com", GIT_COMMITTER_NAME="Bo Ö", GIT_COMMITTER_EMAIL="bo@example.com")
version = tuple(int(x) for x in re.findall(r"\d+", subprocess.run(["git", "version"], capture_output=True, text=True).stdout)[:2])
KNOWS = version >= (2, 45)


def run(cwd, *cmd, ok=None):
    e = dict(env, GIT_AUTHOR_DATE=f"{now[0]} -0330", GIT_COMMITTER_DATE=f"{now[0]} +0200")
    r = subprocess.run(cmd, cwd=cwd, env=e, capture_output=True, stdin=subprocess.DEVNULL)
    if ok and r.returncode:
        sys.exit(f"{cmd}: {r.stderr.decode()}")
    return r.returncode, r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")


# ---------- the format ----------

def varint(b, at):
    n = b[at] & 127
    while b[at] & 128:
        at += 1
        n = ((n + 1) << 7) | (b[at] & 127)
    return n, at + 1


def put_varint(n):
    out = [n & 127]
    n >>= 7
    while n:
        n -= 1
        out.append(128 | (n & 127))
        n >>= 7
    return bytes(reversed(out))


def records(block, first, at, kind):
    """The records of a block, whose places are counted from its start."""
    count = struct.unpack(">H", block[-2:])[0]
    places = [int.from_bytes(block[len(block) - 2 - 3 * (count - k):][:3], "big") for k in range(count)]
    assert count and places == sorted(set(places)), places
    end = len(block) - 2 - 3 * count
    last = b""
    starts = []
    while at < end:
        begin = at
        same, at = varint(block, at)
        n, at = varint(block, at)
        if begin in places:
            assert same == 0, "a restart that shares its name"
            starts.append(begin)
        name = last[:same] + block[at:at + (n >> 3)]
        assert name > last, (name, last)
        at += n >> 3
        last = name
        start = at
        if kind == b"r":
            _, at = varint(block, at)
            if n & 7 in (1, 2):
                at += WIDE * (n & 7)
            elif n & 7 == 3:
                size, at = varint(block, at)
                at += size
        elif kind == b"g" and n & 7:
            at += WIDE * 2
            for _ in range(2):
                size, at = varint(block, at)
                at += size
            _, at = varint(block, at)
            size, at = varint(block, at + 2)
            at += size
        yield name, n & 7, block[start:at]
    assert at == end and starts == places, (starts, places)


def table(path):
    b = open(path, "rb").read()
    head = 28 if b[4] == 2 else 24
    assert b[:4] == b"REFT" and b[4] == (2 if WIDE == 32 else 1)
    foot = b[-(head + 44):]
    assert foot[:head] == b[:head] and zlib.crc32(foot[:-4]) == struct.unpack(">I", foot[-4:])[0]
    full = int.from_bytes(b[5:8], "big")
    low, high = struct.unpack(">QQ", b[8:24])
    index, objects, object_index, logs, log_index = struct.unpack(">5Q", foot[head:-4])
    refs, moves = {}, {}
    at, end = 0, len(b) - head - 44
    seen_log = None
    while at < end:
        skip = head if at == 0 else 0
        if at + skip >= end:
            break
        kind = b[at + skip:at + skip + 1]
        if kind == b"\0":
            at += 1
            continue
        size = int.from_bytes(b[at + skip + 1:at + skip + 4], "big")
        if kind == b"g":
            if seen_log is None:
                seen_log = at
            z = zlib.decompressobj()
            block = b[at:at + skip + 4] + z.decompress(b[at + skip + 4:end])
            assert len(block) == size, (len(block), size)
            for name, how, value in records(block, at, skip + 4, kind):
                n = 2**64 - 1 - struct.unpack(">Q", name[-8:])[0]
                assert name[-9] == 0 
                line = ""
                if how:
                    k = WIDE * 2
                    words = []
                    for _ in range(2):
                        size, k = varint(value, k)
                        words.append(value[k:k + size].decode())
                        k += size
                    when, k = varint(value, k)
                    zone = struct.unpack(">h", value[k:k + 2])[0]
                    size, k = varint(value, k + 2)
                    text = value[k:k + size].decode()
                    line = f"{value[:WIDE].hex()} {value[WIDE:WIDE * 2].hex()} {words[0]} <{words[1]}> {when} {'-' if zone < 0 else '+'}{abs(zone):04}\t{text.rstrip(chr(10))}"
                moves[(name[:-9].decode(), n)] = line
            at = end - len(z.unused_data)
            continue
        assert size <= full
        if kind == b"r":
            assert seen_log is None
            for name, how, value in records(b[at:at + size], at, skip + 4, kind):
                delta, k = varint(value, 0)
                assert low <= low + delta <= high
                text = ""
                if how in (1, 2):
                    text = value[k:k + WIDE].hex()
                    if how == 2:
                        text += " " + value[k + WIDE:].hex()
                elif how == 3:
                    size2, k = varint(value, k)
                    text = "ref: " + value[k:].decode()
                refs[name.decode()] = text
        at += size
    assert (logs or None) == seen_log or logs == 0 and seen_log == 0, (logs, seen_log)
    return refs, moves, low, high


def stack(folder):
    refs, moves = {}, {}
    last = 0
    names = open(folder + "/tables.list").read().split()
    sizes = []
    for name in names:
        r, m, low, high = table(f"{folder}/{name}")
        assert re.fullmatch(r"0x[0-9a-f]{12}-0x[0-9a-f]{12}-[0-9a-f]{8}\.ref", name), name
        assert low > last and high >= low, (names, low, high, last)
        last = high
        refs.update(r)
        moves.update(m)
        sizes.append(len(r) + len(m))
    left = [f for f in os.listdir(folder) if f not in names and f != "tables.list"]
    assert not left, left
    logs = {}
    for (name, n) in sorted(moves):
        if moves[(name, n)]:
            logs.setdefault(name, []).append(moves[(name, n)])
    return {k: v for k, v in refs.items() if v}, logs, len(names)


def block(kind, entries, lead):
    """Blocks of records, as many as they need."""
    out = b""
    k = 0
    while k < len(entries):
        first = len(lead) if not out and lead else 0
        body, places, last, count = b"", [], b"", 0
        while k < len(entries):
            name, how, value = entries[k]
            same = 0
            if count % 16 == 0:
                places.append(first + 4 + len(body))
            else:
                while same < min(len(name), len(last)) and name[same] == last[same]:
                    same += 1
            one = put_varint(same) + put_varint((len(name) - same) << 3 | how) + name[same:] + value
            if body and len(body) + len(one) + 3 * len(places) + 6 + first > 4096:
                if count % 16 == 0:
                    places.pop()
                break
            body += one
            last = name
            count += 1
            k += 1
        body += b"".join(p.to_bytes(3, "big") for p in places) + struct.pack(">H", len(places))
        size = (first + 4 + len(body)).to_bytes(3, "big")
        if kind == b"g":
            out += (lead if first else b"") + kind + size + zlib.compress(body)
        else:
            piece = (lead if first else b"") + kind + size + body
            out += piece + (b"\0" * (4096 - len(piece)) if k < len(entries) else b"")
    return out


def write_table(folder, refs, logs):
    os.makedirs(folder)
    high = max([len(v) for v in logs.values()] + [0]) + 1
    lead = b"REFT" + bytes([2 if WIDE == 32 else 1]) + (4096).to_bytes(3, "big") + struct.pack(">QQ", 1, high) + (b"s256" if WIDE == 32 else b"")
    some = []
    for name in sorted(refs):
        text = refs[name]
        if text.startswith("ref: "):
            some.append((name.encode(), 3, put_varint(high - 1) + put_varint(len(text) - 5) + text[5:].encode()))
        else:
            ids = text.split()
            some.append((name.encode(), len(ids), put_varint(high - 1) + b"".join(bytes.fromhex(x) for x in ids)))
    out = block(b"r", some, lead) or lead
    log_at = len(out) if logs else 0
    moves = []
    for name in sorted(logs):
        for n, line in reversed(list(enumerate(logs[name]))):
            ids, text = line.split("\t", 1)
            m = re.fullmatch(r"(\w+) (\w+) (.*) <(.*)> (\d+) ([+-]\d+)", ids)
            who, mail = m[3].encode(), m[4].encode()
            value = bytes.fromhex(m[1] + m[2]) + put_varint(len(who)) + who + put_varint(len(mail)) + mail + put_varint(int(m[5])) + struct.pack(">h", int(m[6]))
            text = text.encode() + b"\n"
            moves.append((name.encode() + b"\0" + struct.pack(">Q", 2**64 - 2 - n), 1, value + put_varint(len(text)) + text))
    out += block(b"g", moves, b"")
    foot = lead + struct.pack(">5Q", 0, 0, 0, log_at, 0)
    out += foot + struct.pack(">I", zlib.crc32(foot))
    name = f"0x{1:012x}-0x{high:012x}-{rnd.getrandbits(32):08x}.ref"
    open(f"{folder}/{name}", "wb").write(out)
    open(f"{folder}/tables.list", "w").write(name + "\n")


# ---------- what a repository is ----------

OWN = ("HEAD", "ORIG_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "REBASE_HEAD", "AUTO_MERGE")


def files_of(git, shared, own):
    """The refs and histories of a repository with files."""
    refs, logs = {}, {}
    if own:
        for n in OWN:
            if os.path.exists(f"{git}/{n}"):
                refs[n] = open(f"{git}/{n}").read().strip()
        if os.path.exists(git + "/logs/HEAD"):
            logs["HEAD"] = open(git + "/logs/HEAD").read().splitlines()
    if git == shared:
        packed = ""
        if os.path.exists(shared + "/packed-refs"):
            packed = open(shared + "/packed-refs").read()
        last = ""
        for l in packed.splitlines():
            if l.startswith("^"):
                refs[last] += " " + l[1:]
            elif not l.startswith("#"):
                last = l[WIDE * 2 + 1:]
                refs[last] = l[:WIDE * 2]
        for under, _, names in os.walk(shared + "/refs"):
            for n in names:
                full = os.path.relpath(f"{under}/{n}", shared)
                text = open(f"{under}/{n}").read().strip()
                refs[full] = text
        for under, _, names in os.walk(shared + "/logs/refs"):
            for n in names:
                full = os.path.relpath(f"{under}/{n}", shared + "/logs")
                lines = open(f"{under}/{n}").read().splitlines()
                if lines:
                    logs[full] = lines
    return refs, logs


def peeled(repo, refs):
    out = {}
    for n, v in refs.items():
        if n.startswith("refs/tags/") and " " not in v:
            p = run(repo, "git", "rev-parse", v + "^{}", ok=True)[1].strip()
            v = v if p == v else f"{v} {p}"
        out[n] = v
    return out


def rest(git):
    """What else is in the git data and says how far something is."""
    out = {}
    for n in ("MERGE_HEAD", "MERGE_MSG", "MERGE_MODE", "SQUASH_MSG", "FETCH_HEAD", "config"):
        if os.path.exists(f"{git}/{n}"):
            out[n] = open(f"{git}/{n}").read()
    for folder in ("rebase-merge", "sequencer"):
        for under, _, names in os.walk(f"{git}/{folder}"):
            for n in names:
                out[f"{folder}/{n}"] = open(f"{under}/{n}").read()
    out["locks"] = [n for n in os.listdir(git) if n.endswith(".lock")]
    if "config" in out:
        out["config"] = re.sub(r"(?m)^\t(refstorage|repositoryformatversion) = .*\n|^\[extensions\]\n", "", out["config"], flags=re.I)
    return out


checked = {}
rnd_logs = random.Random(1)


def looks(name):
    """All of one of the two, with the paths of both the same."""
    repo = f"{top}/{name}/r"
    shared = repo + "/.git"
    out = {}
    trees = [("", shared)]
    if os.path.isdir(shared + "/worktrees"):
        trees += [(n, f"{shared}/worktrees/{n}") for n in sorted(os.listdir(shared + "/worktrees"))]
    for n, git in trees:
        if name == "tables":
            refs, logs, count = stack(git + "/reftable")
            if KNOWS:
                # `git refs migrate` leaves out what a tag leads to
                refs = peeled(repo, refs)
            assert count < 12, count
            assert open(git + "/HEAD").read() == "ref: refs/heads/.invalid\n"
            assert os.path.isfile(git + "/refs/heads"), git
        else:
            refs, logs = files_of(git, shared, True)
            if n:
                refs = {k: v for k, v in refs.items() if not k.startswith("refs/")}
            refs = peeled(repo, refs)
        out[n] = (refs, logs, rest(git))
        if name == "tables" and KNOWS:
            work = repo if not n else open(git + "/gitdir").read().strip()[:-5]
            mine = "".join(f"{v.split()[0]} {k}\n" for k, v in sorted(refs.items()) if k.startswith("refs/") and not v.startswith("ref: "))
            theirs = "".join(l for l in run(work, "git", "for-each-ref", "--format=%(objectname) %(refname)%(symref)", ok=True)[1].splitlines(True) if l.count("refs/") == 1)
            if not n and mine != theirs:
                return f"git reads other refs:\n{theirs}\nnot\n{mine}"
            for k, lines in logs.items():
                # each once, and a few again as the tables are put together
                if checked.get((n, k)) == lines and rnd_logs.random() > 4 / len(logs):
                    continue
                checked[(n, k)] = lines
                got = run(work, "git", "reflog", "show", "--no-abbrev", "--format=%H %gn <%ge> %gs", k)[1].splitlines()
                want = [f"{l[WIDE * 2 + 1:WIDE * 4 + 1]} {l[WIDE * 4 + 2:l.index('> ')]}> {l.split(chr(9), 1)[1]}" for l in reversed(lines) if set(l[WIDE * 2 + 1:WIDE * 4 + 1]) != {"0"}]
                if got != want:
                    return f"git reads another history of {k}:\n" + "\n".join(got) + "\nnot\n" + "\n".join(want)
            bad = run(work, "git", "fsck", "--no-dangling")
            if bad[0]:
                return f"git fsck: {bad}"
    return out


def same(text, name):
    return text.replace(f"{top}/{name}/", f"{top}/X/").replace(f"/{name}/", "/X/")


# ---------- the two ----------

def put(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "w").write(text)


def git(cwd, *args):
    now[0] += 1
    return run(cwd, "git", *args, ok=True)


os.makedirs(top + "/files")
kind = ["--object-format=sha256"] if WIDE == 32 else []
git(top, "config", "--global", "init.defaultBranch", "main")
git(top, "config", "--global", "advice.detachedHead", "false")
# nothing in the background while it is copied
git(top, "config", "--global", "maintenance.auto", "false")
git(top, "config", "--global", "gc.auto", "0")
git(top + "/files", "init", "-q", *kind, "r")
base = top + "/files/r"
for n in range(6):
    put(f"{base}/f{n % 3}", "".join(f"line {k} {n if k == n else ''}\n" for k in range(12)))
    git(base, "add", "-A")
    git(base, "commit", "-qm", f"commit {n}")
    if n == 2:
        git(base, "branch", "old")
        git(base, "tag", "light")
        git(base, "tag", "-am", "a tag", "heavy")
for n in range(rnd.choice([0, 5, 300])):
    git(base, "branch", f"many/b{n}", f"HEAD~{n % 5}")
git(top + "/files", "clone", "-q", "--bare", "r", "up")
git(base, "remote", "add", "origin", "../up")
git(base, "fetch", "-q")
if rnd.random() < 0.5:
    git(base, "pack-refs", "--all")
subprocess.run(["cp", "-a", top + "/files", top + "/tables"], check=True)
theirs = top + "/tables/r"
if KNOWS and version >= (2, 48):
    git(theirs, "refs", "migrate", "--ref-format=reftable")
else:
    refs, logs = files_of(theirs + "/.git", theirs + "/.git", True)
    write_table(theirs + "/.git/reftable", peeled(theirs, refs), logs)
    for n in list(os.listdir(theirs + "/.git")):
        if n in OWN + ("packed-refs", "refs", "logs"):
            subprocess.run(["rm", "-rf", f"{theirs}/.git/{n}"], check=True)
    put(theirs + "/.git/refs/heads", "this repository uses the reftable format\n")
    put(theirs + "/.git/HEAD", "ref: refs/heads/.invalid\n")
    text = open(theirs + "/.git/config").read().replace("repositoryformatversion = 0", "repositoryformatversion = 1")
    text = text.replace("[extensions]\n", "[extensions]\n\trefstorage = reftable\n") if "[extensions]" in text else text + "[extensions]\n\trefstorage = reftable\n"
    put(theirs + "/.git/config", text)

names = ["main", "old", "a", "b", "a/x"]
trees = ["w1", "w2"]
told = {}


def command():
    """What to do, and a file to change before it."""
    n = rnd.choice(names)
    m = rnd.choice(names)
    at = rnd.choice(["HEAD", "HEAD~1", "HEAD@{1}", "@{2}", n, n + "~1", "heavy", "light", "origin/main", "refs/heads/" + n, n + "@{1}"])
    return rnd.choice([
        ["commit", "-am", "one more"], ["commit", "-am", "one  more \n\nwith a body"], ["commit", "-a", "--amend", "-m", "again"],
        ["commit", "-am", "another"], ["commit", "--no-edit"],
        ["branch", n], ["branch", n, at], ["branch", "-m", n, m], ["branch", "-D", n], ["branch"], ["branch", "-m", m],
        ["switch", "-c", n], ["switch", n], ["switch", n], ["switch", "-"], ["switch", "--detach", at], ["switch", "--detach", at],
        ["merge", n], ["merge", "--no-ff", n], ["merge", "--abort"],
        ["cherry-pick", n], ["cherry-pick", at], ["cherry-pick", "--abort"], ["cherry-pick", "--skip"], ["cherry-pick", "--quit"], ["cherry-pick", n + "~2.." + n],
        ["revert", "HEAD"], ["revert", at], ["revert", "--abort"], ["revert", "HEAD~2..HEAD"], ["revert", "--skip"],
        ["rebase", n], ["rebase", "origin/main"], ["rebase", "--abort"], ["rebase", "--skip"], ["rebase", "--continue"],
        ["stash"], ["stash", "push", "-m", "put away"], ["stash", "pop"], ["stash", "drop"], ["stash", "drop", "stash@{1}"], ["stash", "list"], ["stash", "clear"],
        ["reset", at], ["reset", "--hard", at], ["reset", "--hard"], ["reset", "--soft", "HEAD~1"],
        ["tag", "t" + n], ["tag", "-m", "text", "t" + n, at], ["tag", "-d", "t" + n], ["tag", "-f", "light", at], ["tag"],
        ["worktree", "add", "../" + rnd.choice(trees), n], ["worktree", "add", "-b", n, "../" + rnd.choice(trees)], ["worktree", "add", "--detach", "../" + rnd.choice(trees), at],
        ["worktree", "remove", "--force", "../" + rnd.choice(trees)], ["worktree", "list"],
        ["fetch"], ["fetch", "--prune"], ["fetch", "origin", "main:" + n], ["fetch", "origin", "+refs/heads/*:refs/other/*"],
        ["push", "origin", n], ["push", "origin", "+" + n + ":main"], ["push", "origin", ":" + n], ["push", "--tags"], ["push", "-u", "origin", n],
        ["pull"], ["pull", "--rebase"], ["remote", "rename", "origin", "other"], ["remote", "rename", "other", "origin"],
        ["status"], ["log", "--oneline", "-5"], ["log", "--all", "--oneline"], ["show", "--stat", at], ["add", "-A"],
    ])


def fail(why):
    print(f"seed {seed}, round {round_}: {' '.join(args)} (in {where})\n{why}\nleft in {top}")
    sys.exit(1)


round_, args, where = 0, ["the start"], "r"
for round_ in range(rounds + 1):
    now[0] += 7
    if round_:
        args = command()
        if rnd.random() < 0.3:
            args = rnd.choice([["commit", "-am", "work"], ["commit", "-am", "work"], ["reset", "--hard"], ["branch", rnd.choice(names)], ["branch", "-m", rnd.choice(names)], ["cherry-pick", "--skip"], ["rebase", "--abort"], ["rebase", "--continue"], ["stash"]])
        where = rnd.choice(["r"] * 4 + trees)
        if not os.path.isdir(f"{top}/files/{where}"):
            where = "r"
        # git does some of them, where it can do both; what it leaves of the
        # history of what it renames is not the same in files and in tables
        does = "git" if KNOWS and rnd.random() < 0.3 and args[0] not in ("status", "worktree") and args[:2] != ["branch", "-m"] and args[:2] != ["remote", "rename"] else tool
        if rnd.random() < 0.35:
            f, k, word = rnd.randrange(4), rnd.randrange(12), rnd.randrange(100)
            for name in ("files", "tables"):
                path = f"{top}/{name}/{where}/f{f}"
                lines = open(path).read().splitlines() if os.path.exists(path) else [""] * 12
                lines[min(k, len(lines) - 1)] = f"line {k} word {word}"
                put(path, "\n".join(lines) + "\n")
        got = []
        for name in ("files", "tables"):
            code, out, err = run(f"{top}/{name}/{where}", does, *args)
            # a few things are told of in the words of the way they are kept
            err = re.sub(r"(?m)^error: .*(there is a|there are branches|is there, so there cannot|cannot lock ref|cannot be created).*$", "error: no room", err)
            # and git has other words for some
            got.append((code, same(out, name), same(err, name) if does == tool else ""))
        if got[0] != got[1]:
            fail(f"--- files\n{got[0][0]}\n{got[0][1]}{got[0][2]}--- tables\n{got[1][0]}\n{got[1][1]}{got[1][2]}")
        told[args[0]] = told.get(args[0], 0) + (got[0][0] == 0)
    a, b = looks("files"), looks("tables")
    if isinstance(b, str):
        fail(b)
    if a.keys() != b.keys():
        fail(f"worktrees {a.keys()} and {b.keys()}")
    for n in a:
        for k, what in enumerate(("refs", "logs", "state")):
            x = {p: same(repr(v), "files") for p, v in a[n][k].items()}
            y = {p: same(repr(v), "tables") for p, v in b[n][k].items()}
            for p in sorted(set(x) | set(y)):
                if x.get(p) != y.get(p):
                    fail(f"{what} of worktree {n or 'r'}: {p}\n--- files\n{x.get(p)}\n--- tables\n{y.get(p)}")
subprocess.run(["rm", "-rf", top], check=True)
print(f"seed {seed}: {rounds} commands leave the same; done well: " + ", ".join(f"{k} {v}" for k, v in sorted(told.items())))
