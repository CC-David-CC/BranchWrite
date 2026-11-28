"""Install a configured wheel into a new persistent Python environment."""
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


def install(connection, output, config, alias, *, tool="uv"):
    entry = json.loads(config.read_text())[alias]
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
    staged = output / 'wheel' / wheel_name
    staged.parent.mkdir()
    if remote:
        opener = build_opener(DirectWheelDownload())
        with opener.open(source, timeout=30) as response, staged.open('xb') as stream:
            shutil.copyfileobj(response, stream)
    else:
        shutil.copyfile((config.parent / source).resolve(strict=True), staged)
    with staged.open('rb') as stream:
        actual_sha = hashlib.file_digest(stream, 'sha256').hexdigest()
    if actual_sha != digest:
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
    if tool == 'venv':
        pip = [str(python), '-I', '-m', 'pip', '--isolated', '--disable-pip-version-check']
        commands = (
            [sys.executable, '-m', 'venv', str(environment)],
            [*pip, 'install', '--no-index', '--no-deps', str(staged)],
            [*pip, 'check'],
        )
    else:
        pip = ['uv', 'pip']
        commands = (
            ['uv', 'venv', '--offline', str(environment)],
            [*pip, 'install', '--offline', '--no-deps', '--python', str(python), str(staged)],
            [*pip, 'check', '--python', str(python)],
        )
    with (output / 'install.log').open('w') as log:
        for command in commands:
            subprocess.run(command, check=True, stdout=log, stderr=subprocess.STDOUT, timeout=60)
    probe = (
        'import importlib.metadata as m,json,sys; '
        'print(json.dumps(dict(version=m.version(sys.argv[1]),executable=sys.executable,prefix=sys.prefix)))'
    )
    actual = json.loads(subprocess.check_output(
        [str(python), '-I', '-c', probe, entry['package']], text=True, timeout=15))
    if actual != {'version': entry['version'], 'executable': str(python), 'prefix': str(environment)}:
        raise RuntimeError('Installed package or interpreter differs from requested environment')
    receipt = dict(expected, executable=str(python), wheel_sha256=actual_sha,
                   installer='pip' if tool == 'venv' else 'uv', verified=True)
    (output / 'install-receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
    return receipt
