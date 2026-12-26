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
mkdir -p here/a here/b turned gone/deep; echo 1 > here/a/1; echo 2 > here/b/2; echo 3 > turned/3; echo 4 > gone/deep/4; echo 5 > solid; echo 6 > run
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
# files that move: as they are, changed, all with one name, and too little alike
mkdir -p old/x old/y one
seq 1 40 > old/x/same; seq 2 50 > old/y/same; seq 100 160 > old/part; seq 300 340 > old/half; seq 500 540 > old/less
printf 'one\r\ntwo\r\nthree\r\nfour\r\nfive\r\n' > old/crlf; head -c 3000 /dev/zero | tr '\0' a > old/long; printf 'a\0%s' "$(seq 1 90)" > old/bin
: > old/void; ln -s part old/ln; seq 700 760 > 'old/a name'; seq 1 9 | tr -d '\n' > old/tail; seq 900 930 > one/twin; cp one/twin one/twin2
git add -A; git commit -qm 'Files to move'
mkdir new; git mv old/x new/x; git mv old/y new/y; echo z >> new/x/same; seq 2 45 > new/y/same
seq 100 150 > new/other; seq 300 320 > new/half; seq 500 505 > new/less; rm old/part old/half old/less
printf 'one\ntwo\nthree\nfour\nsix\n' > new/unix; (cat old/long; echo b) > new/longer; (cat old/bin; echo b) > new/bin; rm old/crlf old/long old/bin
mv old/void new/empty; mv old/ln new/link; mv 'old/a name' 'new/ñ name'; echo 9 >> 'new/ñ name'; (cat old/tail; printf 0) > new/end; rm old/tail
mv one/twin new/b; mv one/twin2 new/twin2; chmod +x new/b
git add -A; git commit -qm 'Files that moved'
# a conflict, and what is staged, changed and new
git checkout -q -b other HEAD~1; echo theirs > more; git commit -qam theirs
git checkout -q main; echo ours > more; git commit -qam ours
git merge other > /dev/null 2>&1 || true
git mv new/half moved; echo 1 >> moved; git add moved; git mv 'new/ñ name' 'to move'; echo new > src/new; git add src/new; echo newer >> src/new
echo later > later; git add -N later
rm src-b/c; echo z >> empty; git rm -q --cached src.c/d
rm open; ln -s lines open
mkdir -p out build/x src/out fresh/deep only
echo x > out/a; echo x > build/x/a; echo x > src/out/a; echo x > fresh/deep/a; echo x > only/a.log
echo x > a.log; echo x > keep.log; echo '/fresh/' > src/.gitignore; echo '*' > fresh/deep/.gitignore
mkdir fresh/not; echo x > fresh/not/b; git init -q nested; mkdir void
touch -t 200101010000 lines
mv new/unix came; git add -N came; echo seven >> came
# a folder that is now a link or a file, a file that is a folder, and a mode
mv here/a here/c; ln -s c here/a; rm -r turned; echo x > turned; rm -r gone/deep
rm solid; mkdir solid; echo x > solid/x; chmod +x run
