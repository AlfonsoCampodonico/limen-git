#!/usr/bin/env python3
"""A file that is changed again in the second when git staged it:

    python3 dev/moments.py LIMEN_GIT_REMOTE

Git goes by the second, and reads such a file again for as long as the index is
of that second too. Whatever writes a newer index has to keep that in mind, or
git takes the file for unchanged and leaves it out of a commit.
"""
import os, shutil, subprocess, sys, tempfile, time

tool = os.path.abspath(sys.argv[1])
top = os.path.realpath(tempfile.mkdtemp(prefix="moments"))
env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
env.update(HOME=top, GIT_CONFIG_NOSYSTEM="1", LC_ALL="C")


def run(*args, ok=True):
    r = subprocess.run(args, cwd=at, env=env, capture_output=True, text=True)
    if ok and r.returncode:
        sys.exit(f"{args}: {r.stderr}")
    return r.stdout


def put(name, text):
    os.makedirs(os.path.dirname(os.path.join(at, name)), exist_ok=True)
    with open(os.path.join(at, name), "w") as f:
        f.write(text)


def refuse():
    with open(f"{at}/.git/hooks/pre-commit", "w") as f:
        f.write("#!/bin/sh\nexit 1\n")
    os.chmod(f"{at}/.git/hooks/pre-commit", 0o755)
    run(tool, "commit", "-am", "no", ok=False)
    os.remove(f"{at}/.git/hooks/pre-commit")


does = {
    "add": lambda: run(tool, "add", "other"),
    "commit": lambda: run(tool, "commit", "-m", "two"),
    "a commit that a hook refuses": refuse,
    "rm": lambda: run(tool, "rm", "-q", "gone"),
    "mv": lambda: run(tool, "mv", "gone", "there"),
    "stash and pop": lambda: (run(tool, "stash"), run(tool, "stash", "pop")),
}
names = ["a", "sub/b", "sub/deep/c", "z"]
for version in ("2", "4"):
    for what, do in does.items():
        at = os.path.join(top, "r")
        for _ in range(5):
            shutil.rmtree(at, ignore_errors=True)
            os.mkdir(at)
            run("git", "init", "-q")
            for k, v in (("user.name", "Ann"), ("user.email", "ann@example.com"), ("index.version", version)):
                run("git", "config", k, v)
            for n in names + ["gone", "other"]:
                put(n, "one\n")
            run("git", "add", "-A")
            run("git", "commit", "-qm", "one")
            put("other", "more\n")
            time.sleep(1.01 - time.time() % 1)
            began = int(time.time())
            for n in names:
                put(n, "two\n")
            time.sleep(0.05)
            run("git", "add", *names)
            time.sleep(0.03)
            for n in names[:3]:
                put(n, "six\n")
            if int(time.time()) == began:
                break
        else:
            sys.exit("this machine is too slow for it")
        time.sleep(1.01 - time.time() % 1)
        do()
        got = run("git", "diff", "--name-only").split()
        # what was staged is not when it comes back
        want = names if "pop" in what else names[:3]
        if [n for n in got if n != "other"] != want:
            sys.exit(f"{what}, index version {version}: git sees {got}, not {want}\nleft in {top}")
        print("ok", what, version)
shutil.rmtree(top)
