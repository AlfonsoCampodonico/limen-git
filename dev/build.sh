#!/bin/sh
# Makes build/limen-git. It may read and write files, as git may, and read a
# few variables; it cannot reach the network or start a program. Commands that
# only show something give up the right to write before they begin.
set -e
cd "$(dirname "$0")/.."
mkdir -p build
set --
for name in HOME XDG_CONFIG_HOME GIT_CONFIG_GLOBAL GIT_CONFIG_NOSYSTEM EMAIL \
    GIT_AUTHOR_NAME GIT_AUTHOR_EMAIL GIT_AUTHOR_DATE GIT_COMMITTER_NAME GIT_COMMITTER_EMAIL GIT_COMMITTER_DATE; do
    set -- "$@" --grant "env=$name"
done
"${LIMEN:-limen}" build limen_git.lmn --grant fs=. --grant folder=disk=/ "$@" -o build/limen-git
