#!/bin/sh
# Has limen-git commit where a person's settings, hooks or attributes matter,
# and holds what comes of it against git, or sees that it refuses:
#   sh dev/choices_repo.sh LIMEN_GIT
# All of it is in a new temporary folder, which is removed at the end.
set -e
tool=$(cd "$(dirname "$1")" && pwd)/$(basename "$1")
top=$(mktemp -d); cd "$top"; top=$(pwd -P)
trap 'rm -rf "$top"' EXIT
export HOME="$top/home" GIT_CONFIG_NOSYSTEM=1 GIT_COMMITTER_DATE='1700000000 +0000' GIT_AUTHOR_DATE='1700000000 +0000'
unset XDG_CONFIG_HOME EMAIL GIT_CONFIG_GLOBAL GIT_CONFIG_COUNT GIT_AUTHOR_NAME GIT_AUTHOR_EMAIL GIT_COMMITTER_NAME GIT_COMMITTER_EMAIL || true
mkdir -p home work/a other

say() { echo "ok        $1"; }
fail() { echo "FAILED    $1"; exit 1; }
refuses() { what=$1; words=$2; shift 2; if out=$("$tool" "$@" 2>&1); then fail "$what: should have refused"; fi; case $out in *"$words"*) say "$what" ;; *) fail "$what: $out" ;; esac; }
who() { git log -1 --format='%an <%ae> %cn <%ce>'; }

git init -q -b main work/a; cd work/a; echo a > a
"$tool" add a
refuses 'nobody is known' 'does not know who you are' commit -m x
"$tool" switch -c nobody > /dev/null && "$tool" switch -c main > /dev/null && say 'but may switch' || fail 'may not switch'

# who a person is by the folder a repository is in
cat > "$HOME/.gitconfig" <<X
[user]
	name = Home
	email = home@example.com
[includeIf "gitdir:~/../work/"]
	path = work.inc
[includeIf "gitdir:/elsewhere/"]
	path = no.inc
[includeIf "onbranch:main"]
	path = branch.inc
X
printf '[user]\n\tname = Work # not this\n' > "$HOME/work.inc"
printf '[user]\n\tname = No\n' > "$HOME/no.inc"
printf '[committer]\n\temail = "branch@example.com"\n' > "$HOME/branch.inc"
sed -i.bak "s|~/../work/|$top/work/|" "$HOME/.gitconfig"
"$tool" commit -m one > /dev/null; mine=$(who); git commit -q --amend --reset-author --no-edit
[ "$mine" = "$(who)" ] && [ "$mine" = 'Work <home@example.com> Work <branch@example.com>' ] && say 'who by folder and branch' || fail "$mine, and git: $(who)"
mkdir -p "$HOME/.config/git"; printf '[user]\n\temail = xdg@example.com\n\tname = Xdg\n' > "$HOME/.config/git/config"
git config author.name Own; echo b >> a; "$tool" commit -am two > /dev/null; mine=$(who); git commit -q --amend --reset-author --no-edit
[ "$mine" = "$(who)" ] && say 'who by the repository' || fail "$mine, and git: $(who)"
echo b >> a; "$tool" add -u; GIT_AUTHOR_NAME='Env, ' EMAIL=no "$tool" commit -m three > /dev/null
[ "$(who)" = 'Env <home@example.com> Work <branch@example.com>' ] && say 'who by the environment' || fail "$(who)"

# what git would do and this does not
echo c >> a; "$tool" add a
printf '#!/bin/sh\nexit 1\n' > .git/hooks/pre-commit; chmod +x .git/hooks/pre-commit
refuses 'a hook' 'the hook pre-commit' commit -m x
"$tool" commit --no-verify -m 'past the hook' > /dev/null && say 'past the hook'; rm .git/hooks/pre-commit
git config commit.gpgsign true; echo d >> a; refuses 'signing' 'sign this' commit -am x
"$tool" commit --no-gpg-sign -am 'not signed' > /dev/null && say 'not signed'; git config commit.gpgsign false
git checkout -q -b other HEAD~1; echo other > a; git commit -qam other; git merge main > /dev/null 2>&1 || true
refuses 'a conflict' 'there are conflicts' commit -am x
echo solved > a; "$tool" add a; [ -z "$(git ls-files -u)" ] && say 'a conflict staged' || fail 'the conflict stayed'
git commit -qm merged; refuses 'nothing' 'nothing is staged' commit -m x
mkdir .git/index.lock; echo e >> a; refuses 'a lock' 'another git' add a; rmdir .git/index.lock
"$tool" add a; [ ! -e .git/index.lock ] && say 'no lock left' || fail 'a lock was left'

# what git changes in files before it keeps them
printf 'a\r\nb\r\n' > dos; "$tool" add dos; [ "$(git cat-file -s :dos)" = 6 ] && say 'line ends as they are' || fail 'line ends'
git config core.autocrlf input; printf 'a\r\nb\n' > new; "$tool" add new; [ "$(git cat-file -s :new)" = 4 ] && say 'line ends that change' || fail 'line ends that change'
git config core.safecrlf true; printf 'a\r\n' > newer; refuses 'and are not to' 'core.safecrlf' add newer; git config --unset core.safecrlf; rm newer; git rm -qf new; printf 'c\r\n' >> dos
printf 'a\r\n\0' > bin; "$tool" add bin && say 'binary is left alone'; git config core.autocrlf false
echo '*.big filter=odd diff=odd merge=odd -text' > .gitattributes; echo x > x.big
"$tool" add x.big && say 'a filter that nobody set'; git rm -qf x.big; echo x > x.big
git config filter.odd.clean cat; refuses 'a filter' 'filter `odd`' add x.big; "$tool" add .gitattributes && "$tool" commit -m attributes > /dev/null
refuses 'a file in a folder that is no part of it' 'outside the repository' add "$top/other/x"
refuses 'its own data' "is git's own" add .git/config
git init -q nested; (cd nested; echo n > n; git add n; git commit -qm n); refuses 'a repository in it' 'repository of its own' add nested
git config --unset core.autocrlf; rm -rf nested

# what a person ignores everywhere
rm x.big; printf '.DS_Store\n*.swp\n' > "$HOME/.config/git/ignore"; echo x > .DS_Store; echo x > a.swp; echo '!a.swp' > .gitignore
"$tool" status > ../mine; git status --porcelain > ../git; cmp ../mine ../git && say 'ignored everywhere, in status'
refuses 'ignored everywhere, by name' 'left out' add .DS_Store
"$tool" add -A; [ "$(git diff --cached --name-only | tr '\n' ' ')" = '.gitignore a.swp dos ' ] && say 'and in add' || fail "$(git diff --cached --name-only)"
printf 'a.swp\n' > "$HOME/mine"; rm .gitignore; git config core.excludesFile '~/mine'; git reset -q
"$tool" status > ../mine; git status --porcelain > ../git; cmp ../mine ../git && say 'by core.excludesFile'
git config --unset core.excludesFile; rm .DS_Store a.swp; echo x > x.big

# worktrees
git add -f x.big 2> /dev/null; git commit -qm big; refuses 'a filter in a worktree' 'filter `odd`' worktree add ../b
[ ! -e ../b ] && [ -z "$(git worktree list | sed 1d)" ] && [ -z "$(git branch --list b)" ] && say 'nothing left of it' || fail 'something was left'
rm x.big .gitattributes; git commit -qam none
printf '#!/bin/sh\n' > .git/hooks/post-checkout; chmod +x .git/hooks/post-checkout
refuses 'the hook of a worktree' 'post-checkout' worktree add ../b; "$tool" worktree add --no-verify ../b > /dev/null && say 'past it'
[ -z "$(git -C ../b status --porcelain)" ] || fail 'the worktree has changes'
refuses 'from inside' 'no worktree' worktree remove ../c
# another repository's worktree, of the same name, where this one had its own
rm -rf ../b; git init -q ../second; git -C ../second commit -q --allow-empty -m one; git -C ../second worktree add -q ../b
echo mine > ../b/mine; refuses 'the worktree of another' 'other git data' worktree remove --force ../b
[ -e ../b/mine ] && [ -e .git/worktrees/b ] && git -C ../b status > /dev/null && say 'both left as they were' || fail 'something is gone'
rm -rf ../b; "$tool" worktree remove ../b && [ ! -e .git/worktrees/b ] && [ -e ../second/.git/worktrees/b ] && say 'forgotten once gone'

# branches, and going between them
rm -rf ../b; git worktree prune; git branch elsewhere; git worktree add -q ../b elsewhere
refuses 'a branch in another worktree' 'can only be in one' switch --no-verify elsewhere
refuses 'removing one that is in use' 'elsewhere' branch -D elsewhere
refuses 'the hook of a switch' 'post-checkout' switch -c next
"$tool" switch --no-verify -c next > /dev/null && [ "$(git branch --show-current)" = next ] && say 'past that one too'
rm .git/hooks/post-checkout; echo theirs > new; git add new; git commit -qm new; "$tool" switch main > /dev/null 2>&1 || "$tool" switch master > /dev/null
echo mine > new; refuses 'a file in the way' 'not in git' switch next
[ "$(cat new)" = mine ] && [ ! -e .git/index.lock ] && say 'left as it was' || fail 'it was written over'; rm new
refuses 'a branch with commits of its own' 'not in HEAD' branch -d next
git switch -q next; echo x > x.big; echo '*.big filter=odd' > .gitattributes; git add -f . 2> /dev/null; git commit -qm big; git switch -q -
refuses 'a filter in a switch' 'filter `odd`' switch next; [ ! -e x.big ] && [ ! -e new ] && say 'with nothing written'
printf '#!/bin/sh\n' > .git/hooks/commit-msg; chmod +x .git/hooks/commit-msg
git switch -qc aside; git commit -q --no-verify --allow-empty -m aside; git switch -q -; git commit -q --no-verify --allow-empty -m on
refuses 'the hook of a merge' 'commit-msg' merge aside; rm .git/hooks/commit-msg
refuses 'a merge that is no fast-forward' 'different ways' merge --ff-only aside
"$tool" merge aside > /dev/null && say 'a merge'
touch .git/CHERRY_PICK_HEAD; refuses 'an unfinished pick' 'not finished' switch next; rm .git/CHERRY_PICK_HEAD

# Git LFS
if command -v git-lfs > /dev/null; then
  git lfs install --local > /dev/null; git config filter.odd.clean ''; git config --unset filter.odd.clean
  echo '*.lfs filter=lfs diff=lfs merge=lfs -text' > .gitattributes; printf 'large\0' > a.lfs
  "$tool" add .gitattributes a.lfs; [ "$(git lfs ls-files -n)" = a.lfs ] && git lfs fsck > /dev/null && say 'Git LFS'  || fail 'Git LFS'
  [ -z "$("$tool" status | grep -v '^A')" ] || fail "$("$tool" status)"
  "$tool" commit -m lfs > /dev/null && say 'past its hooks, which have nothing to do'
  "$tool" worktree add ../large > /dev/null; cmp a.lfs ../large/a.lfs && [ -z "$(git -C ../large status --porcelain)" ] && say 'and in a worktree'
  "$tool" switch -c small > /dev/null; "$tool" switch --detach HEAD~1 > /dev/null; [ ! -e a.lfs ] || fail 'a.lfs stayed'
  mv .git/lfs/objects ../kept; refuses 'a file that is not here' 'git lfs fetch' switch small; mv ../kept .git/lfs/objects
  "$tool" switch small > /dev/null; cmp a.lfs ../large/a.lfs && say 'back again'
  echo '*.lfs lockable' >> .gitattributes; refuses 'files to be locked' 'post-commit' commit -am lock; git checkout -q .gitattributes
else echo 'skipped   Git LFS, which is not installed'; fi

git fsck --strict > /dev/null 2>&1 && say 'git finds nothing wrong'
