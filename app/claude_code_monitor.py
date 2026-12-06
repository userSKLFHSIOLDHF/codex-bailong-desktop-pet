"""Read Claude Code's local transcripts for task state without reading prompt text.

Claude Code writes JSONL sessions below ~/.claude/projects.  This adapter only
uses record types, IDs, stop reasons and timestamps; conversation content and
tool arguments never enter Bailong's state or diagnostics.
"""
import json
import time
from pathlib import Path


ACTIVE = {'thinking', 'working', 'responding', 'waiting'}


class ClaudeCodeMonitor:
    def __init__(self, root=None, *, events_path=None, clock=time.time):
        self.root = Path(root) if root is not None else Path.home() / '.claude' / 'projects'
        self.events_path = Path(events_path) if events_path is not None else None
        self.clock = clock
        self.files = {}
        self.last_discovery = 0
        self.live_workdirs = set()
        try:self.event_offset = self.events_path.stat().st_size if self.events_path else 0
        except OSError:self.event_offset = 0
        self.event_pending = b''

    def _discover(self):
        now = self.clock()
        if now - self.last_discovery < 10:
            return []
        self.last_discovery = now
        self.live_workdirs = self._live_workdirs()
        candidates = []
        try:
            projects = list(self.root.iterdir())
        except OSError:
            return []
        for project in projects:
            if project.is_symlink() or not project.is_dir():
                continue
            try:
                sessions = project.glob('*.jsonl')
                for path in sessions:
                    try:
                        stat = path.stat()
                    except OSError:
                        continue
                    if not path.is_symlink() and stat.st_mtime >= now - 7200 and path.stem:
                        candidates.append((stat.st_mtime, path))
            except OSError:
                continue
        selected = {path for _, path in sorted(candidates, reverse=True)[:16]}
        for path in selected:
            self.files.setdefault(path, dict(offset=0, pending=b'', turn='', state='idle',
                                             title='Claude 会话 ' + path.stem[:8], cwd='', initialized=False))
        expired=[]
        for path in list(self.files):
            if path not in selected:
                state=self.files.pop(path)
                if state['state'] in ACTIVE and state['initialized']:
                    expired.append(self._event(path,state,'status',state='interrupted',
                                               display='Claude 状态暂不可用'))
        return expired

    @staticmethod
    def _live_workdirs():
        """Claude Code's process is evidence for a quiet, already-running task."""
        try:import psutil
        except ImportError:return set()
        workdirs = set()
        try:
            processes = psutil.process_iter(['exe','cwd'])
            for process in processes:
                try:
                    exe = (process.info.get('exe') or '').lower()
                    cwd = process.info.get('cwd')
                    if cwd and ('/claude-code/' in exe or exe.endswith('/bin/claude')):
                        workdirs.add(cwd)
                except (psutil.Error, OSError):
                    continue
        except (psutil.Error, OSError):
            return set()
        return workdirs

    @staticmethod
    def _is_prompt(record):
        if record.get('type') != 'user' or record.get('isSidechain'):
            return False
        message = record.get('message') or {}
        content = message.get('content', []) if isinstance(message, dict) else []
        return not (isinstance(content, list) and content and
                    all(isinstance(item, dict) and item.get('type') == 'tool_result' for item in content))

    def _event(self, path, session_state, kind, **values):
        return dict(kind=kind, source='claude', session=path.stem, turn=session_state['turn'],
                    title=session_state['title'], conversation_name=session_state['title'], **values)

    def _consume(self, path, state, record, historical):
        if record.get('isSidechain'):
            return []
        cwd = record.get('cwd')
        if isinstance(cwd, str) and Path(cwd).name:
            state['cwd'] = cwd
            state['title'] = 'Claude · ' + Path(cwd).name[:60]
        kind = record.get('type')
        if self._is_prompt(record):
            state['turn'] = str(record.get('promptId') or record.get('uuid') or record.get('timestamp') or '')
            state['state'] = 'thinking'
            return [] if historical else [self._event(path, state, 'status', state='thinking',
                                                       display='Claude 正在思考', user_message=True,
                                                       turn_started=True)]
        if kind != 'assistant':
            return []
        if not state['turn']:
            state['turn'] = str(record.get('promptId') or record.get('uuid') or '')
        if not state['turn']:
            return []
        message = record.get('message') or {}
        if not isinstance(message, dict):
            return []
        if state['state'] == 'complete':
            return []
        stop = message.get('stop_reason')
        if stop == 'end_turn':
            if state['state'] == 'complete':
                return []
            state['state'] = 'complete'
            return [] if historical else [self._event(path, state, 'complete', state='complete',
                                                       display='Claude 任务已完成')]
        content = message.get('content') or []
        types = {item.get('type') for item in content if isinstance(item, dict)} if isinstance(content, list) else set()
        next_state = 'working' if 'tool_use' in types else 'responding' if 'text' in types else 'thinking'
        if next_state == state['state']:
            return []
        state['state'] = next_state
        labels = {'working': 'Claude 正在执行', 'responding': 'Claude 正在回复', 'thinking': 'Claude 正在思考'}
        return [] if historical else [self._event(path, state, 'status', state=next_state,
                                                   display=labels[next_state])]

    def poll(self):
        events = self._discover()
        for path, state in list(self.files.items()):
            try:
                stat = path.stat()
                if stat.st_size < state['offset']:
                    state.update(offset=0, pending=b'', turn='', state='idle', initialized=False)
                with path.open('rb') as stream:
                    if state['offset'] == 0 and not state['initialized'] and stat.st_size > 4 * 1024 * 1024:
                        stream.seek(stat.st_size - 4 * 1024 * 1024)
                        stream.readline()  # Ignore the truncated first record.
                        state['offset'] = stream.tell()
                    stream.seek(state['offset'])
                    data = stream.read(2 * 1024 * 1024)
                    state['offset'] = stream.tell()
            except OSError:
                continue
            if not data:
                continue
            lines = (state['pending'] + data).split(b'\n')
            state['pending'] = lines.pop()[:1024 * 1024]
            historical = not state['initialized']
            for line in lines:
                if len(line) > 1024 * 1024:
                    continue
                try:
                    record = json.loads(line)
                except (ValueError, UnicodeError):
                    continue
                if isinstance(record, dict):
                    events.extend(self._consume(path, state, record, historical))
            if historical and state['offset'] >= stat.st_size:
                state['initialized'] = True
                live = state.get('cwd') in self.live_workdirs
                if state['state'] in ACTIVE and (stat.st_mtime >= self.clock() - 120 or live):
                    events.append(self._event(path, state, 'status', state=state['state'],
                                              display='Claude 正在处理任务', historical_snapshot=True))
        events.extend(self._read_hook_events())
        return events

    def _read_hook_events(self):
        if self.events_path is None:
            return []
        try:
            size = self.events_path.stat().st_size
            if size < self.event_offset:
                self.event_offset = 0;self.event_pending = b''
            with self.events_path.open('rb') as stream:
                stream.seek(self.event_offset)
                data = stream.read(65536)
                self.event_offset = stream.tell()
        except OSError:
            return []
        if not data:
            return []
        lines = (self.event_pending + data).split(b'\n')
        self.event_pending = lines.pop()[:1024]
        by_id = {path.stem: (path, state) for path, state in self.files.items()}
        events = []
        for line in lines:
            try:record = json.loads(line)
            except (ValueError, UnicodeError):continue
            if not isinstance(record, dict):continue
            matched = by_id.get(record.get('session_id'))
            if not matched:continue
            path,state = matched
            if not state['turn']:continue
            if record.get('event') == 'waiting' and state['state'] in ACTIVE and state['state'] != 'waiting':
                state['state'] = 'waiting'
                events.append(self._event(path,state,'status',state='waiting',
                                          display='Claude 等待你的授权',waiting_reason='permission'))
            elif record.get('event') == 'complete' and state['state'] in ACTIVE:
                state['state'] = 'complete'
                events.append(self._event(path,state,'complete',state='complete',display='Claude 任务已完成'))
        return events
