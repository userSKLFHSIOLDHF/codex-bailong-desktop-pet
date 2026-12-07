import json
import tempfile
import unittest
from pathlib import Path

from tools.claude_status_bridge import capture, capture_health
from tools.claude_event_bridge import capture as capture_event
from tools.install_claude_status_bridge import install


class ClaudeBridgeTests(unittest.TestCase):
    def test_health_records_missing_limits_without_session_content(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / 'health.json'
            payload = json.dumps({'session_id': 'private-session', 'cwd': '/private/path'}).encode()
            self.assertTrue(capture_health(payload, output))
            saved = json.loads(output.read_text())
            self.assertFalse(saved['has_rate_limits'])
            self.assertGreater(saved['observed_at'], 0)
            self.assertNotIn('private', output.read_text())

    def test_captures_limits_without_session_content(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / 'limits.json'
            payload = json.dumps({'session_id': 'private-session', 'cwd': '/private/path',
                                  'rate_limits': {'five_hour': {'used_percentage': 42,
                                                               'resets_at': 200}}}).encode()
            self.assertTrue(capture(payload, output))
            saved = output.read_text()
            self.assertIn('five_hour', saved)
            self.assertNotIn('private', saved)

    def test_install_preserves_existing_status_line_and_other_settings(self):
        with tempfile.TemporaryDirectory() as temp:
            settings = Path(temp) / '.claude' / 'settings.json'
            settings.parent.mkdir()
            settings.write_text(json.dumps({'statusLine': {'type': 'command',
                                                           'command': 'printf old', 'padding': 2},
                                            'hooks': {'Stop': [{'hooks':[{'type':'command','command':'printf existing'}]}]}}))
            data = Path(temp) / 'data'
            self.assertTrue(install(settings, data))
            config = json.loads(settings.read_text())
            self.assertEqual(config['statusLine']['padding'], 2)
            self.assertEqual(config['hooks']['Stop'][0]['hooks'][0]['command'], 'printf existing')
            self.assertIn('claude_event_bridge.py', str(config['hooks']['Stop'][1]))
            self.assertIn('claude_event_bridge.py', str(config['hooks']['PermissionRequest'][0]))
            self.assertIn('claude_status_bridge.py', config['statusLine']['command'])
            self.assertIn('--health', config['statusLine']['command'])
            self.assertEqual(json.loads((data / 'claude-status-original.json').read_text())['command'], 'printf old')
            self.assertFalse(install(settings, data))

    def test_upgrades_existing_bridge_without_replacing_original_command(self):
        with tempfile.TemporaryDirectory() as temp:
            settings = Path(temp) / 'settings.json'
            data = Path(temp) / 'data'
            old = 'python bridge/claude_status_bridge.py --output out --original original'
            settings.write_text(json.dumps({'statusLine': {'type': 'command', 'command': old}}))
            self.assertTrue(install(settings, data))
            command = json.loads(settings.read_text())['statusLine']['command']
            self.assertEqual(command.count('--health'), 1)
            self.assertTrue(command.startswith(old))
            self.assertFalse(install(settings, data))

    def test_event_bridge_writes_only_lifecycle_metadata(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / 'events.jsonl'
            payload = json.dumps({'hook_event_name':'PermissionRequest','session_id':'session-1',
                                  'tool_input':{'secret':'private'}}).encode()
            self.assertTrue(capture_event(payload, output))
            saved = output.read_text()
            self.assertEqual(json.loads(saved)['event'], 'waiting')
            self.assertNotIn('private', saved)


if __name__ == '__main__':
    unittest.main()
