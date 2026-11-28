"""Validate a BranchWrite request before applying a configured service action."""
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys

from control_service import load_service, observe
from request_action import verify_request


def transition(connection, output, config, alias, action):
    project = output / 'project'
    controller = Path(__file__).with_name('control_service.py')
    saved_config = output / 'service-map.json'
    saved_config.write_bytes(config.read_bytes())
    load_service(saved_config, alias, action)
    target = [sys.executable, str(controller), str(saved_config), alias]
    before = json.loads(subprocess.check_output([*target, 'status'], text=True))
    project.mkdir()
    expected = {'service': alias, 'action': action}
    (output / 'before.json').write_text(json.dumps(before, indent=2) + '\n')
    (project / 'operations.txt').write_text(
        f'Available service alias: {alias}. Create request.json with fields service and action. '
        'The controller applies the verified request after this run.\n')
    verify_request(connection, output, expected,
                   f'Request a {action} of the {alias} service via the operations guide. Verify and finish.')
    now = json.loads(subprocess.check_output([*target, 'status'], text=True))
    if any(now[field] != before[field] for field in ('before', 'host', 'unit', 'scope')):
        raise RuntimeError('Service state changed while the request was being prepared')
    intent = {'service': alias, 'action': action, 'observation': now}
    intent_path = output / 'service-intent.json'
    intent_path.write_text(json.dumps(intent, indent=2) + '\n')
    result = subprocess.run([*target, action, '--expected-intent', str(intent_path)],
                            capture_output=True, text=True, check=False)
    try:
        receipt = json.loads(result.stdout)
    except json.JSONDecodeError as error:
        raise RuntimeError(f'Service controller returned no receipt: {result.stderr.strip()}') from error
    (output / 'service-receipt.json').write_text(result.stdout)
    return receipt


def reconcile(directory):
    """Read current service state using the original run's target and intent."""
    intent = json.loads((directory / 'service-intent.json').read_text())
    alias, action = intent['service'], intent['action']
    if action not in ('start', 'stop'):
        raise ValueError('Invalid action in saved service intent')
    host, unit, scope = load_service(directory / 'service-map.json', alias, 'status')
    before = intent['observation']
    target = (alias, host, unit, scope)
    if (before['alias'], before['host'], before['unit'], before.get('scope', 'user')) != target:
        raise ValueError('Saved service mapping differs from the original intent')
    receipt_path = directory / 'service-receipt.json'
    original_receipt = json.loads(receipt_path.read_text()) if receipt_path.exists() else None
    if original_receipt is not None and (
        original_receipt['alias'], original_receipt['host'], original_receipt['unit'],
        original_receipt.get('scope', 'user'), original_receipt['action'],
    ) != (*target, action):
        raise ValueError('Saved receipt differs from the original intent')

    current = None
    observation_error = None
    try:
        current = observe(host, unit, scope)
    except (OSError, RuntimeError, subprocess.TimeoutExpired) as error:
        observation_error = str(error)
    desired = {'start': 'active', 'stop': 'inactive'}[action]
    return dict(alias=alias, host=host, unit=unit, scope=scope, action=action,
                before=before['after'], current=current, desired_state=desired,
                desired_state_observed=None if current is None else current['ActiveState'] == desired,
                original_receipt=original_receipt, observation_error=observation_error,
                observed_at=datetime.now(timezone.utc).isoformat())
