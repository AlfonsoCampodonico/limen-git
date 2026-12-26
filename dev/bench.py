#!/usr/bin/env python3
"""Times limen-git against git in repositories, the two by turns:

    GIT=/usr/bin/git python3 dev/bench.py LIMEN_GIT REPO...

GIT is the git to time. Give its real path where `git` on the PATH may be a
script around it: one such script added 50 ms to each command here.

Prints a table of medians, from starting the program to its end, with all of
its output read into /dev/null. The files are in the system's cache: each
command runs once before it is timed. To time `diff`, 200 files get a line at
their end and lose it afterwards, so give it clones made for this.
"""
import os, resource, shutil, statistics, subprocess, sys, time

tool = os.path.abspath(sys.argv[1])
real = os.environ.get("GIT") or shutil.which("git")
with open(real, "rb") as f:
    if f.read(2) == b"#!":
        sys.exit(f"{real} is a script, not git itself: say where git is with GIT=PATH")
# neither runs hooks or other programs
plain_git = [real, "--no-optional-locks", "-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null"]


def once(repo, cmd, env):
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    t = time.perf_counter()
    subprocess.run(cmd, cwd=repo, stdout=subprocess.DEVNULL, check=True, env=env)
    wall = time.perf_counter() - t
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    return wall * 1000, (after.ru_utime + after.ru_stime - before.ru_utime - before.ru_stime) * 1000


def row(repo, what, mine, git, threads=True):
    one = dict(os.environ, LIMEN_THREADS="1")
    ways = [([tool, *mine], os.environ), ([*plain_git, *git], os.environ)]
    if threads:
        ways.append(([tool, *mine], one))
    first = [once(repo, *w)[0] for w in ways]
    n = max(5, min(40, int(2000 / sum(first))))
    got = [[] for _ in ways]
    for _ in range(n):
        for g, w in zip(got, ways):
            g.append(once(repo, *w))
    wall = [statistics.median(x[0] for x in g) for g in got]
    cpu = [statistics.median(x[1] for x in g) for g in got]
    note = f"{wall[2]:.1f}" if threads else "-"
    print(f"| {what} | {wall[0]:.1f} | {note} | {wall[1]:.1f} | {wall[1] / wall[0]:.1f}x | {cpu[0]:.0f} / {cpu[1]:.0f} |", flush=True)


for repo in sys.argv[2:]:
    count = lambda *a: subprocess.run([*plain_git, *a], cwd=repo, capture_output=True, text=True, check=True).stdout
    paths = count("ls-files", "-z").split("\0")[:-1]
    print(f"\n{os.path.basename(os.path.abspath(repo))}: {len(paths):,} files, {int(count('rev-list', '--count', 'HEAD')):,} commits\n")
    print("| | limen-git, ms | on one thread | git, ms | git / limen-git | processor time, ms |\n|---|---|---|---|---|---|")
    row(repo, "`log`", ["log"], ["log"])
    row(repo, "`log --oneline`", ["log", "--oneline"], ["log", "--oneline"])
    row(repo, "`log -n 10`", ["log", "-n", "10"], ["log", "-n", "10"], False)
    row(repo, "`log -p -n 500`", ["log", "-p", "-n", "500"], ["log", "-p", "--no-renames", "-n", "500"])
    row(repo, "`diff HEAD~500 HEAD`", ["diff", "HEAD~500", "HEAD"], ["diff", "--no-renames", "HEAD~500", "HEAD"])
    row(repo, "`status`, nothing changed", ["status"], ["status", "--porcelain", "--no-renames"])
    plain = [p for p in paths if os.path.isfile(f"{repo}/{p}") and not os.path.islink(f"{repo}/{p}")]
    some = plain[:: max(1, len(plain) // 200)][:200]
    kept = {}
    for p in some:
        s = os.stat(f"{repo}/{p}")
        kept[p] = (s.st_size, s.st_atime_ns, s.st_mtime_ns)
        with open(f"{repo}/{p}", "ab") as f:
            f.write(b"one more line\n")
    try:
        row(repo, "`status`, 200 files changed", ["status"], ["status", "--porcelain", "--no-renames"])
        row(repo, "`diff`, 200 files changed", ["diff"], ["diff", "--no-renames"])
    finally:
        for p, (size, at, mt) in kept.items():
            os.truncate(f"{repo}/{p}", size)
            os.utime(f"{repo}/{p}", ns=(at, mt))
