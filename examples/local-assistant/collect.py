"""Collect timestamped, read-only LAN observations for a BranchWrite project."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess

HOSTS = ('llm-60', 'llm-49', 'r730')
COMMAND = r"""
set -e
date -u +%FT%TZ
hostname
lscpu | grep -E '^Model name:|^CPU\(s\):'
grep '^MemTotal:' /proc/meminfo
nvidia-smi --query-gpu=index,name,memory.total --format=csv,noheader
lsblk -d -e 7 -o NAME,SIZE,TYPE
"""


def collect(host):
    result = subprocess.run(
        ['ssh', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=5', host, COMMAND],
        check=True, capture_output=True, text=True, timeout=20,
    )
    return host, result.stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('destination', type=Path, help='new project directory')
    args = parser.parse_args()
    with ThreadPoolExecutor(max_workers=len(HOSTS)) as executor:
        observations = list(executor.map(collect, HOSTS))
    args.destination.mkdir(mode=0o700)
    for host, report in observations:
        (args.destination / f'{host}.txt').write_text(report)


if __name__ == '__main__':
    main()
