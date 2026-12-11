"""A shared JSON board with atomic claims and explicit session leases."""
import argparse
from contextlib import contextmanager
import json
import math
import os
from pathlib import Path
import sys
import tempfile
import time


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError('Invalid command arguments')


def field(value, limit):
    if not isinstance(value, str) or not value.strip() or len(value) > limit or any(ord(c) < 32 for c in value):
        raise ValueError('Invalid field')
    return value


def hold_path(value):
    field(value, 1000)
    return os.path.normcase(os.path.abspath(os.path.expanduser(value)))


def overlaps(first, second):
    try:
        return os.path.commonpath([first, second]) in (first, second)
    except ValueError:
        return False


def read(path):
    try:
        value = json.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return {}
    if not isinstance(value, dict):
        raise ValueError('Invalid board')
    for name, row in value.items():
        field(name, 100)
        if not isinstance(row, dict) or not isinstance(row.get('holds'), list):
            raise ValueError('Invalid board entry')
        field(row.get('doing'), 2000)
        expires = row.get('expires')
        if type(expires) not in (int, float) or not 0 <= expires <= 2 ** 53 or not math.isfinite(expires):
            raise ValueError('Invalid expiry')
        for hold in row['holds']:
            field(hold, 1000)
    return {name: row for name, row in value.items() if row['expires'] > time.time()}


@contextmanager
def locked(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    lock = path.with_name(path.name + '.lock')
    deadline = time.monotonic() + 5
    while True:
        try:
            descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            break
        except FileExistsError:
            if time.monotonic() >= deadline:
                raise TimeoutError('Board is busy')
            time.sleep(0.02)
    try:
        os.write(descriptor, str(os.getpid()).encode('ascii'))
        yield
    finally:
        os.close(descriptor)
        lock.unlink()


def save(path, rows):
    temporary = None
    try:
        with tempfile.NamedTemporaryFile('w', encoding='utf-8', newline='\n', dir=path.parent,
                                         prefix=path.name + '.', delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(rows, stream, ensure_ascii=True, allow_nan=False)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def conflicts(rows, session, holds):
    return [{'session': name, 'hold': hold} for name, row in sorted(rows.items()) if name != session
            for hold in row['holds'] if any(overlaps(hold_path(hold), wanted) for wanted in holds)]


def main(argv=None):
    try:
        parser = Parser(description='Quiet shared folder claim board')
        parser.add_argument('--board', required=True, help='Shared JSON file')
        sub = parser.add_subparsers(dest='command', required=True, parser_class=Parser)
        sub.add_parser('show')
        for command in ('set', 'done', 'check'):
            part = sub.add_parser(command)
            part.add_argument('session')
            if command == 'set':
                part.add_argument('--doing', required=True)
                part.add_argument('--hold', action='append', default=[])
                part.add_argument('--ttl', type=int, default=1800)
            if command == 'check':
                part.add_argument('hold')
        args = parser.parse_args(argv)
        path = Path(args.board).resolve()
        if args.command == 'show':
            return 0, {'sessions': [dict(session=name, **row) for name, row in sorted(read(path).items())]}
        field(args.session, 100)
        if args.command == 'check':
            found = conflicts(read(path), args.session, [hold_path(args.hold)])
            return int(bool(found)), {'conflicts': found}
        if args.command == 'set':
            field(args.doing, 2000)
            if not 1 <= args.ttl <= 86400:
                raise ValueError('Lease must be between 1 and 86400 seconds')
            holds = list(dict.fromkeys(hold_path(h) for h in args.hold))
        with locked(path):
            rows = read(path)
            if args.command == 'done':
                rows.pop(args.session, None)
            else:
                found = conflicts(rows, args.session, holds)
                if found:
                    return 1, {'conflicts': found}
                rows[args.session] = {'doing': args.doing, 'holds': holds, 'expires': time.time() + args.ttl}
            save(path, rows)
        return 0, {'saved': args.session, 'command': args.command}
    except (ValueError, OSError, TypeError, TimeoutError):
        return 2, {'error': 'Cannot use board. Check arguments, board data and lock ownership.'}


if __name__ == '__main__':
    code, output = main()
    print(json.dumps(output, ensure_ascii=True, allow_nan=False))
    sys.exit(code)
