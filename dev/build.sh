#!/bin/sh
# Makes build/limen-git and build/limen-git-remote. The first may read and write
# files, as git may, and read a few variables; it cannot reach the network or
# start a program. Commands of it that only show something give up the right to
# write before they begin. The second, for `clone`, `fetch`, `pull` and
# `push`, and for commits with hooks and signing, starts curl, ssh, hooks, gpg,
# git-lfs and what git is set up to ask for a login.
set -e
cd "$(dirname "$0")/.."
mkdir -p build
set --
for name in HOME XDG_CONFIG_HOME GIT_CONFIG_GLOBAL GIT_CONFIG_NOSYSTEM EMAIL \
    GIT_AUTHOR_NAME GIT_AUTHOR_EMAIL GIT_AUTHOR_DATE GIT_COMMITTER_NAME GIT_COMMITTER_EMAIL GIT_COMMITTER_DATE; do
    set -- "$@" --grant "env=$name"
done
"${LIMEN:-limen}" build limen_git.lmn --grant fs=. --grant folder=disk=/ "$@" -o build/limen-git
for name in USER LOGNAME TMPDIR SSH_AUTH_SOCK GIT_SSH GIT_SSH_COMMAND SSH_ASKPASS DISPLAY \
    GH_TOKEN GITHUB_TOKEN GH_CONFIG_DIR http_proxy https_proxy HTTPS_PROXY ALL_PROXY all_proxy \
    GNUPGHOME GPG_TTY GIT_ASKPASS GIT_TERMINAL_PROMPT GIT_SEQUENCE_EDITOR GIT_EDITOR VISUAL EDITOR TERM LANG LC_ALL LC_CTYPE SHELL \
    NO_PROXY no_proxy CURL_CA_BUNDLE SSL_CERT_FILE SSL_CERT_DIR; do
    set -- "$@" --grant "env=$name"
done
"${LIMEN:-limen}" build limen_git_remote.lmn --grant fs=/ --grant 'exec=*' --grant 'net=*' "$@" -o build/limen-git-remote
