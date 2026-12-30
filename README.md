# limen-git

Git's `log`, `status`, `diff`, `blame`, `add`, `commit`, `branch`,
`switch`, `merge`, `reset`, `restore`, `stash`, `worktree`, `clone`, `fetch`, `pull` and `push`, written in
[Limen](https://github.com/AlfonsoCampodonico/limen-lang) to see how fast that
can be. It reads and writes `.git` itself: packs, deltas, the index and zlib's
compression are all done in Limen, with no C library, and `limen-git` never
starts another program. The last four are in a second one, which does.

It is as fast as git on many of these and up to 2.6 times as fast where work
can be shared out over the processor's cores. A
short `log`, patches of small commits and `add`, `restore` or `reset` of next
to nothing still take git less time.

## How fast

Medians in milliseconds, from starting the program to its end, on a cloud
machine with 4 cores (Xeon, 2.3 GHz, Linux 6.18) against git 2.43. Files were
in the system's cache. The last column is the processor time of both.

limen-lang's own repository: 9,447 files, 989 commits

| | limen-git | on one thread | git | git / limen-git | processor time |
|---|---|---|---|---|---|
| `log` | 17.0 | 17.4 | 13.1 | 0.8x | 19 / 13 |
| `log --oneline` | 16.7 | 16.3 | 12.3 | 0.7x | 18 / 12 |
| `log -n 10` | 2.2 | - | 2.0 | 0.9x | 2 / 2 |
| `log -p -n 500` | 709.5 | 2116.8 | 1868.8 | **2.6x** | 2228 / 1868 |
| `diff HEAD~500 HEAD` | 286.5 | 606.8 | 483.0 | **1.7x** | 672 / 482 |
| `status`, nothing changed | 23.4 | 55.7 | 31.8 | 1.4x | 59 / 51 |
| `status`, 200 files changed | 25.7 | 58.2 | 36.2 | 1.4x | 64 / 56 |
| `diff`, 200 files changed | 20.4 | 49.5 | 24.1 | 1.2x | 57 / 43 |

A made-up large one (`dev/big_repo.py`): 50,000 files, 40,000 commits

| | limen-git | on one thread | git | git / limen-git | processor time |
|---|---|---|---|---|---|
| `log` | 157.6 | 350.9 | 260.7 | **1.7x** | 352 / 260 |
| `log --oneline` | 149.9 | 334.6 | 228.1 | **1.5x** | 338 / 227 |
| `log -n 10` | 2.1 | - | 1.8 | 0.9x | 2 / 1 |
| `log -p -n 500` | 60.4 | 148.7 | 69.4 | 1.1x | 183 / 69 |
| `diff HEAD~500 HEAD` | 47.4 | 90.0 | 56.4 | 1.2x | 103 / 56 |
| `status`, nothing changed | 27.4 | 81.6 | 48.4 | **1.8x** | 82 / 79 |
| `status`, 200 files changed | 28.8 | 80.7 | 49.5 | **1.7x** | 86 / 79 |
| `diff`, 200 files changed | 32.0 | 80.1 | 34.1 | 1.1x | 96 / 67 |

What to make of it:

- git's `log` and `diff` of commits use one core, and these use all of them.
  That is where the wins come from: on one thread these are a little slower than
  git.
- `status` and `diff` of the files on the disk look at every file. git asks the
  system once for each, and so does this, a whole folder at a time and with
  several folders at once.
- Files that moved are found by comparing each that went with each that came,
  which several cores share well: 900 files moved and edited in one commit
  take 410 ms here and 1,205 in git.
- Times on such a machine move by a tenth or more from run to run, and
  `status` by more than that.

Writing, in the same two repositories:

| | limen-git | git | limen-git | git |
|---|---|---|---|---|
| | 9,447 files | | 50,000 files | |
| `add` one file | 8 | 9 | 23 | 27 |
| `add -A`, 1,000 files changed | 91 | 122 | 170 | 158 |
| `commit`, 1,000 files staged | 47 | 90 | 129 | 156 |
| `restore` one file | 9 | 9 | 23 | 25 |
| `restore .`, 1,000 files changed | 41 | 52 | 71 | 120 |
| `restore --staged .`, 1,000 files | 19 | 19 | 51 | 59 |
| `reset --soft HEAD~1` | 4 | 4 | 7 | 7 |
| `reset HEAD~50` | 29 | 134 | 53 | 50 |
| `reset --hard HEAD~50` | 55 | 73 | 65 | 94 |
| `stash`, 1 file changed | 26 | 63 | 70 | 210 |
| `stash`, 1,000 files changed | 168 | 251 | 329 | 459 |
| `stash pop`, 1 file | 15 | 44 | 41 | 127 |
| `stash pop`, 1,000 files | 79 | 137 | 136 | 255 |
| `switch`, 50 commits back | 46 | 84 | 43 | 63 |
| `merge`, 50 files on each side | 30 | 52 | 51 | 142 |
| `cherry-pick` of one commit | 23 | 23 | 35 | 52 |
| `cherry-pick` of 20 | 81 | 237 | 101 | 542 |
| `revert` of one commit | 19 | 19 | 37 | 53 |
| `rebase` of 20 commits over 50 | 138 | 532 | 162 | 695 |
| `rm` of one file | 8 | 9 | 21 | 25 |
| `rm -r` of a big folder | 235 | 552 | 45 | 129 |
| `mv` of one file | 8 | 8 | 23 | 23 |
| `mv` of a big folder | 32 | 90 | 29 | 54 |
| `clean`, 1,000 files | 23 | 26 | 39 | 44 |
| `tag` | 3 | 2 | 2 | 2 |
| `tag -m` | 3 | 2 | 2 | 2 |
| `show` | 5 | 3 | 4 | 2 |
| `remote -v` | 3 | 1 | 2 | 1 |
| `remote rename` | 2 | 2 | 2 | 2 |
| `init` | 2 | 2 | 2 | 2 |
| `worktree add` | 225 | 273 | 888 | 1,259 |
| `worktree remove` | 228 | 322 | 318 | 462 |

In limen-lang, `switch` between two commits that are 5,600 files apart takes 321
back and 212 forward again, and git 404 and 221.
`rebase -i --autosquash` of 20 commits there, ten of them fixups, takes 66 and git
320.

The big folder has 7,586 files in the first and 2,000 in the second. What takes
two or three milliseconds is mostly starting, where git is a little faster.

Cloning, fetching and pushing limen-lang (26,500 objects), in milliseconds, with git at
the other end in a folder of the same machine, unless it says GitHub:

| | limen-git-remote | git |
|---|---|---|
| `clone` | 1,253 | 1,683 |
| `clone`, from GitHub | 4,011 | 4,272 |
| `clone --depth=1` | 573 | 621 |
| `pull` of one commit | 40 | 49 |
| `fetch` of all | 1,390 | 1,800 |
| `fetch` of all, from GitHub | 3,550 | 3,950 |
| `fetch` with nothing new, from GitHub | 110 | 170 |
| `push` of all | 1,309 | 1,355 |
| `push` of 300 commits | 1,385 | 1,750 |
| `push` of one commit | 29 | 31 |

From a plain folder git makes a clone sooner than this does: it links the files
of the other repository's packs rather than read them.

To time it yourself: `python3 dev/bench.py build/limen-git REPO` and
`python3 dev/bench_writes.py build/limen-git REPO`.

## Use it

Building it takes Limen 0.9.23 or later.

```sh
sh dev/build.sh            # makes build/limen-git and build/limen-git-remote
cd SOME/REPO
limen-git init [-b BRANCH] [--bare] [--object-format=sha256] [FOLDER]
limen-git log [-n N] [--oneline] [-p | --stat | --name-only | --name-status] [COMMIT...]
limen-git show [-s | --stat | --name-only | --name-status] [--oneline] [COMMIT | TAG | COMMIT:PATH...]
limen-git status
limen-git diff                       # files against the index
limen-git diff --cached [COMMIT]     # the index against a commit
limen-git diff COMMIT COMMIT
limen-git blame [-L FIRST,LAST] [COMMIT] FILE
limen-git worktree list [--porcelain]

limen-git add PATH... | -A | -u
limen-git restore [--source COMMIT] [--staged] [--worktree] PATH...
limen-git reset [--soft | --mixed | --hard] [-q] [COMMIT]
limen-git reset [-q] [COMMIT] [--] PATH...
limen-git stash [push] [-u | -p] [-k] [-m MESSAGE] [-- PATH...]
limen-git stash list | show [-p] [STASH] | clear
limen-git stash pop | apply [--index] [STASH]
limen-git stash drop [STASH]
limen-git commit -m MESSAGE [-a] [--amend] [--allow-empty] [--no-verify] [--no-gpg-sign]
limen-git rm [-r] [-f] [-n] [--cached] PATH...
limen-git mv [-f] [-k] [-n] [-v] PATH... TO
limen-git clean -f | -n [-d] [-x | -X] [PATH...]
limen-git tag [-l] [PATTERN...]
limen-git tag [-f] [-m MESSAGE] NAME [COMMIT] | -d NAME...
limen-git remote [-v] | add NAME URL | remove NAME | rename OLD NEW
limen-git remote get-url [--push] [--all] NAME | set-url [--push] NAME URL
limen-git branch [NAME [COMMIT]] | -d NAME | -D NAME | -m [OLD] NEW
limen-git switch BRANCH | - | -c NEW [COMMIT] | --detach COMMIT
limen-git merge [-m MESSAGE] [--no-ff | --ff-only] BRANCH
limen-git merge --abort              # or resolve, add, and commit
limen-git cherry-pick [-n] [-x] [-m PARENT] [--ff] [--allow-empty] COMMIT... | FROM..TO
limen-git revert [-n] [-m PARENT] COMMIT... | FROM..TO
limen-git rebase [--onto COMMIT] [--force-rebase] [--autosquash] [--autostash] [UPSTREAM [BRANCH]]
limen-git cherry-pick | revert | rebase --continue | --skip | --abort | --quit
limen-git worktree add [-b BRANCH | --detach] [--no-verify] PATH [COMMIT]
limen-git worktree remove [--force] PATH

limen-git-remote clone URL [FOLDER] [--branch NAME] [--single-branch] [--depth N] [--no-tags]
                       [--origin NAME] [--bare] [--no-checkout]
limen-git-remote pull [REMOTE [REFSPEC...]] [--ff-only | --no-ff | --ff] [--rebase [--autostash] | --no-rebase]
                      [--prune] [--tags | --no-tags] [--force] [--no-verify] [--no-gpg-sign]
limen-git-remote fetch [--all | REMOTE [REFSPEC...]] [--prune] [--tags | --no-tags] [--force]
limen-git-remote push [-u] [REMOTE [REFSPEC...]] [--force | --force-with-lease[=REF[:ID]]]
                      [--delete] [--all] [--tags] [--follow-tags] [--no-verify] [--dry-run]
limen-git-remote rebase -i [--onto COMMIT] [--autosquash] [--autostash] [UPSTREAM [BRANCH]]
limen-git-remote rebase --edit-todo  # the steps that are left, once it stopped
limen-git-remote commit | merge | cherry-pick | revert | rebase | tag
                      # as above, with your hooks, and -S or --gpg-sign[=KEY]; tag -s or -u KEY
```

Files that moved are shown as such, as git does; `--no-renames` leaves that
out in any of them. `show` of a merge, and `diff` while there are conflicts,
print what is in the file as in neither side, as git's combined diff.

Start it anywhere in a repository: in a subfolder, a linked worktree, a
submodule or a bare repository too.

`limen-git` can write files as git can, and it can neither reach the network nor start a
program; the system's sandbox holds it to that. `log`, `show`, `status`, `diff`,
`blame` and `worktree list` give up the right to write before they begin. The others write
only to the git data of the repository they are for, and to the files of the
worktree they switch, make or remove. It may use the whole disk because a linked worktree keeps its
branch, index and commits in the main repository's folder, and a new one is
made beside it. The grants are in `dev/build.sh`. To hold a run to the folder it
is started in, take the rest away:

```sh
LIMEN_GRANTS=fs limen-git status
```

What lies outside that folder is then refused: in a linked worktree it says
where the git data is and stops.

## Clone, fetch, pull and push

`limen-git-remote` is a program of its own, so that all the rest needs no right
to the network. It may start others and reach any address, and does this with it:

- **https** goes through `curl`, with the certificates it trusts. A login comes
  from the helper that git is set up to ask (`credential.helper`: the keychain
  of a Mac, `gh`), or from `.netrc`. It goes from the helper to `curl` alone and
  is in no file or argument. When no helper knows one, it asks in the terminal,
  or has the program in `GIT_ASKPASS`, `core.askPass` or `SSH_ASKPASS` ask, and
  tells the helpers once the login has worked.
  `http.sslVerify = false` is refused.
- **ssh** is `ssh`, or what `GIT_SSH_COMMAND` or `core.sshCommand` say, with
  your keys and agent. A command takes two connections, so a key that has to be
  touched is asked for twice.
- **Folders** are read by git's own `git-upload-pack` and `git-receive-pack`.
- `push` runs the hook `pre-push`, as git does. That is how Git LFS sends its
  files. `clone` runs `post-checkout` and `pull` runs `post-merge`. Hooks come
  only from `init.templateDir` or `core.hooksPath`, never from the other side.
- **Git LFS**, where it is set up, is asked by `clone` and `pull` for the files
  they are about to write, with `git-lfs fetch`. `fetch` does not get them.

What comes in is looked through before it is kept: every object is named by what
is in it, and one that needs something neither side has is refused, with
nothing changed. What is said, `FETCH_HEAD`, the branches of remotes and their
history are as git leaves them.

A clone that fails leaves nothing behind. Where only its files cannot be
written the history stays, and it says so. The sample hooks that git puts in a
new repository are left out. Names that some disk would take for `.git` are
refused.

`pull` is a fetch, and then a merge as `limen-git merge` does it, or a rebase as
`limen-git rebase` does it. It reads `pull.ff`, `pull.rebase` and
`branch.NAME.rebase`, and like git wants to be told what to do when the two
sides went different ways. When the other side was rewritten since the last
fetch, a rebase leaves out what it no longer has, as git does.

It leaves to git: mirrors, fetching in submodules along with their repository,
signed pushes, refspecs that leave refs out (`^`), making a clone shorter or
longer later on, and `git://`.

### Clones without all objects

`clone --filter=blob:none` leaves out what is in the files until it is needed,
`--filter=blob:limit=SIZE` only big ones, and `--filter=tree:DEPTH` folders too.
`limen-git-remote` does every command of `limen-git`, and in such a clone it gets
what is missing from the remote, for many files at once: `limen-git-remote log
-p` or `switch`. `limen-git` itself cannot, and says which command could.

### Submodules

`clone --recurse-submodules` has the submodules be there too, and theirs, and
`submodule init` and `submodule update [--init] [--recursive] [--force]` do so
later. Eight are cloned at a time. What is in `.gitmodules` comes from whoever
made the repository, so no name may lead out of `.git/modules`, no path may go
through a link, and an address that is a folder of this disk is only taken with
`protocol.file.allow = always`, as in git. Adding one, `submodule foreach`,
`sync` and `deinit`, and updating by a merge or a rebase, are left to git.

## Hooks and signing

`limen-git` starts no other program, so where git would run a hook or sign a
commit, it says so and stops, unless told `--no-verify` or `--no-gpg-sign`.
`limen-git-remote` has the same commands, and there hooks run and commits are
signed as with git:

- `pre-commit`, `prepare-commit-msg`, `commit-msg`, `post-commit`,
  `pre-merge-commit`, `post-merge`, `pre-rebase`, `post-checkout` and
  `post-rewrite`, from `core.hooksPath` or `.git/hooks`. They are called as git
  calls them, may stage files and change the message, and can say no.
  `--no-verify` skips the ones it skips in git, not all of them. What a hook
  prints is shown once it is done. `reference-transaction` and
  `post-index-change` are not run.
- `commit.gpgSign`, `tag.gpgSign`, `-S` and `tag -s` sign with `gpg`, `gpgsm` or
  `ssh-keygen`, as `gpg.format`, `gpg.program` and `user.signingKey` say.

Hooks and `gpg` get `PATH`, `HOME` and the other variables named in
`dev/build.sh`, not all that your shell has. Commits that are picked or rebased
are written one by one when there are hooks to see them, and at once otherwise.

## Beside git

Git and this can work in one repository at a time. Each file is written beside
its place and moved there, the index and the branches are locked as git locks
them, and a branch is moved only when it is still where it was. The lock is a
folder where git makes a file, and either stops the other.

`switch` looks before it leaps: it names the changes that would be lost and the
files in the way, and writes nothing when there are any. Changes to files that
are the same on both sides come along, as with git.

`reset --hard` and `restore` write over changes, as they do in git: there is no
way back but the history. `stash` keeps what it sets aside before it touches a
file, and stops where git would lose one: with paths given, when a file is in
the place of a folder it needs. `reset --keep` and `--merge`, `stash -a`, `-S`
and `stash branch` are left to git.

`stash -p` asks about each part of each file as git does, with its keys but for
`e`, to change a part by hand: the parts that you take are set aside, and what
is staged stays. `/` looks for a text and not for a pattern. When the answers
end early, what was not said yet stays where it is. Binary files have no parts
and stay too.

`rm` and `mv` stop where git would, before anything that is nowhere else is
lost, and `clean` takes `-f` unless `clean.requireForce` says otherwise. They
go by paths and folders, not by patterns such as `*.o`. Where a file is gone
halfway, `mv` puts back what it moved. Left to git are submodules, files added
with `add -N` in `mv`, `clean -i` and `-e`, `tag` in
another order than by name, and `show` of ranges or of some files only.

`merge` puts files together line by line as git does, follows files that one
side moved, and leaves conflicts in the files and the index the way git does,
so either can finish it. `commit` without `-m` takes the message of the merge.
It leaves to git, before it touches anything, a file that each side moved
elsewhere, new files in a folder that the other side moved, submodules and
links changed on both sides, `merge` drivers in `.gitattributes`, and branches
that were merged with each other before in ways that are in conflict
themselves.

`cherry-pick`, `revert` and `rebase` work out all of their commits in memory and
then change the files once, from what is there to what comes of it, or to the
first conflict. Files that you changed and that are the same at both ends are
left alone. When they stop, what they keep in `.git` is as git keeps it, so
either can go on with what the other began. git's own `--skip` and `--abort`
may say that files are "not uptodate" after limen-git wrote them: `git status`
once, and they work. Left to git are `--rebase-merges`,
`--update-refs` and `--exec`, picks with `-e` or a strategy, and what is left to
it in a merge.

`rebase -i` shows the steps in your editor first, and does what you leave of
them: `pick`, `reword`, `edit`, `squash`, `fixup` with `-C` and `-c`, `drop` and
`break`. `--autosquash` (or `rebase.autoSquash`, with `-i`) puts `fixup! TITLE`
and the like where they belong, and `--autostash` (or `rebase.autoStash`) keeps
changes that are not committed aside until it is over. The editor is the one git
would take, from `GIT_SEQUENCE_EDITOR`, `sequence.editor`, `GIT_EDITOR`,
`core.editor`, `VISUAL` or `EDITOR`, and else `vi`. As it is another program,
this is for `limen-git-remote`; limen-git does what needs no editor. The editor
runs under the limits that `limen-git-remote` has itself: one that works in the
terminal is fine, and one that hands the file to an app outside, as
`code --wait` does, may not start on macOS. It differs from git in this:

- A list that makes no sense, or that leaves commits out where
  `rebase.missingCommitsCheck` is `error`, ends it before anything is done. git
  begins all the same, and waits for `--edit-todo`.
- `reword` works on a commit that changes nothing.
- `rebase.instructionFormat` and `rebase.abbreviateCommands` are not looked at,
  and with another `core.commentChar` than `#` it is left to git.

Some of what git does at a commit is not done here. Rather than leave it out
unsaid, it refuses and says so:

- Hooks, unless `--no-verify`, and signing, unless `--no-gpg-sign`:
  `limen-git-remote` does both.
- Files that go through a filter other than Git LFS or are kept in another
  encoding, and files in Git LFS that are not here yet: `git lfs fetch` gets
  them.
- Split and sparse indexes.

`sparse-checkout set`, `add`, `list`, `reapply`, `init` and `disable` have only some
folders of a repository on the disk, or with `--no-cone` what patterns say, and
`clone --sparse` begins with the files of the first folder. All commands keep to
it as git's do: files outside stay out unless a conflict needs them, are left
alone by `add`, `rm` and `mv` unless `--sparse` is given, and changed ones stay
where they are. An index that has whole folders in one entry (`index.sparse`) is
refused.

Line ends and `$Id$` are changed on the way in and out as `.gitattributes`,
`core.autocrlf` and `core.eol` say, in `status`, `diff` and `blame` too. Files
in Git LFS are kept where `git lfs` keeps them. Its hooks are passed over, for
they have nothing to do unless files are `lockable`.

Who makes a commit is read as git reads it: the `GIT_AUTHOR_*` and
`GIT_COMMITTER_*` variables, the repository's settings and your own, with
`include` and `includeIf`.

## The same as git

`dev/compare.py` holds it against git. `log`, `log --oneline`, `show`, `blame` and
`status` print the same bytes as `git log`, `git log --oneline`, `git show`,
`git blame` and `git status --porcelain`. A diff can be right in more ways than one, and
these are git's too: all 8,014 patches of limen-lang's last 300 commits are the
same to the byte. `dev/hard_repo.sh` makes a small
repository of what is awkward to read, in SHA-1 and SHA-256, and
`dev/places_repos.sh` repositories whose git data is not simply in `.git`:
linked worktrees, bare repositories and submodules in many states.

Which files moved, and how much of each is the same, is worked out as git
does it. `dev/moved_repo.py` makes repositories where that is often a close
call. git counts a last line with no line break at its end since version 2.44,
and so does this, so an older git gives a few files another percentage.

What is written is held against git too. `dev/writes.py` makes two equal repositories, changes files in both at random,
and stages, unstages, commits, amends, resets, restores, sets aside, makes, renames and removes branches and
goes between them with git in one and limen-git in the other. After each
command the files, the index, the status, the commits with their names and the
history of the branches have to be the same, and `git fsck --strict` has to
find nothing. With a seed of 300 and more it is mostly about `rm`, `mv`, `clean`,
`tag`, `remote` and `show`, and what they print has to be the same too.
`dev/merges.py` grows branches at random and merges them in both, conflicts and
all, and asks both who changed the lines. The two differ only where several equal files could be the one that moved,
and each takes another of them. With a seed of 100 and more both have files
whose line ends, `$Id$` or place in Git LFS change on the way. `dev/worktree_writes.py` does so with worktrees, and `dev/choices_repo.sh` with
a person's settings, hooks and attributes.

`dev/picks.py` picks, takes back and rebases commits at random, and goes on,
skips, stops or gives up at conflicts, with what is kept for a later `--continue`
held against git's as well. Where git loses its place, because a file of yours
is in the way halfway through several commits, limen-git either sees that before
it begins or does not need to touch that file.

`dev/todos.py` does interactive rebases in both, with editors that change the
steps and the messages at random, and holds what they were shown against each
other too. `dev/editor.py` uses one at a terminal, Ctrl-C and all.

`dev/alike.py` has both merge files with the same few lines many times. limen-git
merges those as git 2.54 does, which has fewer conflicts there than older ones.

`dev/parts.py` gives `stash -p` the same answers in both.

`dev/moments.py` changes files again in the second when git staged them, and sees that git still notices once
limen-git has written the index.

`dev/hooked.py` commits, merges, picks and rebases with hooks that change the
message, stage files or say no, and with signatures. What each hook was told and
found has to be the same.

`dev/remotes.py` and `dev/pushes.py` do the same to a repository and its
remote, with changes on both sides, over a folder or a made-up ssh, and
`dev/clones.py` makes clones of random repositories, and `dev/pulls.py` pulls
into two that have changes of their own, with the settings of a person changed
at random. `dev/clone_cases.py` tries hooks, Git LFS and repositories that mean harm, and
`dev/push_all.py` pushes thousands of objects, packed in different ways.
`dev/over_http.py` tries logins, wrong ones and addresses that send on to
others with a server of its own.

`dev/sparse.py` has worktrees with some of the files go through random steps,
and `dev/partial.py` clones that were made without some objects.
`dev/submodules.py` goes through what can be done with submodules, and tries
some that mean harm.

`dev/reftables.py` gives the same commands to a repository with its refs in
files and to one with them in reftables, which have to come to the same. A
second reader, in the test, goes through the tables, and so does git where it
is 2.45 or newer.

What it does not do:

- Read mailmaps, or put the name of a function after `@@` as the `diff` of a
  language in `.gitattributes` would.
- Open split or sparse indexes, or repositories that borrow objects from
  others. It says so and stops.
- Have the branch of a new worktree follow a remote one, as `branch` and
  `switch` do.

## The code

| File | |
|---|---|
| `limen_git.lmn`, `commands.lmn`, `blames.lmn` | the commands, and how work is shared out |
| `store.lmn`, `inflate.lmn` | objects, packs and their compression |
| `places.lmn`, `config.lmn` | where the git data is, and the worktrees |
| `repo.lmn` | refs, commits and the walk through them |
| `index.lmn`, `changes.lmn`, `ignore.lmn` | which files differ |
| `renames.lmn` | which of them moved |
| `write.lmn` | objects, the index, trees, commits, branches and worktrees written; it uses only Limen's library, for other programs to copy |
| `reftable.lmn` | branches, tags and their history in reftables |
| `turn.lmn` | the files of a worktree taken from one commit to another; to copy with `write.lmn` |
| `merge.lmn` | two changes to one file put together; to copy with `lines.lmn` |
| `blame.lmn` | who last changed each line; to copy with `lines.lmn` |
| `stage.lmn`, `branches.lmn`, `merges.lmn`, `worktrees.lmn` | the commands that write |
| `moves.lmn`, `tags.lmn`, `origins.lmn`, `births.lmn` | `rm` and `mv`, `tag`, `remote`, `init` |
| `picks.lmn`, `todos.lmn` | `cherry-pick`, `revert` and `rebase`, and its list of steps |
| `undo.lmn`, `stashes.lmn`, `cleans.lmn` | `reset` and `restore`, `stash`, `clean` |
| `parts.lmn` | the parts of a change, and which of them a person wants |
| `limen_git_remote.lmn`, `remotes.lmn`, `push.lmn` | `fetch` and `push` |
| `refspecs.lmn` | how settings write what a remote has and where it is |
| `clones.lmn`, `pulls.lmn` | `clone` and `pull` |
| `modules.lmn`, `promise.lmn` | submodules, and objects that a clone was made without |
| `sparse.lmn` | worktrees with only some of the files |
| `asks.lmn` | the commands that make commits and tags, for both programs |
| `hooks.lmn`, `outside.lmn` | hooks, signing, and asking Git LFS for files |
| `wire.lmn` | what is said to a remote, over https, ssh or a folder |
| `packs.lmn` | packs looked through and put together |
| `settings.lmn`, `attributes.lmn` | who you are, and what is to be done to a file |
| `convert.lmn` | line ends, `$Id$` and Git LFS; it uses only Limen's library |
| `shows.lmn`, `combined.lmn` | commits with what they changed, and what a merge did |
| `lines.lmn`, `patch.lmn`, `stats.lmn`, `log.lmn` | lines compared, and what is printed |

`ignore.lmn` and the search in `lines.lmn` come from
[limen-code](https://github.com/AlfonsoCampodonico/limen-code).

## Licence

[MIT](LICENSE).
