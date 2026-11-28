"""Observe or change a configured systemd user service."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import shlex
import subprocess


def systemctl(host, *args):
    command = ['systemctl', '--user', *args]
    if host is not None:
        command = ['ssh', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=5',
                   host, shlex.join(command)]
    return subprocess.run(command, capture_output=True,
                          text=True, timeout=30, check=False)


def observe(host, unit):
    result = systemctl(host, 'show', '-p', 'ActiveState,SubState,MainPID,InvocationID', '--', unit)
    if result.returncode:
        raise RuntimeError(result.stderr.strip())
    return dict(line.split('=', 1) for line in result.stdout.splitlines() if '=' in line)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('config', type=Path)
    parser.add_argument('alias')
    parser.add_argument('action', choices=('status', 'start', 'stop'))
    args = parser.parse_args()
    entry = json.loads(args.config.read_text()).get(args.alias)
    host = None
    unit = entry
    if isinstance(entry, dict) and set(entry) == {'host', 'unit'}:
        host, unit = entry['host'], entry['unit']
        if not isinstance(host, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', host):
            parser.error('invalid configured SSH alias')
    if not isinstance(unit, str) or not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.@-]*\.service', unit):
        parser.error('unknown or invalid configured service')
    before = observe(host, unit)
    if args.action == 'status':
        after, exit_code, verified = before, None, True
    else:
        operation = systemctl(host, args.action, '--', unit)
        after, exit_code = observe(host, unit), operation.returncode
        target = {'start': 'active', 'stop': 'inactive'}[args.action]
        verified = exit_code == 0 and after.get('ActiveState') == target
    print(json.dumps(dict(alias=args.alias, unit=unit, host=host, action=args.action,
                         observed_at=datetime.now(timezone.utc).isoformat(),
                         before=before, after=after, exit_code=exit_code, verified=verified)))
    return 0 if verified else 1


if __name__ == '__main__':
    raise SystemExit(main())
