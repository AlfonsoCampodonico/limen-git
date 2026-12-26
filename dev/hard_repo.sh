#!/bin/sh
# Makes a small repository of what is awkward to read, for dev/compare.py:
#   sh dev/hard_repo.sh DIR [sha256]
set -e
mkdir "$1"
cd "$1"
git init -q -b main --object-format="${2:-sha1}"
git config user.name "Ana Núñez"
git config user.email ana@example.com
git config commit.gpgsign false
git config gc.auto 0
seq 1 200 > lines
printf 'no line break at the end' > open
printf 'a\0b\n' > binary
printf 'x\n' > 'with space'
printf 'x\n' > 'ñandú "quoted"'
: > empty
ln -s lines link
mkdir -p src/deep/er src-b src.c
echo 'fn main() {}' > src/a.lmn; echo b > src/deep/er/b; echo c > src-b/c; echo d > src.c/d; echo s > src.d
printf '*.log\n!keep.log\n/out/\nbuild/\n' > .gitignore
git add -A
GIT_AUTHOR_DATE='1700000000 -0330' git commit -q -m 'First

  With an indented line,	a tab and trailing spaces   


and two empty lines.

'
seq 1 200 | sed 's/^5$/five/; s/^12$/twelve/; s/^100$//; 150d' > lines
printf 'no line break at the end\nand now two' > open
printf 'a\0c\n' > binary
rm src/deep/er/b; ln -sf open link; rm src.d; ln -s lines src.d
printf 'y\n' > 'with space'; printf 'y\n' > 'ñandú "quoted"'
git add -A; git commit -q -m 'A subject that
goes on on a second line'
git repack -adq
git checkout -q -b side HEAD~1
seq 1 200 | sed 's/^5$/cinco/' > lines; echo side > side; git add -A; git commit -q -m side
git checkout -q main
echo more > more; git add -A; git commit -q --allow-empty-message -m ''
git merge -q --no-edit -s ours side
git tag -a -m 'a tag' v1
git pack-refs --all
chmod +x more; git commit -qam 'Can be run'
# a conflict, and what is staged, changed and new
git checkout -q -b other HEAD~1; echo theirs > more; git commit -qam theirs
git checkout -q main; echo ours > more; git commit -qam ours
git merge other > /dev/null 2>&1 || true
echo new > src/new; git add src/new; echo newer >> src/new
echo later > later; git add -N later
rm src-b/c; echo z >> empty; git rm -q --cached src.c/d
rm open; ln -s lines open
mkdir -p out build/x src/out fresh/deep only
echo x > out/a; echo x > build/x/a; echo x > src/out/a; echo x > fresh/deep/a; echo x > only/a.log
echo x > a.log; echo x > keep.log; echo '/fresh/' > src/.gitignore; echo '*' > fresh/deep/.gitignore
mkdir fresh/not; echo x > fresh/not/b; git init -q nested; mkdir void
touch -d '2001-01-01' lines
