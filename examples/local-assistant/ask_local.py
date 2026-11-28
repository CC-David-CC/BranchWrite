"""Ask BranchWrite a question backed by fresh hardware, website, or service observations."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

from check_sites import inspect
from collect import HOSTS
from report_observations import report
from request_service import transition
from request_install import install


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--connection', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--host', action='append', help='SSH alias for hardware collection, repeatable')
    parser.add_argument('--sites', type=Path, help='local JSON mapping site names to URLs')
    parser.add_argument('--services', type=Path, help='local JSON mapping service aliases to user units')
    parser.add_argument('--service', help='configured service alias to inspect')
    parser.add_argument('--packages', type=Path, help='local JSON mapping aliases to pinned wheels')
    parser.add_argument('--package', help='configured installation alias')
    parser.add_argument('workflow', choices=('hardware', 'website', 'service-status', 'service-start', 'service-stop', 'package-install'))
    parser.add_argument('question', nargs='?')
    args = parser.parse_args()
    if args.workflow == 'website' and args.sites is None:
        parser.error('website requires --sites')
    if args.workflow.startswith('service-') and (args.services is None or not args.service):
        parser.error('service workflows require --services and --service')
    is_action = args.workflow in ('service-start', 'service-stop')
    is_install = args.workflow == 'package-install'
    if is_install and (args.packages is None or not args.package):
        parser.error('package-install requires --packages and --package')
    if not is_action and not is_install and not args.question:
        parser.error('a reporting question is required')
    args.output.mkdir(mode=0o700)
    if is_install:
        print(json.dumps(install(args.connection, args.output, args.packages, args.package), indent=2))
        return
    if is_action:
        receipt = transition(args.connection, args.output, args.services, args.service,
                             args.workflow.removeprefix('service-'))
        print(json.dumps(receipt, indent=2))
        return 0 if receipt['verified'] else 1
    project = args.output / 'project'
    if args.workflow == 'hardware':
        hosts = args.host or HOSTS
        collector = Path(__file__).with_name('collect.py')
        subprocess.run([sys.executable, str(collector), str(project),
                        *[part for host in hosts for part in ('--host', host)]], check=True)
        files = [f'{host}.txt' for host in hosts]
    elif args.workflow == 'website':
        project.mkdir()
        files = ['website.json']
        observations = inspect(json.loads(args.sites.read_text()))
        (project / files[0]).write_text(json.dumps(observations, indent=2) + '\n')
    else:
        project.mkdir()
        files = ['service.json']
        controller = Path(__file__).with_name('control_service.py')
        with (project / files[0]).open('w') as stream:
            subprocess.run([sys.executable, str(controller), str(args.services), args.service, 'status'],
                           stdout=stream, check=True)
    print(report(args.connection, args.output, files, args.question))


if __name__ == '__main__':
    raise SystemExit(main())
