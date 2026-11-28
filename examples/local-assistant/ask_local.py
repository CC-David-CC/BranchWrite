"""Ask BranchWrite a question backed by fresh hardware, website, or service observations."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

from branchwrite.client_setup import connection_path

from check_sites import inspect
from collect import HOSTS
from report_observations import report
from request_service import reconcile, transition
from request_environment import create_environment
from request_install import install


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--connection', type=Path, help='override the saved BranchWrite connection')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--host', action='append', help='SSH alias for hardware collection, repeatable')
    parser.add_argument('--site', action='append', help='configured site alias to check, repeatable')
    parser.add_argument('--sites', type=Path, help='local JSON mapping site names to URLs')
    parser.add_argument('--services', type=Path, help='local JSON mapping service aliases to user units')
    parser.add_argument('--service', help='configured service alias to inspect')
    parser.add_argument('--packages', type=Path, help='local JSON mapping aliases to pinned wheels')
    parser.add_argument('--package', help='configured installation alias')
    parser.add_argument('--environment-tool', choices=('uv', 'venv'), default='uv',
                        help='environment manager for environment-create and package-install')
    parser.add_argument('workflow', choices=('hardware', 'website', 'service-status', 'service-start',
                                            'service-stop', 'service-reconcile', 'package-install',
                                            'environment-create', 'overview'))
    parser.add_argument('question', nargs='?')
    args = parser.parse_args()
    if args.workflow == 'service-reconcile':
        try:
            result = reconcile(args.output)
        except (OSError, ValueError, KeyError, TypeError) as error:
            parser.error(f'cannot read original service run: {error}')
        print(json.dumps(result, indent=2))
        return 0 if result['current'] is not None else 1
    try:
        config_dir = connection_path(environ={'XDG_CONFIG_HOME': os.environ.get('XDG_CONFIG_HOME')}).parent
        args.connection = args.connection or connection_path()
    except ValueError as error:
        parser.error(str(error))
    args.sites = args.sites or config_dir / 'sites.json'
    args.services = args.services or config_dir / 'services.json'
    args.packages = args.packages or config_dir / 'packages.json'
    if args.workflow.startswith('service-') and not args.service:
        parser.error('service workflows require --service')
    is_action = args.workflow in ('service-start', 'service-stop')
    is_install = args.workflow == 'package-install'
    if is_install and not args.package:
        parser.error('package-install requires --package')
    has_websites = args.workflow in ('website', 'overview')
    if args.site and not has_websites:
        parser.error('--site requires website or overview')
    required = [args.connection]
    if has_websites:
        required.append(args.sites)
    if args.workflow.startswith('service-') or (args.workflow == 'overview' and args.service):
        required.append(args.services)
    if is_install:
        required.append(args.packages)
    for path in required:
        if not path.is_file():
            parser.error(f'configuration file not found: {path}')
    is_environment = args.workflow == 'environment-create'
    if not (is_action or is_install or is_environment) and not args.question:
        parser.error('a reporting question is required')
    sites = None
    if has_websites:
        try:
            sites = json.loads(args.sites.read_text())
        except (ValueError, OSError) as error:
            parser.error(f'cannot read site configuration: {error}')
        if not isinstance(sites, dict) or not sites:
            parser.error('site configuration must contain a mapping of site aliases')
        if args.site:
            unknown = sorted(set(args.site) - sites.keys())
            if unknown:
                parser.error('unknown site aliases: ' + ', '.join(unknown))
            sites = {alias: sites[alias] for alias in args.site}
    args.output.mkdir(mode=0o700)
    if is_environment:
        receipt = create_environment(args.connection, args.output, args.environment_tool)
        print(json.dumps(receipt, indent=2))
        return
    if is_install:
        receipt = install(args.connection, args.output, args.packages, args.package,
                          tool=args.environment_tool)
        print(json.dumps(receipt, indent=2))
        return
    if is_action:
        try:
            receipt = transition(args.connection, args.output, args.services, args.service,
                                 args.workflow.removeprefix('service-'))
        except ValueError as error:
            parser.error(str(error))
        print(json.dumps(receipt, indent=2))
        return 0 if receipt['verified'] else 1
    project = args.output / 'project'
    files = []
    if args.workflow in ('hardware', 'overview'):
        hosts = args.host or HOSTS
        collector = Path(__file__).with_name('collect.py')
        subprocess.run([sys.executable, str(collector), str(project),
                        *[part for host in hosts for part in ('--host', host)]], check=True)
        files.extend(f'{host}.txt' for host in hosts)
    else:
        project.mkdir()
    if sites is not None:
        files.append('website.json')
        observations = inspect(sites)
        (project / 'website.json').write_text(json.dumps(observations, indent=2) + '\n')
    if args.workflow == 'service-status' or (args.workflow == 'overview' and args.service):
        files.append('service.json')
        controller = Path(__file__).with_name('control_service.py')
        with (project / 'service.json').open('w') as stream:
            subprocess.run([sys.executable, str(controller), str(args.services), args.service, 'status'],
                           stdout=stream, check=True)
    answer = report(args.connection, args.output, files, args.question)
    (args.output / 'answer.txt').write_text(answer + '\n', encoding='utf-8')
    print(answer)


if __name__ == '__main__':
    raise SystemExit(main())
