"""Install a configured wheel into a new persistent Python environment."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

from request_action import verify_request


def install(connection, output, config, alias):
    entry = json.loads(config.read_text())[alias]
    wheel = (config.parent / entry['wheel']).resolve(strict=True)
    if wheel.suffix != '.whl':
        raise ValueError('Configured package must be a wheel')
    staged = output / 'wheel' / wheel.name
    staged.parent.mkdir()
    shutil.copyfile(wheel, staged)
    with staged.open('rb') as stream:
        actual_sha = hashlib.file_digest(stream, 'sha256').hexdigest()
    if actual_sha != entry['sha256']:
        raise ValueError('Wheel digest differs from configured digest')
    expected = {'environment': alias, 'package': entry['package'], 'version': entry['version']}
    project = output / 'project'
    project.mkdir()
    (project / 'operations.txt').write_text(
        'Record the requested installation in request.json with environment, package, and version fields. '
        'The host applies the verified request after this run.\n')
    verify_request(connection, output, expected,
                   f"Request installation of {entry['package']} {entry['version']} in {alias}. Verify and finish.")
    environment = output.resolve() / 'environment/.venv'
    python = environment / 'bin/python'
    with (output / 'install.log').open('w') as log:
        for command in (['uv', 'venv', '--offline', str(environment)],
                        ['uv', 'pip', 'install', '--offline', '--no-deps', '--python', str(python), str(staged)],
                        ['uv', 'pip', 'check', '--python', str(python)]):
            subprocess.run(command, check=True, stdout=log, stderr=subprocess.STDOUT, timeout=60)
    probe = (
        'import importlib.metadata as m,json,sys; '
        'print(json.dumps(dict(version=m.version(sys.argv[1]),executable=sys.executable,prefix=sys.prefix)))'
    )
    actual = json.loads(subprocess.check_output(
        [str(python), '-I', '-c', probe, entry['package']], text=True, timeout=15))
    if actual != {'version': entry['version'], 'executable': str(python), 'prefix': str(environment)}:
        raise RuntimeError('Installed package or interpreter differs from requested environment')
    receipt = dict(expected, executable=str(python), wheel_sha256=actual_sha, verified=True)
    (output / 'install-receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
    return receipt
