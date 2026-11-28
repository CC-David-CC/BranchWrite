"""Collect timestamped, read-only LAN observations for a BranchWrite project."""
import argparse
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import re

HOSTS = ('llm-60', 'llm-49', 'r730')
COMMAND = r"""
set -e
date -u +%FT%TZ
hostname
lscpu | grep -E '^Model name:|^CPU\(s\):'
grep '^MemTotal:' /proc/meminfo
if nvidia-smi --query-gpu=index,name,memory.total --format=csv,noheader; then
    echo 'GPU activity snapshot (index, memory used, utilization):'
    if ! nvidia-smi --query-gpu=index,memory.used,utilization.gpu --format=csv,noheader; then
        echo 'GPU activity unavailable (nvidia-smi did not succeed)'
    fi
else
    echo 'GPU inventory and activity unavailable (nvidia-smi did not succeed)'
fi
lsblk -d -e 7 -o NAME,SIZE,TYPE
echo 'Root filesystem snapshot:'
if ! df -hP /; then
    echo 'Root filesystem usage unavailable (df did not succeed)'
fi
"""


def collect(host):
    try:
        result = subprocess.run(
            ['ssh', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=5', host, COMMAND],
            check=False, capture_output=True, text=True, timeout=20,
        )
    except subprocess.TimeoutExpired:
        return host, unavailable(host, 'SSH collection timed out')
    except OSError as error:
        return host, unavailable(host, str(error))
    if result.returncode:
        return host, unavailable(host, f'Collection exited {result.returncode}: {result.stderr.strip()}')
    return host, result.stdout


def unavailable(host, reason):
    timestamp = datetime.now(timezone.utc).isoformat()
    return f'{timestamp}\n{host}\nHardware observation unavailable: {reason[:1000]}\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('destination', type=Path, help='new project directory')
    parser.add_argument('--host', action='append', help='SSH alias to observe, repeatable')
    args = parser.parse_args()
    hosts = args.host or HOSTS
    if len(set(hosts)) != len(hosts) or any(
            not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', host) for host in hosts):
        parser.error('hosts must be unique SSH aliases')

    with ThreadPoolExecutor(max_workers=min(len(hosts), 8)) as executor:
        observations = list(executor.map(collect, hosts))
    args.destination.mkdir(mode=0o700)
    for host, report in observations:
        (args.destination / f'{host}.txt').write_text(report)


if __name__ == '__main__':
    main()
