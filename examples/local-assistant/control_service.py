"""Observe or change a configured systemd service."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import shlex
import subprocess


def systemctl(host, *args, scope='user'):
    options = ['--system', '--no-ask-password'] if scope == 'system' else ['--user']
    command = ['systemctl', *options, *args]
    if host is not None:
        command = ['ssh', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=5',
                   host, shlex.join(command)]
    return subprocess.run(command, capture_output=True,
                          text=True, timeout=30, check=False)


def observe(host, unit, scope='user'):
    result = systemctl(host, 'show', '-p', 'LoadState,ActiveState,SubState,MainPID,InvocationID', '--', unit,
                       scope=scope)
    if result.returncode:
        raise RuntimeError(result.stderr.strip())
    state = dict(line.split('=', 1) for line in result.stdout.splitlines() if '=' in line)
    if not state.get('LoadState') or not state.get('ActiveState'):
        raise RuntimeError('systemctl did not return LoadState and ActiveState')
    return state


def load_service(config, alias, action):
    entry = json.loads(config.read_text()).get(alias)
    host = None
    unit = entry
    scope = 'user'
    if isinstance(entry, dict) and {'host', 'unit'} <= entry.keys() <= {'host', 'unit', 'actions', 'scope'}:
        host, unit = entry['host'], entry['unit']
        if host is not None and (
            not isinstance(host, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', host)
        ):
            raise ValueError('invalid configured SSH alias')
        scope = entry.get('scope', 'user')
        if scope not in ('user', 'system'):
            raise ValueError('invalid configured systemd scope')
        actions = entry.get('actions', [] if scope == 'system' else ['start', 'stop'])
        if not isinstance(actions, list) or any(action not in ('start', 'stop') for action in actions):
            raise ValueError('invalid configured service actions')
        if action != 'status' and action not in actions:
            raise ValueError(f'{action} is disabled for this service')
    if not isinstance(unit, str) or not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.@-]*\.service', unit):
        raise ValueError('unknown or invalid configured service')
    return host, unit, scope


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('config', type=Path)
    parser.add_argument('alias')
    parser.add_argument('action', choices=('status', 'start', 'stop'))
    parser.add_argument('--expected-intent', type=Path, help='require the saved service observation')
    args = parser.parse_args()
    if args.expected_intent is not None and args.action == 'status':
        parser.error('--expected-intent applies only to start or stop')
    try:
        host, unit, scope = load_service(args.config, args.alias, args.action)
    except ValueError as error:
        parser.error(str(error))
    before = observe(host, unit, scope)
    receipt = dict(alias=args.alias, unit=unit, host=host, scope=scope, action=args.action,
                   before=before, after=before, exit_code=None, verified=True)
    if args.expected_intent is not None and not matches_intent(args.expected_intent, receipt):
        receipt.update(after=before, verified=False, outcome='precondition_changed')
    elif args.action != 'status':
        receipt.update(apply_transition(host, unit, args.action, scope))
    receipt['observed_at'] = datetime.now(timezone.utc).isoformat()
    print(json.dumps(receipt))
    return 0 if receipt['verified'] else 1


def matches_intent(path, receipt):
    intent = json.loads(path.read_text())
    observation = intent['observation']
    return (intent['service'] == receipt['alias'] and intent['action'] == receipt['action']
            and all(observation[field] == receipt[field] for field in ('alias', 'host', 'unit', 'scope'))
            and observation['after'] == receipt['before'])


def apply_transition(host, unit, action, scope='user'):
    exit_code = None
    operation_error = None
    uncertain = False
    try:
        operation = systemctl(host, action, '--', unit, scope=scope)
        exit_code = operation.returncode
        uncertain = host is not None and exit_code == 255
        if exit_code:
            operation_error = operation.stderr.strip() or f'Command exited {exit_code}'
    except subprocess.TimeoutExpired:
        uncertain = True
        operation_error = 'Service command timed out'
    except OSError as error:
        operation_error = str(error)

    after = None
    observation_error = None
    try:
        after = observe(host, unit, scope)
    except (OSError, RuntimeError, subprocess.TimeoutExpired) as error:
        observation_error = str(error)

    target = {'start': 'active', 'stop': 'inactive'}[action]
    target_observed = after is not None and after.get('ActiveState') == target
    verified = exit_code == 0 and target_observed
    if uncertain or after is None:
        outcome = 'uncertain'
    elif verified:
        outcome = 'verified'
    else:
        outcome = 'failed'
    return dict(after=after, exit_code=exit_code, verified=verified, outcome=outcome,
                target_observed=target_observed, operation_error=operation_error,
                observation_error=observation_error)



if __name__ == '__main__':
    raise SystemExit(main())
