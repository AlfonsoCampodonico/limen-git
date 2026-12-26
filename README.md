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
| `log` | 14.9 | 14.5 | 13.0 | 0.9x | 17 / 12 |
| `log --oneline` | 14.5 | 13.6 | 12.0 | 0.8x | 16 / 11 |
| `log -n 10` | 2.8 | - | 1.9 | 0.7x | 3 / 2 |
| `log -p -n 500` | 614.5 | 1545.7 | 1856.7 | **3.0x** | 2102 / 1848 |
| `diff HEAD~500 HEAD` | 152.7 | 243.1 | 274.2 | **1.8x** | 300 / 268 |
| `status`, nothing changed | 23.9 | 47.8 | 26.2 | 1.1x | 71 / 35 |
| `status`, 200 files changed | 24.6 | 49.1 | 26.1 | 1.1x | 73 / 35 |
| `diff`, 200 files changed | 20.5 | 35.7 | 19.0 | 0.9x | 53 / 27 |

A made-up large one (`dev/big_repo.py`): 50,000 files, 40,000 commits

| | limen-git | on one thread | git | git / limen-git | processor time |
|---|---|---|---|---|---|
| `log` | 138.0 | 282.4 | 266.2 | **1.9x** | 311 / 265 |
| `log --oneline` | 143.6 | 273.8 | 236.2 | **1.6x** | 316 / 235 |
| `log -n 10` | 2.4 | - | 1.7 | 0.7x | 3 / 1 |
| `log -p -n 500` | 71.0 | 127.5 | 68.3 | 1.0x | 191 / 68 |
| `diff HEAD~500 HEAD` | 54.6 | 81.7 | 55.8 | 1.0x | 103 / 55 |
| `status`, nothing changed | 67.9 | 139.5 | 52.0 | 0.8x | 218 / 80 |
| `status`, 200 files changed | 68.0 | 141.1 | 53.0 | 0.8x | 218 / 84 |
| `diff`, 200 files changed | 60.5 | 117.0 | 32.9 | 0.5x | 188 / 59 |

What to make of it:

- git's `log` and `diff` of commits use one core, and these use all of them.
  That is where the wins come from: on one thread `log` is a little slower than
  git, though patches of limen-lang's history are still a little faster.
- `status` and `diff` of the files on the disk look at every file. git asks
  the system once for each. Limen's `Fs.info` opens the folder below the one
  that was granted, looks at the file twice and closes the folder again, so
  that no link leads out: four calls or more.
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
```

Start it in the folder that holds `.git`. The program is built with one grant,
to read the folder it is started in (`fs=.:ro`). It can write nothing and
reach no network, and the system's sandbox holds it to that.

## The same as git

`dev/compare.py` holds it against git. `log`, `log --oneline` and `status`
print the same bytes as `git log`, `git log --oneline` and
`git status --porcelain --no-renames`. A diff can be right in more ways than
one: of the 8,015 files that limen-lang's last 300 commits changed, 7,664
patches are git's to the byte. The other 351 put a change elsewhere, and
`git apply` makes the same files of them. `dev/hard_repo.sh` makes a small
repository of what is awkward to read, in SHA-1 and SHA-256.

What it does not do:

- Find files that moved: it is git with `--no-renames`.
- See a change to a file's mode alone on the disk, since Limen does not tell
  whether a file can be run.
- Look into submodules, or read your global gitignore, `.gitattributes`,
  mailmaps or filters such as Git LFS and `core.autocrlf`.
- Show both sides of a conflict in `diff`.
- Open linked worktrees, reftables, split or sparse indexes, or repositories
  that borrow objects from others. It says so and stops.
- Write anything.

## The code

| File | |
|---|---|
| `limen_git.lmn` | the commands, and how work is shared out |
| `store.lmn`, `inflate.lmn` | objects, packs and their compression |
| `repo.lmn` | refs, commits and the walk through them |
| `index.lmn`, `changes.lmn`, `ignore.lmn` | which files differ |
| `diff.lmn`, `patch.lmn`, `log.lmn` | lines compared, and what is printed |

`ignore.lmn` and the search in `diff.lmn` come from
[limen-code](https://github.com/AlfonsoCampodonico/limen-code).

## Licence

[MIT](LICENSE).
