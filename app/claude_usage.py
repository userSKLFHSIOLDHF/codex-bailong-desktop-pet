"""Incremental, read-only token accounting for local Claude Code transcripts."""
import json
import sqlite3
import time
from datetime import datetime, timedelta
from pathlib import Path


FIELDS = ('input_tokens', 'output_tokens', 'cache_creation_input_tokens', 'cache_read_input_tokens')


def _day(value):
    try:
        return datetime.fromisoformat(str(value).replace('Z', '+00:00')).astimezone().date().isoformat()
    except (TypeError, ValueError):
        return None


def read_limits(path):
    try:
        raw = json.loads(Path(path).read_text(encoding='utf-8'))
        if not isinstance(raw, dict):
            return {}
        observed = float(raw['observed_at'])
    except (OSError, ValueError, TypeError, KeyError):
        return {}
    windows = {}
    for name in ('five_hour', 'seven_day'):
        value = raw.get(name) or {}
        try:
            used = float(value['used_percentage'])
            reset = float(value['resets_at'])
        except (ValueError, TypeError, KeyError):
            continue
        if 0 <= used <= 100 and reset > 0:
            windows[name] = {'used_percentage': used, 'resets_at': reset}
    return {'observed_at': observed, 'windows': windows} if windows else {}


def read_status_health(path):
    try:
        raw = json.loads(Path(path).read_text(encoding='utf-8'))
        observed = float(raw['observed_at'])
        if observed <= 0 or not isinstance(raw.get('has_rate_limits'), bool):
            return {}
        return {'observed_at': observed, 'has_rate_limits': raw['has_rate_limits']}
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return {}


class ClaudeUsageIndex:
    def __init__(self, root, database):
        self.root = Path(root)
        self.database = Path(database)

    def _files(self):
        cutoff = time.time() - 8 * 86400
        try:
            projects = self.root.iterdir()
            for project in projects:
                if project.is_symlink() or not project.is_dir():
                    continue
                for path in project.glob('*.jsonl'):
                    try:
                        if not path.is_symlink() and path.stat().st_mtime >= cutoff:
                            yield path
                    except OSError:
                        continue
        except OSError:
            return

    def snapshot(self):
        self.database.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.database) as db:
            db.execute('CREATE TABLE IF NOT EXISTS files (path TEXT PRIMARY KEY, offset INTEGER NOT NULL)')
            db.execute('''CREATE TABLE IF NOT EXISTS messages (
                id TEXT PRIMARY KEY, day TEXT NOT NULL, model TEXT NOT NULL,
                input_tokens INTEGER NOT NULL, output_tokens INTEGER NOT NULL,
                cache_creation_input_tokens INTEGER NOT NULL,
                cache_read_input_tokens INTEGER NOT NULL)''')
            scanned = 0
            for path in self._files():
                name = str(path)
                row = db.execute('SELECT offset FROM files WHERE path=?', (name,)).fetchone()
                offset = row[0] if row else 0
                try:
                    size = path.stat().st_size
                    if size < offset:
                        offset = 0
                    if size == offset:
                        continue
                    with path.open('rb') as stream:
                        stream.seek(offset)
                        while True:
                            line = stream.readline()
                            if not line:
                                break
                            if not line.endswith(b'\n'):
                                break
                            if len(line) > 16 * 1024 * 1024:
                                continue
                            try:
                                record = json.loads(line)
                            except (ValueError, UnicodeError):
                                continue
                            if not isinstance(record, dict) or record.get('type') != 'assistant':
                                continue
                            message = record.get('message') or {}
                            if not isinstance(message, dict) or not isinstance(message.get('usage'), dict):
                                continue
                            message_id = message.get('id')
                            day = _day(record.get('timestamp'))
                            if not message_id or not day:
                                continue
                            usage = message['usage']
                            try:
                                counts = [max(0, int(usage.get(key) or 0)) for key in FIELDS]
                            except (ValueError, TypeError):
                                continue
                            db.execute('''INSERT INTO messages VALUES (?,?,?,?,?,?,?)
                                ON CONFLICT(id) DO UPDATE SET
                                input_tokens=MAX(input_tokens,excluded.input_tokens),
                                output_tokens=MAX(output_tokens,excluded.output_tokens),
                                cache_creation_input_tokens=MAX(cache_creation_input_tokens,excluded.cache_creation_input_tokens),
                                cache_read_input_tokens=MAX(cache_read_input_tokens,excluded.cache_read_input_tokens)''',
                                (str(message_id), day, str(message.get('model') or ''), *counts))
                        offset = stream.tell() if line.endswith(b'\n') else stream.tell() - len(line)
                    db.execute('INSERT OR REPLACE INTO files VALUES (?,?)', (name, offset))
                    scanned += 1
                except (OSError, ValueError, TypeError):
                    continue
            cutoff_day = (datetime.now().astimezone().date() - timedelta(days=6)).isoformat()
            rows = db.execute('''SELECT day, SUM(input_tokens), SUM(output_tokens),
                SUM(cache_creation_input_tokens), SUM(cache_read_input_tokens)
                FROM messages WHERE day>=? GROUP BY day ORDER BY day''', (cutoff_day,)).fetchall()
        days = []
        for day, input_tokens, output_tokens, cache_creation, cache_read in rows:
            days.append({'date': day, 'input': input_tokens, 'output': output_tokens,
                         'cache_creation': cache_creation, 'cache_read': cache_read,
                         'total': input_tokens + output_tokens + cache_creation + cache_read})
        return {'days': days, 'total_7d': sum(day['total'] for day in days),
                'scanned_files': scanned, 'updated_at': time.time()}
