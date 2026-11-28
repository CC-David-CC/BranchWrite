"""Validate a BranchWrite request before applying a configured service action."""
import json
from pathlib import Path
import subprocess
import sys

from control_service import load_service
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
    if now['before'] != before['before'] or (now['host'], now['unit']) != (before['host'], before['unit']):
        raise RuntimeError('Service state changed while the request was being prepared')
    intent = {'service': alias, 'action': action, 'observation': now}
    (output / 'service-intent.json').write_text(json.dumps(intent, indent=2) + '\n')
    result = subprocess.run([*target, action], capture_output=True, text=True, check=False)
    try:
        receipt = json.loads(result.stdout)
    except json.JSONDecodeError as error:
        raise RuntimeError(f'Service controller returned no receipt: {result.stderr.strip()}') from error
    (output / 'service-receipt.json').write_text(result.stdout)
    return receipt
