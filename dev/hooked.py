#!/usr/bin/env python3
"""Commits with hooks and signatures, by limen-git-remote and by git:

    python3 dev/hooked.py LIMEN_GIT_REMOTE [SEED [ROUNDS]]

Two repositories go through the same random commands. Each hook writes down
how it was called, what it could read and what it found; some change the
message, stage another file or say no. What the hooks saw, the commits with
their signatures, the refs, their history and the files have to be the same.
"""
import os, random, re, shutil, subprocess, sys, tempfile

tool = os.path.abspath(sys.argv[1])
seed = int(sys.argv[2]) if len(sys.argv) > 2 else 1
rounds = int(sys.argv[3]) if len(sys.argv) > 3 else 40
rng = random.Random(seed)
top = os.path.realpath(tempfile.mkdtemp(prefix="hooked"))
clock = 1700000000
env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
env.update(HOME=top, GIT_CONFIG_NOSYSTEM="1", LC_ALL="C")
sides = {"git": os.path.join(top, "git", "r"), "limen": os.path.join(top, "limen", "r")}
kind = rng.choice(["sha1", "sha1", "sha256"])

HOOK = r"""#!/bin/sh
n=$(basename "$0")
in=$(case $n in (post-rewrite) cat;; esac | tr '\n' ';')
say="$n [$*] in=$in pwd=$(basename "$PWD") IDX=$GIT_INDEX_FILE ED=$GIT_EDITOR PFX=${GIT_PREFIX-unset} RA=$GIT_REFLOG_ACTION AU=$GIT_AUTHOR_NAME/$GIT_AUTHOR_EMAIL/$GIT_AUTHOR_DATE"
say="$say head=$(git rev-parse -q --verify HEAD) st=$(git status --porcelain | tr '\n' ',')"
case $n in (commit-msg|prepare-commit-msg) say="$say msg=$(tr '\n' '|' < "$1")";; esac
[ -d .git/rebase-merge ] && say="$say rebasing"
echo "$say" >> ../log
[ -e ../no-$n ] && { echo "$n: no"; exit 1; }
[ -e ../do-$n ] || exit 0
case $n in
pre-commit|pre-merge-commit) echo more >> hooked; git add hooked;;
prepare-commit-msg) { echo "[$2] $(cat "$1")"; echo; echo "# kept "; } > ../m; cat ../m > "$1";;
commit-msg) printf '\n\n\nSigned: hook  \n' >> "$1";;
esac
exit 0
"""
HOOKS = ["pre-commit", "pre-merge-commit", "prepare-commit-msg", "commit-msg", "post-commit", "pre-rebase", "post-checkout", "post-merge", "post-rewrite"]
SIGN = r"""#!/bin/sh
cat > "$HOME/last"
[ -e "$HOME/no-sign" ] && { echo "no key" >&2; exit 2; }
printf '\n[GNUPG:] SIG_CREATED x\n' >&2
printf -- '-----BEGIN PGP SIGNATURE-----\n\n%s\n%s\n-----END PGP SIGNATURE-----\n' "$*" "$(cksum < "$HOME/last")"
"""
# a person who has something to add to each message, and has steps done otherwise
TEXT = r"""#!/bin/sh
{ echo "seen"; cat "$1"; } > "$1.new" && cat "$1.new" > "$1" && rm "$1.new"
"""
LIST = r"""#!/bin/sh
awk '/^pick/ { n++; if (n % 5 == 2) $1 = "squash"; if (n % 5 == 3) $1 = "reword"; if (n % 5 == 4) $1 = "fixup"; if (n % 5 == 0) $1 = "edit" } { print }' "$1" > "$1.new" && cat "$1.new" > "$1" && rm "$1.new"
"""
for name, text in ("gpg", SIGN), ("text", TEXT), ("list", LIST):
    with open(os.path.join(top, name), "w") as f:
        f.write(text)
    os.chmod(os.path.join(top, name), 0o755)


def run(side, *args, ok=True):
    program = tool if side == "limen" and args[0] in ("commit", "merge", "cherry-pick", "revert", "rebase", "tag", "switch") else "git"
    if program == "git" and args[0] in ("merge", "cherry-pick", "revert"):
        args = ("-c", "core.editor=true") + args
    elif program == "git" and args[-1] == "--no-edit" and "--amend" not in args:
        # git keeps its notes on the conflicts in the message then
        args = ("-c", "commit.cleanup=strip") + args
    e = dict(env, GIT_AUTHOR_DATE=f"{clock} +0100", GIT_COMMITTER_DATE=f"{clock} +0100")
    r = subprocess.run([program, *args], cwd=sides[side], env=e, capture_output=True, text=True, errors="replace", timeout=60)
    if ok and r.returncode:
        sys.exit(f"{side} {args}: {r.stdout}{r.stderr}")
    return r


def flag(name, on):
    for side in sides.values():
        path = os.path.join(os.path.dirname(side), name)
        if on:
            open(path, "w").close()
        elif os.path.exists(path):
            os.remove(path)


def put(path, text):
    for side in sides.values():
        full = os.path.join(side, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w") as f:
            f.write(text)


def state(side):
    at = sides[side]
    out = {}
    out["refs"] = run(side, "for-each-ref", "--format=%(refname) %(objectname)").stdout + run(side, "rev-parse", "HEAD", ok=False).stdout + run(side, "symbolic-ref", "-q", "HEAD", ok=False).stdout
    out["status"] = run(side, "status", "--porcelain").stdout
    out["last"] = run(side, "cat-file", "commit", "HEAD", ok=False).stdout
    out["reflog"] = run(side, "reflog", "--format=%H %gs", ok=False).stdout
    out["begun"] = " ".join(x for x in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-merge", "sequencer", "MERGE_MSG", "index.lock") if os.path.exists(f"{at}/.git/{x}"))
    # git notes a merge even where it then finds files in its way
    out["reflog"] = re.sub(r"[^\n]* updating HEAD\n", "", out["reflog"])
    log = os.path.join(os.path.dirname(at), "log")
    out["hooks"] = open(log).read().replace(at, "HERE").replace("HERE/.git/index.lock", ".git/index") if os.path.exists(log) else ""
    # git's notes for the editor, which there is none of here
    out["hooks"] = re.sub(r"\|\|# Please enter the commit message[^\n]*\|(?= rebasing|\n)", "|", out["hooks"])
    # nor are lines of a message that begin like its notes, which git shows then
    out["hooks"] = re.sub(r"\|*(\|# [^|\n]*)*\|+(?= rebasing)", "|", out["hooks"])
    if os.path.exists(log):
        os.remove(log)
    out["left"] = " ".join(x for x in os.listdir(f"{at}/.git") if x.startswith("limen"))
    return out


for side, at in sides.items():
    os.makedirs(at)
    run(side, "init", "-q", "-b", "main", "--object-format=" + kind)
    for k, v in (("user.name", "Ann O'Neil"), ("user.email", "ann@example.com"), ("advice.detachedHead", "false"), ("gpg.program", os.path.join(top, "gpg")), ("rerere.enabled", "false"), ("core.editor", os.path.join(top, "text")), ("sequence.editor", os.path.join(top, "list"))):
        run(side, "config", k, v)
    folder = f"{at}/.git/hooks"
    shutil.rmtree(folder, ignore_errors=True)
    os.makedirs(folder)

put("a", "".join(f"line {n}\n" for n in range(20)))
for side in sides:
    run(side, "add", "a")
    run(side, "commit", "-qm", "start") if side == "git" else run(side, "commit", "-m", "start")
if state("git") != state("limen"):
    sys.exit(f"seed {seed}: the first commit differs")

heads = ["main"]
done = refused = 0
for n in range(rounds):
    clock += rng.randint(1, 900)
    # which hooks there are, and what they do
    if rng.random() < 0.5:
        name = rng.choice(HOOKS)
        there = rng.random() < 0.8
        mode = rng.choice([0o755, 0o755, 0o755, 0o644])
        for side in sides.values():
            path = f"{side}/.git/hooks/{name}"
            if there:
                with open(path, "w") as f:
                    f.write(HOOK)
                os.chmod(path, mode)
            elif os.path.exists(path):
                os.remove(path)
    name = rng.choice(HOOKS)
    flag("do-" + name, rng.random() < 0.5)
    for name in HOOKS:
        flag("no-" + name, rng.random() < 0.04)
    if rng.random() < 0.2:
        sign, key = rng.choice(["true", "false"]), rng.choice(["", "ABCD"])
        for side in sides:
            run(side, "config", "commit.gpgsign", sign)
            run(side, "config", "user.signingkey", key) if key else run(side, "config", "--unset", "user.signingkey", ok=False)
    begun = state("git")["begun"]
    state("limen")
    if "sequencer" in begun:
        # git does not see that a hook staged more, and takes it for a change
        flag("do-pre-commit", False)
    line = rng.randrange(20)
    what = rng.choice(["commit", "commit", "commit", "amend", "merge", "pick", "revert", "rebase", "branch", "branch", "tag"])
    # where git stops with half of it done, limen-git-remote can go on later
    no_key = os.path.join(top, "no-sign")
    if os.path.exists(no_key):
        os.remove(no_key)
    if rng.random() < 0.05 and what in ("commit", "amend", "merge", "tag"):
        open(no_key, "w").close()
    steps = []
    marks = rng.choice([[], [], [], ["--no-verify"], ["-S"], ["-SKEY"], ["--no-gpg-sign"]])
    if begun.replace("MERGE_MSG", "").strip():
        # ends what was begun
        for path in subprocess.run(["git", "diff", "--name-only", "--diff-filter=U"], cwd=sides["git"], env=env, capture_output=True, text=True).stdout.split():
            put(path, f"put right {n}\n" + "".join(f"line {i}\n" for i in range(5, 20)))
        word = "rebase" if "rebase-merge" in begun else "cherry-pick" if "CHERRY" in begun else "revert" if "REVERT" in begun else "merge"
        if "sequencer" in begun and word == "merge":
            word = rng.choice(["cherry-pick", "revert"])
        steps.append(("add", "-A"))
        if word == "rebase" and "CHERRY_PICK_HEAD" in begun:
            # where only the commit failed git cannot go on, as it finds its own
            # changes staged; limen-git-remote can
            steps.append((word, "--abort"))
        elif word == "merge":
            steps.append(rng.choice([("commit", "--no-edit"), ("commit", "-m", "mine"), ("merge", "--abort")]))
        else:
            steps.append((word, rng.choice(["--continue", "--continue", "--continue", "--abort"])))
    elif what in ("commit", "amend"):
        text = open(sides["git"] + "/a").read().split("\n") if os.path.exists(sides["git"] + "/a") else [f"new {n}"]
        if len(text) > line:
            text[line] = f"changed {n}"
        put(rng.choice(["a", "a", f"d/f{n}"]), "\n".join(text))
        mark = rng.choice([[], ["-a"]])
        if not mark:
            steps.append(("add", "-A"))
        if what == "amend":
            steps.append(("commit", *mark, "--amend", *rng.choice([["--no-edit"], ["-m", f"again {n}"]]), *marks))
        else:
            steps.append(("commit", *mark, "-m", f"change {n}", *rng.choice([[], ["-m", "more\n# of it"]]), *marks))
    elif what == "branch":
        if rng.random() < 0.5 or len(heads) < 2:
            heads.append(f"b{n}")
            steps.append(("switch", "-q", "-c", f"b{n}", *rng.choice([[], ["HEAD~1"], ["HEAD~2"]])))
        else:
            steps.append(("switch", "-q", rng.choice(heads)))
    elif what == "merge":
        steps.append(("merge", *rng.choice([[], ["--no-ff"], ["-m", f"joined {n}"]]), *marks, rng.choice(heads)))
    elif what == "pick":
        some = run("git", "rev-list", "--no-merges", "--all").stdout.split()
        steps.append(("cherry-pick", *rng.choice([[], ["-x"]]), *[m for m in marks if m != "--no-verify"], *rng.sample(some, min(len(some), rng.choice([1, 1, 2, 3])))))
    elif what == "revert":
        some = run("git", "rev-list", "--no-merges", "-n", "5", "HEAD").stdout.split()
        steps.append(("revert", "--no-edit", *[m for m in marks if m != "--no-verify"], rng.choice(some)))
    elif what == "rebase":
        steps.append(("rebase", *rng.choice([[], [], ["--force-rebase"], ["-i"], ["-i"], ["-i"]]), *marks, *rng.choice([[rng.choice(heads)], [rng.choice(heads)], ["--onto", rng.choice(heads), "HEAD~1"], [rng.choice(heads), rng.choice(heads)]])))
    else:
        steps.append(("tag", *rng.choice([["-s"], ["-u", "OTHER"], ["-a"]]), "-m", f"tag {n}", f"t{n}"))
    for step in steps:
        got = {}
        for side in sides:
            got[side] = run(side, *step, ok=False)
        a, b = state("git"), state("limen")
        if got["git"].returncode and got["limen"].returncode and any(x in got["git"].stderr for x in ("would be overwritten", "failed to sign")):
            # git leaves a part of what it began
            for x in ("sequencer", "MERGE_MSG"):
                for out in (a, b):
                    out["begun"] = out["begun"].replace(x, "").strip()
                for at in sides.values():
                    path = f"{at}/.git/{x}"
                    if os.path.exists(path):
                        shutil.rmtree(path) if os.path.isdir(path) else os.remove(path)
        if a["begun"] == "MERGE_MSG" and b["begun"] == "" and step[0] == "rebase" and got["git"].returncode == 0:
            # a rebase of git that is over can leave this behind
            a["begun"] = ""
            os.remove(sides["git"] + "/.git/MERGE_MSG")
        same = a == b and (got["git"].returncode == 0) == (got["limen"].returncode == 0)
        if not same:
            print(f"seed {seed} ({kind}), round {n}: {' '.join(step)}")
            for side in sides:
                print(f"--- {side} {got[side].returncode}\n{got[side].stdout}{got[side].stderr}")
            for k in a:
                if a[k] != b[k]:
                    print(f"=== {k}\n--- git\n{a[k]}\n--- limen\n{b[k]}")
            sys.exit(f"left in {top}")
        if got["git"].returncode:
            refused += 1
        else:
            done += 1
shutil.rmtree(top)
print(f"seed {seed} ({kind}): {rounds} rounds the same: done {done}, refused {refused}")
