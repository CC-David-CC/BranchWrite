"""Run a read-only BranchWrite report over prepared observation files."""
import json
from pathlib import Path
import re
import subprocess
import sys

from branchwrite.kernel import FrameKernel
from branchwrite.records import Artifact, RuntimeLog, decode


def report(connection, output, files, question):
    if not files or any(not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", name) for name in files):
        raise ValueError("Observation names must be simple project filenames")
    project = output / 'project'
    state = output / 'state'
    command = [
        sys.executable, '-m', 'branchwrite', 'code', str(project),
        '--connection', str(connection), '--state', str(state),
        '--thinking', 'off', '--instructions', 'compact-finish-request',
        *[part for name in files for part in ('--read', name)],
        '--test-command', 'cat ' + ' '.join(files), '--max-steps', '128',
        '--task', 'Answer the question using only the collected observations. '
        'Run the declared verification command before finishing. If the observations do not '
        'answer the question, say what is missing. Question: ' + question,
    ]
    log_path = output / 'model.log'
    with log_path.open('w') as stream:
        subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT, check=True)
    result = json.loads(log_path.read_text().splitlines()[-1])
    if result.get('status') != 'complete' or result.get('verified') is not True:
        raise RuntimeError(f'BranchWrite did not verify the run. See {log_path}')
    with RuntimeLog(state / 'ledger', read_only=True) as ledger:
        for frame in FrameKernel(ledger).frames():
            if frame['contract'] != ('ToolOutcome', 'record') or frame['state'] != 'Closed':
                continue
            outcome = decode(ledger.read_artifact(Artifact(*frame['result'])))[2]
            if outcome['tool'] == 'finish':
                answer = decode(ledger.read_artifact(Artifact(*frame['inputs'])))[4]['answer']
                return answer
    raise RuntimeError(f'No finish receipt. See {log_path}')
