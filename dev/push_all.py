#!/usr/bin/env python3
"""Pushes a repository that is large enough to go while it is packed:

    python3 dev/push_all.py LIMEN_GIT_REMOTE [SEED [ROUNDS]]

A history of some thousand objects is packed in different ways, and one of its
commits is pushed to a remote that has nothing or an older one. What comes
there has to be whole, and the same that git finds. Some remotes say no, and
some are not there at all.
"""
import os, random, subprocess, sys, tempfile, time

tool = os.path.abspath(sys.argv[1])
seed = int(sys.argv[2]) if len(sys.argv) > 2 else 1
rounds = int(sys.argv[3]) if len(sys.argv) > 3 else 12
rng = random.Random(seed)
top = os.path.realpath(tempfile.mkdtemp(prefix="push_all"))
env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
env.update(HOME=top, GIT_CONFIG_NOSYSTEM="1", LC_ALL="C")
here = os.path.join(top, "here")


def run(*args, at=here, ok=True, put=None):
    r = subprocess.run(args, cwd=at, env=env, input=put, capture_output=True, timeout=100)
    if ok and r.returncode:
        sys.exit(f"{args}: {r.stderr.decode()}")
    return r


def text():
    return b"".join(b"%d %s\n" % (rng.randrange(99999), rng.choice([b"one", b"two", b"three"])) for _ in range(rng.choice([1, 5, 60, 900])))


files = {f"{a}/{b}/{c}": text() for a in "abc" for b in "defg" for c in range(12)}
script, count = [], 900
for n in range(1, count + 1):
    names = rng.sample(sorted(files), rng.randint(1, 3))
    script.append(b"commit refs/heads/main\nmark :%d\ncommitter Ann <ann@example.com> %d +0000\ndata 2\nx\n" % (n, 1700000000 + n))
    if n > 1:
        script.append(b"from :%d\n" % (n - 1))
        if n > 30 and rng.random() < 0.1:
            script.append(b"merge :%d\n" % (n - rng.randint(2, 20)))
    for name in files if n == 1 else names:
        t = files[name]
        k = rng.randrange(len(t) + 1)
        files[name] = t[:k] + text() + t[k + rng.randrange(200):] if len(t) < 60000 else text()
        script.append(b"M 100644 inline %s\ndata %d\n%s\n" % (name.encode(), len(files[name]), files[name]))
os.mkdir(here)
run("git", "init", "-q", "-b", "main", *rng.choice([[], [], ["--object-format=sha256"]]))
run("git", "fast-import", "--quiet", put=b"".join(script))
commits = run("git", "rev-list", "--topo-order", "main").stdout.decode().split()
way = run("git", "rev-parse", "--show-object-format").stdout.decode().strip()
with open(os.path.join(top, "ssh"), "w") as f:
    f.write('#!/bin/sh\nwhile [ $# -gt 0 ]; do case "$1" in -o|-p) shift 2;; *) break;; esac; done\n[ "$1" = host ] || exit 9\nexec sh -c "$2"\n')
os.chmod(os.path.join(top, "ssh"), 0o755)
env["GIT_SSH"] = os.path.join(top, "ssh")
packed = ""
for n in range(rounds):
    if rng.random() < 0.4:
        packed = rng.choice(["repack", "deep", "refs", "two", "loose"])
        for ref in run("git", "for-each-ref", "--format=%(refname)", "refs/keep").stdout.decode().split():
            run("git", "update-ref", "-d", ref)
        if packed == "repack":
            run("git", "repack", "-adfq")
        elif packed == "deep":
            run("git", "repack", "-adfq", "--depth=250", "--window=20")
        elif packed == "refs":
            run("git", "-c", "repack.useDeltaBaseOffset=false", "repack", "-adfq")
        else:
            # some of it in a pack of its own, or not packed
            kept = run("git", "pack-objects", "-q", "--revs", ".git/objects/pack/pack", put=commits[rng.randrange(count)].encode()).stdout.decode().strip()
            if packed == "loose":
                run("git", "repack", "-adfq")
                pack = [x for x in os.listdir(here + "/.git/objects/pack") if x.endswith(".pack")]
                old = os.path.join(top, "old.pack")
                os.rename(f"{here}/.git/objects/pack/{pack[0]}", old)
                for x in os.listdir(here + "/.git/objects/pack"):
                    os.remove(f"{here}/.git/objects/pack/{x}")
                with open(old, "rb") as f:
                    run("git", "unpack-objects", "-q", put=f.read())
                run("git", "pack-objects", "-q", "--revs", ".git/objects/pack/pack", put=commits[rng.randrange(count)].encode())
                run("git", "prune-packed", "-q")
    to = os.path.join(top, f"to{n}.git")
    run("git", "init", "-q", "--bare", "--object-format=" + way, to)
    tip = commits[rng.choice([0, rng.randrange(count)])]
    old = ""
    if rng.random() < 0.4:
        old = rng.choice(commits)
        run("git", "push", "-q", to, f"{old}:refs/heads/old")
    says = rng.random() < 0.15
    if says:
        hook = os.path.join(to, "hooks/pre-receive")
        with open(hook, "w") as f:
            f.write("#!/bin/sh\necho not today\nexit 1\n")
        os.chmod(hook, 0o755)
    gone = rng.random() < 0.1
    url = rng.choice([to, "file://" + to, f"ssh://host{to}"])
    more = ["--receive-pack=false"] if gone else []
    r = run(tool, "push", *more, url, f"{tip}:refs/heads/main", ok=False)
    what = f"round {n}, {packed}, {tip[:9]} on {old[:9] or 'nothing'}, {url}"
    left = [x for x in os.listdir(here + "/.git") if x.startswith("limen")]
    got = run("git", "rev-parse", "-q", "--verify", "refs/heads/main", at=to, ok=False).stdout.decode().strip()
    if left:
        sys.exit(f"{what}: leaves {left}")
    if says or gone:
        if got or not r.returncode or says and not gone and b"not today" not in r.stderr:
            sys.exit(f"{what}: should have failed: {r.stderr.decode()}")
        continue
    if r.returncode or got != tip:
        sys.exit(f"{what}: {r.returncode} {r.stderr.decode()}")
    bad = run("git", "fsck", "--full", "--strict", at=to, ok=False)
    if bad.returncode:
        sys.exit(f"{what}: {bad.stderr.decode()}")
    want = run("git", "rev-list", "--objects", tip).stdout
    if run("git", "rev-list", "--objects", tip, at=to).stdout != want:
        sys.exit(f"{what}: not the same objects")
# what one that was killed has left goes with the next, once it is old
for name, age in ("limen_ask_1.0", 200000), ("limen_got_2", 100):
    with open(f"{here}/.git/{name}", "w"):
        pass
    os.utime(f"{here}/.git/{name}", (time.time() - age,) * 2)
run("git", "init", "-q", "--bare", "--object-format=" + way, os.path.join(top, "last.git"))
run(tool, "push", os.path.join(top, "last.git"), "main")
left = [x for x in os.listdir(here + "/.git") if x.startswith("limen")]
if left != ["limen_got_2"]:
    sys.exit(f"after one that was killed there is {left}")
print(f"{rounds} pushes, all whole")
