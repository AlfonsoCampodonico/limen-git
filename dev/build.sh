#!/bin/sh
# Makes build/limen-git, which can read the folder it is started in and
# nothing else.
set -e
cd "$(dirname "$0")/.."
mkdir -p build
limen build limen_git.lmn --grant fs=.:ro -o build/limen-git
