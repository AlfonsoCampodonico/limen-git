#!/usr/bin/env python3
"""Fetches and pushes with limen-git-remote over http, from a server made up
here around `git http-backend`: with a login that a helper knows, a wrong one,
none, and one that sends on to another address.

    python3 dev/over_http.py LIMEN_GIT_REMOTE
"""
import base64, http.server, os, pty, select, shutil, subprocess, sys, tempfile, threading, time

tool = os.path.abspath(sys.argv[1])
top = os.path.realpath(tempfile.mkdtemp(prefix="http"))
env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_") and not k.lower().endswith("_proxy")}
env.update(HOME=top, GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="Ann", GIT_AUTHOR_EMAIL="ann@example.com", GIT_COMMITTER_NAME="Ann", GIT_COMMITTER_EMAIL="ann@example.com", LC_ALL="C")
login = 'an"n\\:pa$$ `w"ord\\'
asked = []


class Server(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def answer(self, code, head, body=b""):
        self.send_response(code)
        for k, v in head:
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path, _, query = self.path.partition("?")
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n)
        who = self.headers.get("Authorization", "")
        asked.append((self.command, path, bool(who), n))
        if path.startswith("/old/"):
            return self.answer(301, [("Location", "/open/" + self.path[5:])])
        if path.startswith("/shut/") and who != "Basic " + base64.b64encode(login.encode()).decode():
            return self.answer(401, [("WWW-Authenticate", 'Basic realm="x"')])
        e = dict(env, GIT_PROJECT_ROOT=top, GIT_HTTP_EXPORT_ALL="1", PATH_INFO="/" + path.split("/", 2)[2], QUERY_STRING=query, REQUEST_METHOD=self.command, CONTENT_TYPE=self.headers.get("Content-Type", ""), CONTENT_LENGTH=str(n), REMOTE_USER="ann", GIT_PROTOCOL=self.headers.get("Git-Protocol", ""))
        out = subprocess.run(["git", "http-backend"], env=e, input=body, capture_output=True).stdout
        head, _, rest = out.partition(b"\r\n\r\n")
        lines = [l.split(": ", 1) for l in head.decode().split("\r\n") if l]
        code = next((int(v.split()[0]) for k, v in lines if k == "Status"), 200)
        self.answer(code, [(k, v) for k, v in lines if k != "Status"], rest)

    do_POST = do_GET


def run(cwd, *cmd, ok=True):
    r = subprocess.run(cmd, cwd=cwd, env=dict(env, PWD=cwd), capture_output=True, text=True, timeout=60)
    if ok and r.returncode:
        sys.exit(f"{cmd} in {cwd}: {r.stderr}\nleft in {top}")
    return r


def check(what, yes, more=""):
    if not yes:
        sys.exit(f"{what}: not so\n{more}\n{asked}\nleft in {top}")
    print("ok", what)


server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Server)
threading.Thread(target=server.serve_forever, daemon=True).start()
at = f"http://127.0.0.1:{server.server_port}"

run(top, "git", "init", "-q", "--bare", "-b", "main", "up.git")
up = os.path.join(top, "up.git")
run(up, "git", "config", "http.receivepack", "true")
work = os.path.join(top, "work")
run(top, "git", "clone", "-q", up, work)
run(work, "git", "checkout", "-q", "-B", "main")
for i in range(3):
    with open(os.path.join(work, "a"), "a") as f:
        f.write(f"line {i}\n" * 200)
    run(work, "git", "add", "a")
    run(work, "git", "commit", "-q", "-m", f"change {i}")
head = lambda d, name: run(d, "git", "rev-parse", "-q", "--verify", name, ok=False).stdout.strip()

helper = os.path.join(top, "helper")
user, secret = login.split(":", 1)


def says(text):
    with open(helper, "w") as f:
        f.write("#!/bin/sh\n[ \"$1\" = get ] || exit 0\ncat >> \"$0.asked\"\ncat <<'END'\n" + text + "END\n")
    os.chmod(helper, 0o755)


run(work, "git", "remote", "set-url", "origin", at + "/shut/up.git")
r = run(work, tool, "push", "-u", "origin", "main", ok=False)
check("no login, no push", r.returncode == 1 and "wants a login" in r.stderr, r.stderr)
run(work, "git", "config", "credential.helper", helper)
says("username=ann\npassword=no\n")
r = run(work, tool, "push", "-u", "origin", "main", ok=False)
check("a wrong login is refused", r.returncode == 1 and "wants a login" in r.stderr and not head(up, "main"), r.stderr)
says(f"username={user}\npassword={secret}\n")
asked.clear()
r = run(work, tool, "push", "-u", "origin", "main")
check("a push with a login", head(up, "main") == head(work, "main") == head(work, "origin/main"), r.stderr)
check("the pack is sent once", sum(1 for a in asked if a[0] == "POST") == 1)
check("the helper is told where", f"host=127.0.0.1:{server.server_port}" in open(helper + ".asked").read())
check("the secret is not left behind", run(work, "grep", "-rlF", secret, ".git", ok=False).returncode == 1)

# one that is called by a name alone, with one for another place beside it
os.mkdir(os.path.join(top, "bin"))
shutil.copy(helper, os.path.join(top, "bin/git-credential-made-up"))
with open(os.path.join(top, "bin/git-credential-made-up")) as f:
    text = f.read().replace('[ "$1" = get ]', '[ "$1,$2" = "--as=a b,get" ]')
with open(os.path.join(top, "bin/git-credential-made-up"), "w") as f:
    f.write(text)
env["PATH"] = os.path.join(top, "bin") + ":" + env["PATH"]
run(work, "git", "config", "credential.helper", "made-up --as='a b'")
run(work, "git", "config", "credential.https://example.com.helper", "/bin/false")
r = run(work, tool, "push", "origin", "main:refs/heads/by-name")
check("a helper by its name", head(up, "by-name") == head(work, "main"), r.stderr)

for way, name in (("shut", "with a login"), ("open", "without one"), ("old", "sent on")):
    d = os.path.join(top, way)
    run(top, "git", "init", "-q", d)
    run(d, "git", "config", "credential.helper", helper)
    run(d, "git", "remote", "add", "origin", f"{at}/{way}/up.git")
    r = run(d, tool, "fetch")
    check(f"a fetch {name}", head(d, "origin/main") == head(up, "main") and run(d, "git", "fsck").returncode == 0, r.stderr)
    r = run(d, tool, "push", "origin", f"origin/main:refs/heads/{way}")
    check(f"a push {name}", head(up, way) == head(up, "main"), r.stderr)
run(top, "git", "config", "--global", "credential.helper", helper)
for n, way in enumerate(("shut", "open", "old")):
    d = os.path.join(top, f"clone{n}")
    r = run(top, tool, "clone", f"{at}/{way}/up.git", d)
    check(f"a clone, {way}", head(d, "HEAD") == head(up, "main") and run(d, "git", "status", "--porcelain=v2", "--branch").stdout.count("\n") == 4 and run(d, "git", "fsck").returncode == 0, r.stderr)
    r = run(top, tool, "clone", "--depth=1", f"{at}/{way}/up.git", d + "short")
    check("cut short", run(d + "short", "git", "rev-list", "--count", "HEAD").stdout == "1\n", r.stderr)
    r = run(d + "short", tool, "pull")
    check("a pull there", "up to date" in r.stdout, r.stderr)
run(top, "git", "init", "-q", "--bare", "-b", "trunk", "--object-format=sha256", "none256.git")
r = run(top, tool, "clone", at + "/open/none256.git")
check("a clone of an empty one with SHA-256", run(top + "/none256", "git", "symbolic-ref", "HEAD").stdout == "refs/heads/trunk\n" and run(top + "/none256", "git", "rev-parse", "--show-object-format").stdout == "sha256\n", r.stderr)
r = run(top, tool, "clone", f"http://{user}:nope@127.0.0.1:{server.server_port}/shut/up.git", "bad", ok=False)
check("a clone that is refused leaves nothing", r.returncode == 1 and not os.path.exists(top + "/bad") and "nope" not in r.stderr, r.stderr)
with open(os.path.join(work, "a"), "a") as f:
    f.write("one more\n")
run(work, "git", "commit", "-q", "-am", "one more")
run(work, tool, "push", "origin", "main")
r = run(top + "/clone0", tool, "pull")
check("a pull with a login", head(top + "/clone0", "HEAD") == head(work, "main") and "Fast-forward" in r.stdout, r.stderr)
r = run(work, tool, "fetch", at + "/open/none.git", ok=False)
check("one that is not there", r.returncode == 1 and "404" in r.stderr, r.stderr)

# asked for: by a program, and at the terminal
run(top, "git", "config", "--global", "--unset", "credential.helper")
store = os.path.join(top, "keeps")
with open(store, "w") as f:
    f.write('#!/bin/sh\n[ "$1" = store ] && cat >> "$0.kept"\nexit 0\n')
os.chmod(store, 0o755)
run(top, "git", "config", "--global", "credential.helper", store)
ask = os.path.join(top, "asker")
with open(ask, "w") as f:
    f.write("#!/bin/sh\nprintf '%s\\n' \"$1\" >> \"$0.asked\"\ncase \"$1\" in User*) cat <<'END'\n" + user + "\nEND\n;; *) cat <<'END'\n" + secret + "\nEND\n;; esac\n")
os.chmod(ask, 0o755)
env["TMPDIR"] = os.path.join(top, "tmp")
os.mkdir(env["TMPDIR"])


def gone():
    for _ in range(100):
        if not os.listdir(env["TMPDIR"]) and not [n for _, _, names in os.walk(top) for n in names if n.startswith("limen_")]:
            return True
        time.sleep(0.05)
    return False


env["GIT_ASKPASS"] = ask
r = run(top, tool, "clone", at + "/shut/up.git", "asked")
host = f"127.0.0.1:{server.server_port}"
check("a clone that asks a program", head(top + "/asked", "HEAD") == head(up, "main"), r.stderr)
check("asked once, in git's words", open(ask + ".asked").read() == f"Username for 'http://{host}': \nPassword for 'http://{user}@{host}': \n", open(ask + ".asked").read())
check("nothing of it is left", gone())
check("the helper keeps the login", open(store + ".kept").read() == f"protocol=http\nhost={host}\nusername={user}\npassword={secret}\n\n", open(store + ".kept").read())
del env["GIT_ASKPASS"]


def typed(lines, *cmd, more={}):
    pid, fd = pty.fork()
    if pid == 0:
        os.chdir(top)
        os.execve(tool, [tool, *cmd], dict(env, PWD=top, **more))
    seen, lines = b"", list(lines)
    while True:
        try:
            if not select.select([fd], [], [], 30)[0]:
                sys.exit(f"stuck after {seen}")
            part = os.read(fd, 4096)
        except OSError:
            break
        if not part:
            break
        seen += part
        if lines and seen.rstrip(b" ").endswith(b"':"):
            time.sleep(0.1)
            os.write(fd, lines.pop(0).encode() + b"\n")
    return os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]), seen.decode()


os.remove(store + ".kept")
code, seen = typed([user, secret], "clone", at + "/shut/up.git", "typed")
check("a clone that asks at the terminal", code == 0 and head(top + "/typed", "HEAD") == head(up, "main"), seen)
check("the name is seen, the secret is not", user in seen and secret not in seen and secret[:6] not in seen, seen)
check("nothing of that is left", gone() and os.path.exists(store + ".kept"))
os.remove(store + ".kept")
code, seen = typed([user, "wrong"], "clone", at + "/shut/up.git", "typed2")
check("a wrong one typed", code == 1 and "does not take this login" in seen and gone() and not os.path.exists(store + ".kept"), seen)
code, seen = typed([], "clone", at + "/shut/up.git", "typed3", more={"GIT_TERMINAL_PROMPT": "0"})
check("not asked when that is off", code == 1 and "wants a login" in seen and "Username" not in seen, seen)
server.shutdown()
shutil.rmtree(top)
