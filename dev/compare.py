#!/usr/bin/env python3
"""Hold limen-git against git itself, in one repository.

    python3 dev/compare.py LIMEN_GIT REPO [COMMITS]

`log`, `log --oneline`, `status` and `show` of merges must print the same bytes. A diff can be
right in more ways than one, so for each file changed in the last COMMITS
commits (200 unless given) the patch must be git's to the byte or, when it is
not, lead from the old file to the new one with `git apply`. How many are not
git's own, and how many more or fewer lines they change, is printed.
"""
import os, re, subprocess, sys, tempfile

tool, repo = os.path.abspath(sys.argv[1]), sys.argv[2]
commits = sys.argv[3] if len(sys.argv) > 3 else "200"
bad = 0


# what git does unless a person's own settings say otherwise
plain = ["git", "--no-optional-locks", "-c", "diff.renames=true", "-c", "diff.renameLimit=1000"]


def run(*a, **k):
    if a[0] == "git":
        a = (*plain, *a[1:])
    r = subprocess.run(a, cwd=repo, capture_output=True, **k)
    if r.returncode:
        sys.exit(f"{' '.join(a)}: {r.stderr.decode()}")
    return r.stdout


def same(what, mine, git):
    global bad
    if mine == git:
        print("same     ", what)
        return
    bad += 1
    print("DIFFERENT", what)
    m, g = mine.splitlines(), git.splitlines()
    for i in range(max(len(m), len(g))):
        x, y = (l[i] if i < len(l) else b"(end)" for l in (m, g))
        if x != y:
            print("  line", i + 1, "\n   here:", x[:200], "\n   git: ", y[:200])
            break


def files(patch):
    """The parts of a patch, by their first line. A line of a file starts with
    a sign, so `diff --git` at the start of one is always a new part."""
    parts, now = {}, None
    for l in patch.split(b"\n"):
        if l.startswith(b"diff --git "):
            now = parts.setdefault(l, [])
        if now is not None:
            now.append(l)
    return {k: b"\n".join(v) + b"\n" for k, v in parts.items()}


def size(part):
    return sum(l[:1] in (b"+", b"-") and l[:4] not in (b"+++ ", b"--- ") for l in part.split(b"\n"))


def patches(what, mine, git, old, new):
    """old and new are trees; None when there is no such tree to check with."""
    global bad, total, other, more, moved
    a, b = files(mine), files(git)
    total += len(b)
    moved += git.count(b"\nrename from ")
    if list(a) != list(b):
        bad += 1
        print("DIFFERENT", what, "files:", [k for k in a if k not in b][:3], [k for k in b if k not in a][:3])
        return
    odd = [k for k in a if a[k].rstrip(b"\n") != b[k].rstrip(b"\n")]
    other += len(odd)
    more += sum(size(a[k]) - size(b[k]) for k in odd)
    for k in odd:
        if a[k].split(b"@@")[0] != b[k].split(b"@@")[0]:
            bad += 1
            print("DIFFERENT", what, k.decode("utf8", "replace"), "head")
    if odd and old:
        with tempfile.NamedTemporaryFile() as f:
            env = dict(os.environ, GIT_INDEX_FILE=f.name + ".index")
            run("git", "read-tree", old, env=env)
            r = subprocess.run(["git", "apply", "--cached", "--whitespace=nowarn", "-"], cwd=repo, input=b"".join(a[k] for k in a if b"\nBinary files " not in a[k]), env=env, capture_output=True)
            got = {l for l in run("git", "diff-index", "--cached", "--name-only", "--no-renames", new, env=env).splitlines()}
            binary = b"\nBinary files " in git
            os.unlink(f.name + ".index")
            if r.returncode or got and not binary:
                bad += 1
                print("DIFFERENT", what, "does not apply:", r.stderr[:300], list(got)[:3])


total = other = more = moved = 0
head = subprocess.run(["git", "rev-parse", "-q", "--verify", "HEAD"], cwd=repo, capture_output=True).returncode == 0
if head:
    same("log", run(tool, "log"), run("git", "log"))
    same("log --oneline", run(tool, "log", "--oneline"), run("git", "log", "--oneline"))
for how in ([], ["--porcelain"]):
    # how far apart its columns are has changed from one git to another
    mine, git = (re.sub(rb" +", b" ", run(t, "worktree", "list", *how)) for t in (tool, "git"))
    same(" ".join(["worktree list", *how]), mine, git)
bare = subprocess.run(["git", "rev-parse", "--is-inside-work-tree"], cwd=repo, capture_output=True).stdout != b"true\n"
if bare and head:
    patches("diff HEAD~1 HEAD", run(tool, "diff", "HEAD~1", "HEAD"), run("git", "diff", "HEAD~1", "HEAD"), None, None)
for how in ([], ["--no-renames"]):
    if bare:
        # there are no files to tell of, and both say so
        for a in (tool, "status"), ("git", "status"):
            if subprocess.run(a, cwd=repo, capture_output=True).returncode == 0:
                sys.exit(f"{a} should have failed")
        break
    also = "".join(" " + h for h in how)
    same("status" + also, run(tool, "status", *how), run("git", "status", "--porcelain", *how))
    patches("diff" + also, run(tool, "diff", *how), run("git", "diff", *how), None, None)
    if head:
        patches("diff --cached" + also, run(tool, "diff", "--cached", *how), run("git", "diff", "--cached", *how), None, None)
if head:
    merges = run("git", "log", "--merges", "--format=%H", "-n", commits).decode().split()
    others = run("git", "log", "--no-merges", "--format=%H", "-n", "30").decode().split()
    for how in [], ["--no-renames"], ["--name-status"], ["--name-only", "--oneline"], ["--stat"]:
        # the patches of the others are looked at below
        for c in merges + (others if how and how != ["--no-renames"] else []):
            a, b = run(tool, "show", *how, c), run("git", "show", *how, c)
            if a != b:
                same(" ".join(["show", *how, c]), a, b)
    print(f"show: {len(merges)} merges, {len(others)} other commits")
    for l in run("git", "log", "--no-merges", "--format=%H %T %P", "-n", commits).decode().splitlines():
        c = l.split()
        if len(c) < 3:
            continue
        old = run("git", "rev-parse", c[2] + "^{tree}").decode().strip()
        patches(c[0][:10], run(tool, "diff", c[2], c[0]), run("git", "diff", c[2], c[0]), old, c[1])
print(f"{total} changed files, {moved} of them renamed, {total - other} patches as git's to the byte, {other} right another way, with {more:+} changed lines in all")
print("FAILED" if bad else "ok")
sys.exit(bool(bad))
