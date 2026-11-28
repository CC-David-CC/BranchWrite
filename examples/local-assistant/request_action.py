"""Require a verified BranchWrite request matching a host-selected action."""
import json
import subprocess
import sys


def verify_request(connection, output, expected, task):
    project = output / 'project'
    state = output / 'state'
    (project / 'check.py').write_text(
        'import json\nfrom pathlib import Path\n'
        + f"assert json.loads(Path('request.json').read_text()) == {expected!r}\n")
    command = [
        sys.executable, '-m', 'branchwrite', 'code', str(project),
        '--connection', str(connection), '--state', str(state),
        '--thinking', 'off', '--instructions', 'compact-finish-request',
        '--read', 'operations.txt', '--read', 'check.py', '--create', 'request.json',
        '--test-command', 'python3 check.py', '--max-steps', '256',
        '--task', task,
    ]
    log = output / 'model.log'
    with log.open('w') as stream:
        subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT, check=True)
    final = json.loads(log.read_text().splitlines()[-1])
    request = json.loads((state / 'world/workspace/request.json').read_text())
    if final.get('status') != 'complete' or final.get('verified') is not True or request != expected:
        raise RuntimeError('BranchWrite request did not match the configured action')
    return final
