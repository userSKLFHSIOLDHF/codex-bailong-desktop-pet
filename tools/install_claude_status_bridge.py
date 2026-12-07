"""Install Bailong's Claude event and quota bridges without replacing user commands."""
import json
import os
import shlex
import shutil
from pathlib import Path


def install(settings_path=None, data_dir=None):
    settings = Path(settings_path) if settings_path else Path.home() / '.claude' / 'settings.json'
    data = Path(data_dir) if data_dir else Path.home() / 'Library' / 'Application Support' / 'BailongEnhanced'
    try:
        config = json.loads(settings.read_text(encoding='utf-8'))
    except FileNotFoundError:
        config = {}
    if not isinstance(config, dict):
        raise ValueError('Claude settings.json must contain a JSON object')
    current = config.get('statusLine') or {}
    if not isinstance(current, dict) or current.get('type', 'command') != 'command':
        raise ValueError('Existing Claude statusLine is not a command')
    data.mkdir(parents=True, exist_ok=True)
    bridge = data / 'claude_status_bridge.py'
    event_bridge = data / 'claude_event_bridge.py'
    original = data / 'claude-status-original.json'
    output = data / 'claude-limits.json'
    health = data / 'claude-status-health.json'
    shutil.copyfile(Path(__file__).with_name('claude_status_bridge.py'), bridge)
    shutil.copyfile(Path(__file__).with_name('claude_event_bridge.py'), event_bridge)
    backup = settings.with_name('settings.json.bailong-backup')
    if settings.exists() and not backup.exists():
        shutil.copy2(settings, backup)
    changed = False
    if 'claude_status_bridge.py' not in str(current.get('command', '')):
        original.write_text(json.dumps({'command': current.get('command', '')}), encoding='utf-8')
        os.chmod(original, 0o600)
        command = ' '.join(shlex.quote(value) for value in
                           ('/usr/bin/python3', str(bridge), '--output', str(output),
                            '--original', str(original), '--health', str(health)))
        config['statusLine'] = dict(current, type='command', command=command)
        changed = True
    elif '--health' not in str(current.get('command', '')):
        config['statusLine'] = dict(current, command=current['command'] +
                                    ' --health ' + shlex.quote(str(health)))
        changed = True
    hooks = config.setdefault('hooks', {})
    if not isinstance(hooks, dict):
        raise ValueError('Claude hooks must contain a JSON object')
    event_command = ' '.join(shlex.quote(value) for value in
                             ('/usr/bin/python3', str(event_bridge), '--output', str(data / 'claude-events.jsonl')))
    for name in ('PermissionRequest', 'Stop'):
        entries = hooks.setdefault(name, [])
        if not isinstance(entries, list):
            raise ValueError('Claude hook entries must be arrays')
        if not any('claude_event_bridge.py' in str(entry) for entry in entries):
            entries.append({'hooks': [{'type': 'command', 'command': event_command}]})
            changed = True
    if not changed:
        return False
    settings.parent.mkdir(parents=True, exist_ok=True)
    temp = settings.with_name(settings.name + '.bailong-tmp')
    temp.write_text(json.dumps(config, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    os.chmod(temp, 0o600)
    os.replace(temp, settings)
    return True


if __name__ == '__main__':
    changed = install()
    print('Claude Code 联动桥接已安装' if changed else 'Claude Code 联动桥接已存在')
