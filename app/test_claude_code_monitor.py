import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from claude_code_monitor import ClaudeCodeMonitor


class ClaudeCodeMonitorTests(unittest.TestCase):
    def test_new_turn_reports_progress_and_completion_without_prompt_text(self):
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp) / 'sample-project'
            project.mkdir()
            path = project / '11111111-1111-1111-1111-111111111111.jsonl'
            def append(*records):
                with path.open('a', encoding='utf-8') as stream:
                    for record in records:
                        stream.write(json.dumps(record) + '\n')

            append({'type': 'user', 'uuid': 'old', 'message': {'content': 'private old prompt'}},
                   {'type': 'assistant', 'message': {'stop_reason': 'end_turn', 'content': []}})
            monitor = ClaudeCodeMonitor(temp)
            self.assertEqual(monitor.poll(), [])
            append({'type': 'user', 'uuid': 'turn-2', 'cwd': '/private/secret/sample-project',
                    'message': {'content': 'private new prompt'}},
                   {'type': 'assistant', 'message': {'stop_reason': 'tool_use',
                                                     'content': [{'type': 'tool_use', 'input': {'secret': 'private'}}]}},
                   {'type': 'user', 'message': {'content': [{'type': 'tool_result', 'content': 'private result'}]}},
                   {'type': 'assistant', 'message': {'stop_reason': 'end_turn', 'content': [{'type': 'text', 'text': 'private answer'}]}})
            events = monitor.poll()
            self.assertEqual([event['kind'] for event in events], ['status', 'status', 'complete'])
            self.assertEqual([event['state'] for event in events], ['thinking', 'working', 'complete'])
            self.assertTrue(all(event['source'] == 'claude' and event['turn'] == 'turn-2' for event in events))
            self.assertNotIn('private', repr(events))
            self.assertEqual(monitor.poll(), [])

    def test_partial_records_and_sidechain_do_not_create_false_tasks(self):
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp) / 'project'
            project.mkdir()
            path = project / '22222222-2222-2222-2222-222222222222.jsonl'
            path.write_text('{}\n')
            monitor = ClaudeCodeMonitor(temp)
            monitor.poll()
            with path.open('ab') as stream:
                stream.write(b'{"type":"user","uuid":"partial","message":{"content":"secret"}')
            self.assertEqual(monitor.poll(), [])
            with path.open('ab') as stream:
                stream.write(b'}\n')
                stream.write(json.dumps({'type': 'assistant', 'isSidechain': True,
                                         'message': {'stop_reason': 'end_turn'}}).encode() + b'\n')
            events = monitor.poll()
            self.assertEqual(len(events), 1)
            self.assertEqual(events[0]['state'], 'thinking')

    def test_hook_waiting_and_completion_do_not_duplicate_log_completion(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / 'projects'
            project = root / 'sample'
            project.mkdir(parents=True)
            path = project / '33333333-3333-3333-3333-333333333333.jsonl'
            path.write_text(json.dumps({'type':'user','uuid':'turn-3','message':{'content':'prompt'}}) + '\n')
            hook = Path(temp) / 'events.jsonl'
            monitor = ClaudeCodeMonitor(root, events_path=hook)
            monitor.poll()
            with hook.open('a') as stream:
                stream.write(json.dumps({'event':'waiting','session_id':path.stem}) + '\n')
            self.assertEqual([event['state'] for event in monitor.poll()], ['waiting'])
            with hook.open('a') as stream:
                stream.write(json.dumps({'event':'complete','session_id':path.stem}) + '\n')
            self.assertEqual([event['kind'] for event in monitor.poll()], ['complete'])
            with path.open('a') as stream:
                stream.write(json.dumps({'type':'assistant','message':{'stop_reason':'end_turn'}}) + '\n')
            self.assertEqual(monitor.poll(), [])

    def test_quiet_existing_task_requires_matching_claude_code_process(self):
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp) / 'project'
            project.mkdir()
            path = project / '44444444-4444-4444-4444-444444444444.jsonl'
            path.write_text(json.dumps({'type':'user','uuid':'turn-4','cwd':'/work/project',
                                        'message':{'content':'private prompt'}}) + '\n')
            old = time.time() - 600
            os.utime(path,(old,old))
            with patch.object(ClaudeCodeMonitor,'_live_workdirs',return_value=set()):
                self.assertEqual(ClaudeCodeMonitor(temp).poll(),[])
            with patch.object(ClaudeCodeMonitor,'_live_workdirs',return_value={'/work/project'}):
                events = ClaudeCodeMonitor(temp).poll()
            self.assertEqual([(e['kind'],e['state']) for e in events],[('status','thinking')])
            self.assertNotIn('private',repr(events))


if __name__ == '__main__':
    unittest.main()
