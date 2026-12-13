# Agent session board

## What it does

Keep a shared JSON board where coding sessions state their current task and claim folders. Overlapping active folder claims are rejected in one locked update, without sending messages between sessions.

This helps parallel sessions notice that another session is working in a directory before they edit it. It also leaves a simple command interface for a human to inspect.

## Quick start

Requires Python 3.11 or later and no external packages. Point every session at the same board file and give each session a unique name.

```sh
python examples/demo.py
python board.py --board ./state/board.json set session-a --doing "Review a support script" --hold ~/projects/app
python board.py --board ./state/board.json check session-b ~/projects/app/src
python board.py --board ./state/board.json show
python board.py --board ./state/board.json done session-a
```

The demo uses a temporary board inside this repository. `set` replaces that session's claims and renews its lease. The default lease is 1800 seconds; use `--ttl` from 1 to 86400. Renew before it expires. `done` releases all claims for that name. Exit codes: 0 for success, 1 for a conflict, and 2 for invalid input or a board error. Every result is JSON.

## Example output

Captured from `python examples/demo.py`; see [examples/output.txt](examples/output.txt).

```text
{"saved": "session-a", "command": "set"}
```

## How it works

The CLI expands and normalizes folder paths. A parent directory overlaps its children, while a similarly named sibling does not. On Windows, path comparisons ignore case. Each write takes an exclusive lock file, reads the current board and checks other live claims before replacing the JSON atomically. Six concurrent writers are exercised in the tests.

Read commands never create a board or a lock. Expired entries are hidden on reads and removed by the next write. Corrupt data causes an error and is preserved for inspection. If a writer dies while holding the lock, later writers time out after five seconds. Remove the lock manually only after verifying that its process is gone.

## Tests

```sh
python -m unittest discover -s tests -v
```

Tests invoke the CLI as a process, parse JSON and compare file hashes with metadata before and after reads. CI runs these tests through pytest.

## Current limitations

- Claims are advisory. Nothing stops another process from editing a claimed folder.
- Paths are compared as text. Two paths to the same folder through a symlink count as different folders.
- Sessions have to register and renew themselves. A claim expires by the local clock, and the board cannot tell that a session has crashed.
- Session names are labels with no login behind them. Keep the board in a folder that only trusted sessions can write to.
- Locking is built for a local disk and has not been tested on a network share.

## What's next

- Resolve symlinks before comparing claims, so two paths to one folder conflict.
