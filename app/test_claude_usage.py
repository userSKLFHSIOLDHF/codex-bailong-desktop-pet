import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from claude_usage import ClaudeUsageIndex, read_limits, read_status_health


class ClaudeUsageTests(unittest.TestCase):
    def test_incremental_totals_deduplicate_streamed_message_usage(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / 'projects'
            project = root / 'sample'
            project.mkdir(parents=True)
            session = project / 'session.jsonl'
            now = datetime.now().astimezone().isoformat()
            def append(output):
                row = {'type': 'assistant', 'timestamp': now,
                       'message': {'id': 'message-1', 'model': 'claude-test',
                                   'usage': {'input_tokens': 10, 'output_tokens': output,
                                             'cache_creation_input_tokens': 2,
                                             'cache_read_input_tokens': 3},
                                   'content': [{'type': 'text', 'text': 'private'}]}}
                with session.open('a', encoding='utf-8') as stream:
                    stream.write(json.dumps(row) + '\n')
            append(4)
            index = ClaudeUsageIndex(root, Path(temp) / 'usage.sqlite3')
            self.assertEqual(index.snapshot()['total_7d'], 19)
            append(7)
            self.assertEqual(index.snapshot()['total_7d'], 22)
            self.assertEqual(index.snapshot()['total_7d'], 22)

    def test_limits_accept_valid_windows_only(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'limits.json'
            path.write_text(json.dumps({'observed_at': 100, 'five_hour': {
                'used_percentage': 35, 'resets_at': 200}, 'seven_day': {
                'used_percentage': 135, 'resets_at': 300}}))
            result = read_limits(path)
            self.assertEqual(result['windows']['five_hour']['used_percentage'], 35)
            self.assertNotIn('seven_day', result['windows'])

    def test_reads_only_status_health_metadata(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'health.json'
            path.write_text(json.dumps({'observed_at': 100, 'has_rate_limits': False,
                                        'session_id': 'private'}))
            self.assertEqual(read_status_health(path),
                             {'observed_at': 100, 'has_rate_limits': False})


if __name__ == '__main__':
    unittest.main()
