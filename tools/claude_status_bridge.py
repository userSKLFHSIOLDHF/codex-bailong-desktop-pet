"""Forward Claude Code status-line input to Bailong and the user's original command."""
import argparse
import json
import os
import subprocess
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
    limits = data.get('rate_limits') or {}
    result = {'observed_at': time.time()}
    for name in ('five_hour', 'seven_day'):
        value = limits.get(name) or {}
        try:
            used = float(value['used_percentage'])
            reset = float(value['resets_at'])
        except (ValueError, TypeError, KeyError):
            continue
        if 0 <= used <= 100 and reset > 0:
            result[name] = {'used_percentage': used, 'resets_at': reset}
    if len(result) == 1:
        return False
    path = Path(output)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + '.' + str(os.getpid()) + '.tmp')
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump(result, stream)
        os.replace(temp, path)
    finally:
        if temp.exists():
            temp.unlink()
    return True


def capture_health(payload, output):
    """Record only bridge availability, never status-line content or credentials."""
    try:
        data = json.loads(payload)
        if not isinstance(data, dict):
            return False
    except (ValueError, UnicodeError):
        return False
    path = Path(output)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + '.' + str(os.getpid()) + '.tmp')
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump({'observed_at': time.time(),
                       'has_rate_limits': isinstance(data.get('rate_limits'), dict)}, stream)
        os.replace(temp, path)
    finally:
        if temp.exists():
            temp.unlink()
    return True


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True)
    parser.add_argument('--original', required=True)
    parser.add_argument('--health')
    options = parser.parse_args(argv)
    payload = sys.stdin.buffer.read()
    try:
        capture(payload, options.output)
    except OSError:
        pass  # A failed Bailong write must never break Claude's status line.
    if options.health:
        try:
            capture_health(payload, options.health)
        except OSError:
            pass
    try:
        original = json.loads(Path(options.original).read_text(encoding='utf-8')).get('command')
    except (OSError, ValueError, TypeError):
        original = None
    if not original:
        return 0
    try:
        result = subprocess.run(original, shell=True, input=payload, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, timeout=10, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return 1
    sys.stdout.buffer.write(result.stdout)
    sys.stderr.buffer.write(result.stderr)
    return result.returncode


if __name__ == '__main__':
    raise SystemExit(main())
