#!/usr/bin/env python3
"""Times what limen-git writes against git, by turns, in a copy of a repository:

    GIT=/usr/bin/git [ROWS=WORD] python3 dev/bench_writes.py LIMEN_GIT REPO...

Prints a table of medians in milliseconds, from starting the program to its
end, or only of the rows with that word. The repository given is only copied, into a temporary folder.
"""
import os, shutil, statistics, subprocess, sys, tempfile, time

tool = os.path.abspath(sys.argv[1])
real = os.environ.get("GIT") or shutil.which("git")
env = dict(os.environ, GIT_AUTHOR_NAME="A", GIT_AUTHOR_EMAIL="a@example.com", GIT_COMMITTER_NAME="A", GIT_COMMITTER_EMAIL="a@example.com")
quiet = [real, "-c", "gc.auto=0", "-c", "maintenance.auto=false", "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null"]


def git(*a):
    subprocess.run([*quiet, *a], cwd=repo, check=True, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def time_of(cmd):
    t = time.perf_counter()
    subprocess.run(cmd, cwd=repo, check=True, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return (time.perf_counter() - t) * 1000


def row(what, before, mine, theirs, n):
    if os.environ.get("ROWS", "") not in what:
        return
    got = [], []
    for _ in range(n):
        for g, cmd in zip(got, ([tool, *mine], [*quiet, *theirs])):
            before()
            g.append(time_of(cmd))
    a, b = (statistics.median(g) for g in got)
    print(f"| {what} | {a:.0f} | {b:.0f} | {b / a:.1f}x |", flush=True)


turn = 0


def edit(k):
    def f():
        global turn
        turn += 1
        git("reset", "-q", "--hard")
        for p in plain[:: max(1, len(plain) // k)][:k]:
            with open(f"{repo}/{p}", "ab") as f:
                f.write(b"line %d\n" % turn)
    return f


def staged(k):
    def f():
        edit(k)()
        git("add", "-u")
    return f


def no_tree():
    if os.path.isdir(side):
        git("worktree", "remove", "--force", side)


def tree():
    no_tree()
    git("worktree", "add", "-q", "--detach", side)
    # as it is a while after: nothing for git to look at twice
    subprocess.run([real, "status"], cwd=side, stdout=subprocess.DEVNULL, check=True)


for source in sys.argv[2:]:
    with tempfile.TemporaryDirectory() as top:
        repo, side = os.path.join(top, "repo"), os.path.join(top, "side")
        subprocess.run([real, "clone", "-q", "--no-hardlinks", source, repo], check=True)
        paths = subprocess.run([real, "ls-files", "-z"], cwd=repo, capture_output=True, text=True, check=True).stdout.split("\0")[:-1]
        plain = [p for p in paths if os.path.isfile(f"{repo}/{p}") and not os.path.islink(f"{repo}/{p}")]
        print(f"\n{os.path.basename(os.path.abspath(source))}: {len(paths):,} files\n\n| | limen-git | git | git / limen-git |\n|---|---|---|---|")
        row("`add` one file", edit(1), ["add", plain[0]], ["add", plain[0]], 7)
        row("`add -A`, 1,000 files changed", edit(1000), ["add", "-A"], ["add", "-A"], 5)
        row("`commit`, 1,000 files staged", staged(1000), ["commit", "--no-gpg-sign", "-m", "x"], ["commit", "-q", "-m", "x"], 5)
        again = lambda: (git("reset", "-q", "--hard", "origin/HEAD"), git("status"))
        dirty = lambda k, *then: lambda: (again(), git("stash", "clear"), edit(k)(), *(git(*c) for c in then))
        row("`restore` one file", dirty(1), ["restore", plain[0]], ["restore", plain[0]], 7)
        row("`restore .`, 1,000 files changed", dirty(1000), ["restore", "."], ["restore", "."], 5)
        row("`restore --staged .`, 1,000 files", dirty(1000, ["add", "-u"]), ["restore", "--staged", "."], ["restore", "--staged", "."], 5)
        row("`reset --soft HEAD~1`", again, ["reset", "--soft", "HEAD~1"], ["reset", "--soft", "HEAD~1"], 7)
        row("`reset HEAD~50`", again, ["reset", "HEAD~50"], ["reset", "HEAD~50"], 5)
        row("`reset --hard HEAD~50`", again, ["reset", "--hard", "HEAD~50"], ["reset", "--hard", "HEAD~50"], 5)
        row("`stash`, 1 file changed", dirty(1), ["stash"], ["stash"], 7)
        row("`stash`, 1,000 files changed", dirty(1000), ["stash"], ["stash"], 5)
        row("`stash pop`, 1 file", dirty(1, ["stash"]), ["stash", "pop"], ["stash", "pop"], 7)
        row("`stash pop`, 1,000 files", dirty(1000, ["stash"]), ["stash", "pop"], ["stash", "pop"], 5)
        again()
        git("branch", "back", "HEAD~50")
        git("branch", "front")
        git("switch", "-q", "back")
        for name in "one", "two":
            git("switch", "-q", "-c", name, "HEAD" if name == "one" else "back")
            for p in plain[:: max(1, len(plain) // 50)][:50] if name == "one" else plain[1 :: max(1, len(plain) // 50)][:50]:
                if os.path.isfile(f"{repo}/{p}"):
                    with open(f"{repo}/{p}", "ab") as f:
                        f.write(b"a line of " + name.encode() + b"\n")
            git("commit", "-q", "--no-gpg-sign", "-am", name)
        one = subprocess.run([real, "rev-parse", "one"], cwd=repo, capture_output=True, text=True, check=True).stdout.strip()
        row("`switch`, 50 commits back", lambda: git("switch", "-q", "front"), ["switch", "back"], ["switch", "-q", "back"], 7)
        row("`merge`, 50 files on each side", lambda: (git("reset", "-q", "--hard"), git("switch", "-q", "one"), git("reset", "-q", "--hard", one)), ["merge", "--no-gpg-sign", "two"], ["merge", "-q", "--no-edit", "two"], 7)
        git("switch", "-q", "-c", "many", "back")
        for k, p in enumerate((p for p in plain[2 :: max(1, len(plain) // 40)] if os.path.isfile(f"{repo}/{p}")), 1):
            with open(f"{repo}/{p}", "ab") as f:
                f.write(b"one of many\n")
            git("commit", "-q", "--no-gpg-sign", "-am", f"change {k}")
            if k == 20:
                break
        git("branch", "all")
        front = lambda: (git("switch", "-q", "front"), git("reset", "-q", "--hard", "origin/HEAD"), git("status"))
        row("`cherry-pick` of one commit", front, ["cherry-pick", "--no-gpg-sign", "all"], ["cherry-pick", "all"], 7)
        row("`cherry-pick` of 20", front, ["cherry-pick", "--no-gpg-sign", "back..all"], ["cherry-pick", "back..all"], 5)
        row("`revert` of one commit", front, ["revert", "--no-gpg-sign", "HEAD~3"], ["revert", "--no-edit", "HEAD~3"], 7)
        row("`rebase` of 20 commits over 50", lambda: (front(), git("switch", "-q", "many"), git("reset", "-q", "--hard", "all"), git("status")), ["rebase", "--no-gpg-sign", "front"], ["rebase", "-q", "front"], 5)
        git("switch", "-q", "front")
        # the top folder with the most files
        tops = [p.split("/")[0] for p in plain if "/" in p]
        up = max(sorted(set(tops)), key=tops.count)
        row("`rm` of one file", front, ["rm", plain[0]], ["rm", plain[0]], 7)
        row("`rm -r` of a big folder", front, ["rm", "-r", up], ["rm", "-r", up], 5)
        row("`mv` of one file", front, ["mv", plain[0], "moved"], ["mv", plain[0], "moved"], 7)
        row("`mv` of a big folder", front, ["mv", up, "moved"], ["mv", up, "moved"], 5)

        def strange():
            front()
            for p in plain[:: max(1, len(plain) // 1000)][:1000]:
                with open(f"{repo}/{p}.new", "w") as f:
                    f.write("new")
        row("`clean`, 1,000 files", strange, ["clean", "-fd"], ["clean", "-fdq"], 5)
        front()
        row("`tag`", lambda: git("tag", "-f", "x"), ["tag", "-f", "new"], ["tag", "-f", "new"], 7)
        row("`tag -m`", lambda: git("tag", "-f", "x"), ["tag", "-f", "-m", "x", "new"], ["tag", "-f", "-m", "x", "new"], 7)
        row("`show`", lambda: None, ["show"], ["show"], 7)
        row("`remote -v`", lambda: None, ["remote", "-v"], ["remote", "-v"], 7)
        row("`remote rename`", lambda: (subprocess.run([*quiet, "remote", "remove", "away"], cwd=repo, stderr=subprocess.DEVNULL), git("remote", "add", "far", "/x")), ["remote", "rename", "far", "away"], ["remote", "rename", "far", "away"], 7)
        shutil.rmtree(side, ignore_errors=True)
        row("`init`", lambda: shutil.rmtree(side, ignore_errors=True), ["init", side], ["init", side], 7)
        shutil.rmtree(side, ignore_errors=True)
        row("`worktree add`", no_tree, ["worktree", "add", "--detach", side], ["worktree", "add", "-q", "--detach", side], 3)
        row("`worktree remove`", tree, ["worktree", "remove", side], ["worktree", "remove", side], 3)
