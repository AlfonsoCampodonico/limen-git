#!/usr/bin/env python3
"""An editor at a terminal, started by an interactive rebase:

    python3 dev/editor.py LIMEN_GIT_REMOTE

It has to have the terminal, and to be alone in hearing Ctrl-C there. Works in
a new temporary folder.
"""
import os, pty, select, shutil, subprocess, sys, tempfile, time

tool = os.path.abspath(sys.argv[1])
top = os.path.realpath(tempfile.mkdtemp(prefix="editor"))
at = os.path.join(top, "r")
os.mkdir(at)
env = dict({k: v for k, v in os.environ.items() if not k.startswith("GIT_")}, HOME=top, GIT_CONFIG_NOSYSTEM="1", TERM="xterm")


def git(*a):
    return subprocess.run(["git", *a], cwd=at, env=env, check=True, capture_output=True, text=True).stdout


git("init", "-q", "-b", "main")
git("config", "user.name", "Ann")
git("config", "user.email", "ann@example.com")
for n in range(4):
    with open(os.path.join(at, f"f{n}"), "w") as f:
        f.write("x")
    git("add", "-A")
    git("commit", "-qm", f"c{n}")
editor = os.path.join(top, "editor")
with open(editor, "w") as f:
    f.write("""#!/usr/bin/env python3
import os, signal, sys
heard = []
signal.signal(signal.SIGINT, lambda *a: heard.append(1))
print("BEGUN", sys.stdin.isatty(), sys.stdout.isatty(), os.tcgetpgrp(0) == os.getpgrp(), flush=True)
line = sys.stdin.readline().strip()
text = open(sys.argv[1]).read()
open(sys.argv[1], "w").write(text.replace("pick", "reword", 1) if "pick " in text else line + "\\n")
print("READ", line, len(heard), flush=True)
""")
os.chmod(editor, 0o755)
pid, fd = pty.fork()
if pid == 0:
    os.chdir(at)
    os.execve(tool, [tool, "rebase", "-i", "HEAD~2"], dict(env, GIT_EDITOR=editor))
seen = b""


def until(word):
    global seen
    end = time.time() + 20
    while word not in seen:
        if time.time() > end:
            sys.exit(f"{word} never came: {seen.decode()}\nleft in {top}")
        if select.select([fd], [], [], 0.2)[0]:
            try:
                seen += os.read(fd, 4096)
            except OSError:
                sys.exit(f"it ended before {word}: {seen.decode()}\nleft in {top}")
    seen = seen[seen.index(word) + len(word):]


until(b"BEGUN True True True")
os.write(fd, b"\x03")
time.sleep(0.5)
os.write(fd, b"one\n")
until(b"READ one 1")
until(b"BEGUN True True True")
os.write(fd, b"new words\n")
until(b"READ new words 0")
until(b"Successfully rebased")
code = os.waitpid(pid, 0)[1]
titles = git("log", "--format=%s").split("\n")[:4]
if code or titles != ["c3", "new words", "c1", "c0"] or git("status", "--porcelain"):
    sys.exit(f"ended with {code}, {titles}, {git('status')}\nleft in {top}")
shutil.rmtree(top)
print("an editor at a terminal works")
