"""Create and independently verify an isolated Python environment."""
import json
import subprocess
import sys

from request_action import verify_request


def create_environment(connection, output, tool):
    project = output / 'project'
    project.mkdir()
    expected = {'action': 'create_environment', 'tool': tool}
    (project / 'operations.txt').write_text(
        'Create request.json with action create_environment and tool set to the requested tool. '
        'The host creates the environment after verifying the request.\n')
    verify_request(
        connection, output, expected,
        f'Create request.json with action create_environment and tool {tool}. '
        'Run python3 check.py to verify the request, then finish.',
    )
    target = output.resolve() / 'environment' / '.venv'
    python = target / 'bin' / 'python'
    commands = {
        'uv': ['uv', 'venv', '--offline', '--python', sys.executable, str(target)],
        'venv': [sys.executable, '-m', 'venv', str(target)],
    }
    with (output / 'environment.log').open('w') as log:
        subprocess.run(commands[tool], stdout=log, stderr=subprocess.STDOUT, timeout=60, check=True)
    probe = (
        'import json,sys; print(json.dumps(dict(executable=sys.executable, prefix=sys.prefix, '
        'base_prefix=sys.base_prefix, python_version=sys.version.split()[0])))'
    )
    observed = json.loads(subprocess.check_output([str(python), '-I', '-c', probe], text=True, timeout=15))
    if (observed['executable'] != str(python) or observed['prefix'] != str(target)
            or observed['prefix'] == observed['base_prefix']):
        raise RuntimeError('Created environment did not pass the isolation check')
    receipt = dict(expected, **observed, verified=True)
    (output / 'environment-receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
    return receipt
