# limen-git

Git's `log`, `status` and `diff`, written in
[Limen](https://github.com/AlfonsoCampodonico/limen-lang) to see how fast that
can be. It reads `.git` itself: packs, deltas, the index and zlib's
compression are all undone in Limen, with no C library, and it never starts
`git`.

It is as fast as git on many of these and up to three times faster where work
can be shared out over the processor's cores. Where git asks the system about
many files, git is still faster.

## How fast

Medians in milliseconds, from starting the program to its end, on a cloud
machine with 4 cores (Xeon, 2.3 GHz, Linux 6.18) against git 2.43. Files were
in the system's cache. The last column is the processor time of both.

limen-lang's own repository: 9,447 files, 989 commits

| | limen-git | on one thread | git | git / limen-git | processor time |
|---|---|---|---|---|---|
| `log` | 15.1 | 15.0 | 12.5 | 0.8x | 18 / 12 |
| `log --oneline` | 14.5 | 13.8 | 11.2 | 0.8x | 16 / 11 |
| `log -n 10` | 2.5 | - | 1.8 | 0.7x | 3 / 1 |
| `log -p -n 500` | 710.5 | 1778.8 | 1833.8 | **2.6x** | 2356 / 1819 |
| `diff HEAD~500 HEAD` | 295.1 | 544.8 | 474.4 | **1.6x** | 705 / 468 |
| `status`, nothing changed | 21.1 | 45.3 | 26.2 | 1.2x | 61 / 36 |
| `status`, 200 files changed | 22.2 | 47.3 | 27.3 | 1.2x | 65 / 38 |
| `diff`, 200 files changed | 19.0 | 35.1 | 18.5 | 1.0x | 47 / 28 |

A made-up large one (`dev/big_repo.py`): 50,000 files, 40,000 commits

| | limen-git | on one thread | git | git / limen-git | processor time |
|---|---|---|---|---|---|
| `log` | 177.8 | 336.6 | 267.2 | **1.5x** | 404 / 266 |
| `log --oneline` | 157.8 | 325.5 | 234.7 | **1.5x** | 362 / 234 |
| `log -n 10` | 2.6 | - | 1.8 | 0.7x | 3 / 1 |
| `log -p -n 500` | 74.3 | 137.4 | 69.7 | 0.9x | 195 / 69 |
| `diff HEAD~500 HEAD` | 58.7 | 90.0 | 57.5 | 1.0x | 116 / 57 |
| `status`, nothing changed | 61.7 | 140.7 | 53.2 | 0.9x | 192 / 87 |
| `status`, 200 files changed | 62.5 | 145.1 | 55.9 | 0.9x | 195 / 90 |
| `diff`, 200 files changed | 56.6 | 126.1 | 34.9 | 0.6x | 169 / 68 |

What to make of it:

- git's `log` and `diff` of commits use one core, and these use all of them.
  That is where the wins come from: on one thread `log` is a little slower than
  git, though patches of limen-lang's history are still a little faster.
- `status` and `diff` of the files on the disk look at every file. git asks
  the system once for each. In Limen 0.9.22 `Fs.info` opens the folder the
  file is in, looks at the file twice and closes the folder again, so that no
  link leads out: four calls or more. What takes one call is on its way
  ([limen-lang #440](https://github.com/AlfonsoCampodonico/limen-lang/pull/440)).
- Files that moved are found by comparing each that went with each that came,
  which several cores share well: 900 files moved and edited in one commit
  take 410 ms here and 1,205 in git.
- Times on such a machine move by a tenth or more from run to run, and
  `status` by more than that.

To time it yourself: `python3 dev/bench.py build/limen-git REPO`.

## Use it

```sh
sh dev/build.sh            # makes build/limen-git
cd SOME/REPO
limen-git log [-n N] [--oneline] [-p] [COMMIT...]
limen-git status
limen-git diff                       # files against the index
limen-git diff --cached [COMMIT]     # the index against a commit
limen-git diff COMMIT COMMIT
limen-git worktree list [--porcelain]
```

Files that moved are shown as such, as git does; `--no-renames` leaves that
out in any of them.

Start it anywhere in a repository: in a subfolder, a linked worktree, a
submodule or a bare repository too.

It can write nothing and reach no network, and the system's sandbox holds it to
that. It is built with two grants, both to read: the folder it is started in
(`fs=.:ro`) and the rest of the disk (`folder=disk=/:ro`). The second is there
because a linked worktree keeps its branch, index and commits in the main
repository's folder, outside its own, and only a file inside says where. It is
used to find the repository above a subfolder and to read what such a file
points to. To hold a run to the folder it is started in, take the second away:

```sh
LIMEN_GRANTS=fs limen-git status
```

Everything works as before then, except what lies outside that folder: in a
linked worktree it says where the git data is and stops.

## The same as git

`dev/compare.py` holds it against git. `log`, `log --oneline` and `status`
print the same bytes as `git log`, `git log --oneline` and
`git status --porcelain`. A diff can be right in more ways than
one: of the 8,015 files that limen-lang's last 300 commits changed, 7,664
patches are git's to the byte. The other 351 put a change elsewhere, and
`git apply` makes the same files of them. `dev/hard_repo.sh` makes a small
repository of what is awkward to read, in SHA-1 and SHA-256, and
`dev/places_repos.sh` repositories whose git data is not simply in `.git`:
linked worktrees, bare repositories and submodules in many states.

Which files moved, and how much of each is the same, is worked out as git
does it. `dev/moved_repo.py` makes repositories where that is often a close
call. git counts a last line with no line break at its end since version 2.44,
and so does this, so an older git gives a few files another percentage.

What it does not do:

- See a change to a file's mode alone on the disk, since Limen does not tell
  whether a file can be run.
- Read your global gitignore and config, `.gitattributes`, mailmaps or filters
  such as Git LFS and `core.autocrlf`.
- Show both sides of a conflict in `diff`.
- Open reftables, split or sparse indexes, or repositories
  that borrow objects from others. It says so and stops.
- Write anything, so it lists worktrees but does not make or remove them.

## The code

| File | |
|---|---|
| `limen_git.lmn` | the commands, and how work is shared out |
| `store.lmn`, `inflate.lmn` | objects, packs and their compression |
| `places.lmn`, `config.lmn` | where the git data is, and the worktrees |
| `repo.lmn` | refs, commits and the walk through them |
| `index.lmn`, `changes.lmn`, `ignore.lmn` | which files differ |
| `renames.lmn` | which of them moved |
| `diff.lmn`, `patch.lmn`, `log.lmn` | lines compared, and what is printed |

`ignore.lmn` and the search in `diff.lmn` come from
[limen-code](https://github.com/AlfonsoCampodonico/limen-code).

## Licence

[MIT](LICENSE).
