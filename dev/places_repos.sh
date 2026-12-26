#!/bin/sh
# Makes repositories whose git data is not simply in `.git`, for
# dev/compare.py, and prints the folders to compare in:
#   sh dev/places_repos.sh DIR [sha256]
set -e
mkdir "$1"
cd "$1"
top=$(pwd -P)
exec 3>&1 1>&2
export GIT_CONFIG_COUNT=6 GIT_CONFIG_KEY_0=user.name GIT_CONFIG_VALUE_0=A GIT_CONFIG_KEY_1=user.email GIT_CONFIG_VALUE_1=a@example.com
export GIT_CONFIG_KEY_2=init.defaultBranch GIT_CONFIG_VALUE_2=main GIT_CONFIG_KEY_3=protocol.file.allow GIT_CONFIG_VALUE_3=always
export GIT_CONFIG_KEY_4=commit.gpgsign GIT_CONFIG_VALUE_4=false GIT_CONFIG_KEY_5=advice.detachedHead GIT_CONFIG_VALUE_5=false
export GIT_DEFAULT_HASH="${2:-sha1}"

fill() { (cd "$1"; mkdir -p src/deep; seq 1 50 > lines; echo a > src/a; echo b > src/deep/b; echo '*.log' > .gitignore; git add -A; git commit -qm 'First'; echo c >> src/a; git commit -qam 'Second'); }
stir() { (cd "$1"; echo changed >> lines; echo staged > src/new; git add src/new; echo untracked > other; echo x > x.log; rm src/deep/b); }

# linked worktrees: with changes, on no branch, locked, gone, in the
# repository itself, with a space, and one with a relative link
git init -q main; fill main; echo '/hidden' > main/.git/info/exclude
cd main
git worktree add -q -b side ../side; git worktree add -q --detach ../loose HEAD~1
git worktree add -q -b feature/long ../locked; git worktree lock --reason 'on a stick' ../locked
git worktree add -q -b quiet ../quiet; git worktree lock ../quiet
git worktree add -q -b gone ../gone; rm -rf ../gone
git worktree add -q -b inner inner; git worktree add -q -b space '../with space'
git worktree add -q -b relative ../relative
printf 'gitdir: ../main/.git/worktrees/relative\n' > ../relative/.git
git pack-refs --all; git gc -q
cd ..
stir side; (cd side; echo s > hidden; git commit -qm 'Only here'; git update-ref refs/worktree/mine HEAD; git update-ref refs/bisect/bad HEAD~1; echo y > z; git add z)
stir relative; stir main
printf '%s\n' main side loose locked main/inner 'with space' relative main/src/deep side/src >&3

# a repository of its own with worktrees beside it, and one in a file's place
git clone -q --bare main bare.git; git -C bare.git worktree add -q ../from-bare side; stir from-bare
mkdir hub; git clone -q --bare main hub/.bare; echo 'gitdir: ./.bare' > hub/.git; git -C hub worktree add -q one side; stir hub/one
printf '%s\n' bare.git from-bare hub hub/one main/.git >&3

# submodules: as they were, at another commit, changed, with a new file, with
# something staged, never fetched, gone, told not to look, and one in another
git init -q lib; fill lib; git init -q leaf; fill leaf
git -C lib submodule add -q "$top/leaf" leaf; git -C lib commit -qm 'A leaf'
git init -q super; fill super; cd super
for m in same moved edited fresh staged empty lost 'all of it' dirty untracked nested both staged2 file; do git submodule add -q --name "the $m" "$top/lib" "mods/$m"; done
git config -f .gitmodules 'submodule.the all of it.ignore' all; git config -f .gitmodules submodule.'the dirty'.ignore dirty
git config submodule.'the untracked'.ignore untracked
git add -A; git commit -qm 'Submodules'; git submodule update -q --init --recursive
git -C mods/moved checkout -q HEAD~1; echo x >> mods/edited/lines; echo x > mods/fresh/new; echo x > mods/fresh/x.log
echo x > mods/staged/new; git -C mods/staged add new
git submodule deinit -q -f mods/empty; rm -rf mods/lost
git -C 'mods/all of it' checkout -q HEAD~1
echo x > mods/dirty/new; echo x >> mods/dirty/lines; echo x > mods/untracked/new
echo x >> mods/nested/leaf/lines
git -C mods/both checkout -q HEAD~1; echo x >> mods/both/lines
git -C mods/staged2 checkout -q HEAD~1; git add mods/staged2; git update-index --cacheinfo "160000,$(git -C ../lib rev-parse HEAD~1),mods/all of it"
rm -rf mods/file; echo x > mods/file
cd ..
printf '%s\n' super super/mods/edited super/mods/nested/leaf super/mods/moved super/mods >&3

# a worktree with submodules of its own
git -C super worktree add -q ../super-side; git -C super-side submodule update -q --init mods/same mods/edited; echo x >> super-side/mods/edited/lines
printf '%s\n' super-side super-side/mods/edited >&3
# before the first commit
git init -q fresh; (cd fresh; echo a > a; git add a; git worktree list > /dev/null)
echo fresh >&3
