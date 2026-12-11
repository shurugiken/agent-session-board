# Agent session board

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

## Limits

Claims are advisory and do not stop another process from editing files. There is no automatic session discovery or process lifetime tracking. Lease expiry depends on the local clock. The board is intended for a local filesystem with atomic rename; network share locking has not been validated. Path text comparison does not resolve symlink aliases. Store board state in a directory shared only with trusted sessions. Session names are labels, not authenticated identities.
