"""Observe or change a configured local systemd user service."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess


def systemctl(*args):
    return subprocess.run(['systemctl', '--user', *args], capture_output=True,
                          text=True, timeout=30, check=False)


def observe(unit):
    result = systemctl('show', '-p', 'ActiveState,SubState,MainPID,InvocationID', '--', unit)
    if result.returncode:
        raise RuntimeError(result.stderr.strip())
    return dict(line.split('=', 1) for line in result.stdout.splitlines() if '=' in line)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('config', type=Path)
    parser.add_argument('alias')
    parser.add_argument('action', choices=('status', 'start', 'stop'))
    args = parser.parse_args()
    unit = json.loads(args.config.read_text()).get(args.alias)
    if not isinstance(unit, str) or not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.@-]*\.service', unit):
        parser.error('unknown or invalid configured service')
    before = observe(unit)
    if args.action == 'status':
        after, exit_code, verified = before, None, True
    else:
        operation = systemctl(args.action, '--', unit)
        after, exit_code = observe(unit), operation.returncode
        target = {'start': 'active', 'stop': 'inactive'}[args.action]
        verified = exit_code == 0 and after.get('ActiveState') == target
    print(json.dumps(dict(alias=args.alias, unit=unit, action=args.action,
                         observed_at=datetime.now(timezone.utc).isoformat(),
                         before=before, after=after, exit_code=exit_code, verified=verified)))
    return 0 if verified else 1


if __name__ == '__main__':
    raise SystemExit(main())
