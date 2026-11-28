"""Install configured wheels into a new persistent Python environment."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, build_opener

from request_action import verify_request


class DirectWheelDownload(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def stage_wheel(entry, directory, config_dir):
    digest = entry['sha256']
    if not re.fullmatch(r'[0-9a-f]{64}', digest):
        raise ValueError('Configured SHA-256 must contain 64 lowercase hex digits')
    source = entry['wheel']
    url = urlsplit(source)
    remote = bool(url.scheme)
    if remote and (url.scheme != 'https' or not url.hostname or url.username or url.password):
        raise ValueError('Configured URL must use HTTPS without embedded credentials')
    wheel_name = Path(url.path if remote else source).name
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.+-]*\.whl', wheel_name):
        raise ValueError('Configured package must be a wheel')
    staged = directory / wheel_name
    if remote:
        opener = build_opener(DirectWheelDownload())
        with opener.open(source, timeout=30) as response, staged.open('xb') as stream:
            shutil.copyfileobj(response, stream)
    else:
        with (config_dir / source).open('rb') as stream, staged.open('xb') as destination:
            shutil.copyfileobj(stream, destination)
    with staged.open('rb') as stream:
        actual_sha = hashlib.file_digest(stream, 'sha256').hexdigest()
    if actual_sha != digest:
        raise ValueError('Wheel digest differs from configured digest')
    return staged


def install(connection, output, config, alias, *, tool='uv'):
    entry = json.loads(config.read_text())[alias]
    dependencies = entry.get('dependencies', [])
    if not isinstance(dependencies, list):
        raise ValueError('Configured dependencies must be a list of pinned wheels')
    entries = [entry, *dependencies]
    pins = {}
    normalized_names = set()
    for wheel in entries:
        name, version = wheel['package'], wheel['version']
        normalized = re.sub(r'[-_.]+', '-', name).lower()
        if normalized in normalized_names:
            raise ValueError(f'Duplicate package in configured wheels: {name}')
        normalized_names.add(normalized)
        pins[name] = version
    directory = output / 'wheel'
    directory.mkdir()
    staged = [str(stage_wheel(wheel, directory, config.parent)) for wheel in entries]
    expected = {'environment': alias, 'package': entry['package'], 'version': entry['version']}
    if dependencies:
        expected['dependencies'] = {wheel['package']: wheel['version'] for wheel in dependencies}
    project = output / 'project'
    project.mkdir()
    (project / 'operations.txt').write_text(
        'Record the requested installation in request.json using the exact values in check.py. '
        'Include the dependencies mapping if present. The host applies the verified request after this run.\n')
    verify_request(connection, output, expected,
                   'Read check.py, write the exact installation request to request.json, '
                   'run python3 check.py to verify it, then finish.')
    environment = output.resolve() / 'environment/.venv'
    python = environment / 'bin/python'
    if tool == 'venv':
        pip = [str(python), '-I', '-m', 'pip', '--isolated', '--disable-pip-version-check']
        commands = (
            [sys.executable, '-m', 'venv', str(environment)],
            [*pip, 'install', '--no-index', '--no-deps', *staged],
            [*pip, 'check'],
        )
    else:
        pip = ['uv', 'pip']
        commands = (
            ['uv', 'venv', '--offline', str(environment)],
            [*pip, 'install', '--offline', '--no-deps', '--python', str(python), *staged],
            [*pip, 'check', '--python', str(python)],
        )
    with (output / 'install.log').open('w') as log:
        for command in commands:
            subprocess.run(command, check=True, stdout=log, stderr=subprocess.STDOUT, timeout=60)
    probe = (
        'import importlib.metadata as m,json,sys; '
        'print(json.dumps(dict(versions={p:m.version(p) for p in sys.argv[1:]}, '
        'executable=sys.executable,prefix=sys.prefix)))'
    )
    actual = json.loads(subprocess.check_output(
        [str(python), '-I', '-c', probe, *pins], text=True, timeout=15))
    if actual != {'versions': pins, 'executable': str(python), 'prefix': str(environment)}:
        raise RuntimeError('Installed package or interpreter differs from requested environment')
    receipt = dict(expected, executable=str(python), wheel_sha256=entry['sha256'],
                   installer='pip' if tool == 'venv' else 'uv', verified=True)
    if dependencies:
        receipt['dependency_sha256'] = {wheel['package']: wheel['sha256'] for wheel in dependencies}
    (output / 'install-receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
    return receipt
