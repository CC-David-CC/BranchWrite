# BranchWrite local assistant

Run `ask_local.py` with the Python interpreter that has BranchWrite installed.
The CLI reads the saved BranchWrite connection profile. Set
`BW_COW_CONNECTION` or pass `--connection` to select a different pinned profile.
Set `BW_COW_API_KEY` through your usual local credential mechanism. The CLI
looks for `sites.json`, `services.json`, and `packages.json` in
`${XDG_CONFIG_HOME:-$HOME/.config}/branchwrite`. The corresponding CLI flags
override those paths. Each run takes a new output directory for
observations, the BranchWrite ledger, and any host receipt.

```sh
python examples/local-assistant/ask_local.py --output ./hardware-run hardware 'How much VRAM does llm-60 have per GPU?'
```

The hardware collector uses the existing SSH aliases `llm-60`, `llm-49`, and
`r730`. It records a fresh timestamp, CPU, RAM, GPUs, and disk inventory on each
host. It also records per-GPU memory use and utilization, plus root
filesystem usage. GPU utilization is a snapshot and can change between
requests. Repeat `--host ALIAS` to select existing SSH aliases. The wrapper supplies
those observations to BranchWrite for the answer. An unreachable host gets
a timestamped error record, so the answer can still use the other hosts'
observations. If NVIDIA inventory fails on a reachable host, its CPU, RAM,
and disk observations are still collected.

For `website`, configure a JSON mapping of site names to HTTP or HTTPS URLs
and pass a question. Repeat `--site ALIAS` to check specific configured sites.
With no selection, the CLI checks all configured sites. A string URL expects
any 2xx status. Use an object with
`url` and `expected_status` for an exact code, such as 401 on a protected
page. The observation includes the final HTTP status and URL after redirects
and records whether the response met that expectation. Checks with no HTTP
response include the transport error. The process running the wrapper makes
the HTTP requests.
For `service-status`, configure a JSON mapping of aliases to local systemd user
units and select an alias with `--service`. Status also takes a question.
Observations include the systemd load state, so a missing unit can be
distinguished from a loaded unit that is inactive. For an SSH user service,
use an object with `host` (an existing SSH alias) and `unit` in place of
the local unit string. A service object
can set `actions` to a list containing `start`, `stop`, or both. Use
`"actions": []` for a status-only service and `"host": null` for a local
service object. Existing user service mappings allow both changes by default.
Set `"scope": "system"` to address a system unit. System mappings default to
status-only. Explicit changes use the account's existing systemd permissions
with password prompts disabled.

Use `overview` to ask one question across fresh hardware and website
observations. It uses the same host and site settings as the individual
commands. Pass `--service` to include one configured service's status.
The observations record what each source reported. A hardware observation and
an HTTP status alone cannot establish what caused a website failure.

For `service-start` and `service-stop`, the explicit CLI action selects the
transition. BranchWrite records and verifies a matching request. The host
rechecks the service observation and runs the configured action only if it
still matches. The run records an intent before issuing the command. The
controller compares its own observation with that intent, including the
systemd invocation and PID. A mismatch produces a `precondition_changed`
receipt without changing the service. Receipts include before and after state. If SSH loses the reply or the command
times out, the controller reads the live state once. The receipt reports
whether the desired state was observed and retains the uncertain command
outcome. The CLI exits with an error in that case. A pending intent without
a receipt indicates an interrupted run. Use
`ask_local.py --output ./original-run service-reconcile` to read the current
state of the saved target. The report includes the original receipt if
available and says whether the desired state is currently visible. The
original run supplies the target. This command only issues a status query.

For `environment-create`, choose `--environment-tool uv` (the default) or
`--environment-tool venv`. The verified request creates an environment under
the run directory, then executes its Python interpreter to verify isolation.
The receipt records the interpreter path and Python version.

```sh
python examples/local-assistant/ask_local.py --output ./project-env --environment-tool venv environment-create
```

For `package-install`, pass `--packages` and `--package` to select an entry with
`package`, `version`, `wheel`, and `sha256` fields. Wheel paths can be absolute
or relative to the config file. A direct HTTPS wheel URL is also supported.
The download must match the configured SHA-256 and redirects are rejected.
After verifying the request and wheel digest, the host installs into a new
environment under the run directory and checks the installed package with
that environment's interpreter. The default installer is `uv`. Pass
`--environment-tool venv` to use standard Python `venv` and its own `pip`.
Both installers use only the staged wheels. An optional `dependencies` list
accepts additional entries with the same four fields. Pin the complete
dependency set. BranchWrite includes those versions in the verified request.
The host checks every wheel digest, verifies all installed versions, and
runs the installer’s dependency check. The receipt records the installer
and the wheel hashes.

The verified service transitions used disposable local user units, the HTTP
run used a loopback test site, and the package run used a pinned offline wheel.
Production service mappings and website URLs are owner configuration.
