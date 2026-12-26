#!/bin/sh
# Makes build/limen-git, which can read files and do nothing else. It looks
# outside the folder it is started in only for a repository that is there.
set -e
cd "$(dirname "$0")/.."
mkdir -p build
limen build limen_git.lmn --grant fs=.:ro --grant folder=disk=/:ro -o build/limen-git
