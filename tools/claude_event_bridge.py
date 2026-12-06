"""Write only Claude Code lifecycle metadata for Bailong's local monitor."""
import argparse
import json
import os
import sys
import time
from pathlib import Path


def capture(payload, output):
    try:
        data = json.loads(payload)
    except (ValueError, UnicodeError):
        return False
    if not isinstance(data, dict):
        return False
    kind = data.get('hook_event_name')
    session = data.get('session_id')
    if kind not in ('PermissionRequest', 'Stop') or not isinstance(session, str) or not session:
        return False
    path = Path(output)
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {'event': 'waiting' if kind == 'PermissionRequest' else 'complete',
              'session_id': session, 'time': time.time()}
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    with os.fdopen(fd, 'a', encoding='utf-8') as stream:
        stream.write(json.dumps(record) + '\n')
    return True


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True)
    options = parser.parse_args(argv)
    try:
        capture(sys.stdin.buffer.read(), options.output)
    except OSError:
        pass
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
