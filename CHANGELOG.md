# v0.3.0 / contract v0.6

- Re-derived execution around typed computations, frozen relevant-state bindings and
  a single invocation/continuation model; no extra planner or sampler controller.
- Expanded the executable operation vocabulary and preserved structural composition.
- Removed active model JSON/schema assumptions and added strict `.bw` text examples,
  typed-reference admission, literal text blocks and state-specialized GBNF.
- Integrated grammar, RNG, DRY and adaptive state into native fork/continue/recovery.
- Distinguished exact replay forks from explicit exploration seed/profile changes.
- Made parallel planning/execution scheduler eligibility, immutable inputs and enforced
  scopes; added exact dependency projection rather than global-revision invalidation.
- Added bounded test-time compute policies, fair budget accounting, incremental
  evaluation, deliberate challenge/composition, and deterministic candidate selection.
- Preserved nested typed return recovery, auxiliary generations, one/two-service roles,
  exact request reconciliation, publication, platform isolation and uncertainty cases.
- Carried prior product cases with explicit semantic migrations and retained source bytes.
- Added offline executable semantic oracles and new product acceptance requirements;
  no actual native implementation or model performance is claimed.


# v0.1.0.dev29

- Added no-argument/start entry over the existing coding workflow, grants, verification, review and guarded copy application.
- Added one-time connect: authenticated discovery reads actual model/profile/EOS identities; private credentials remain outside workflow state. Missing settings lead into setup.
- Code, resume, reconciliation and prepared-base operations can use the saved key only for their admitted connection. Environment keys remain explicit overrides.
- Refused HTTP redirects without forwarding credentials or treating uncertain mutations as rejected work.
- Corrected guided exit status for incomplete or malformed results; interrupt notices retain original operation IDs.
- Added real terminal, client subprocess/CPU COW integration and publication-fault checks with machine-readable evidence. No GPU inference or ordinary-chat startup was performed.


# v0.1.0.dev31 (beginner-flow branch)

- API keys stay in memory by default, including the first guided run.
- --save-api explicitly enables private credential storage for connect/start; the bare flag starts the guided client.
- Reconnecting without --save-api removes an old saved key before publishing new server settings.
- This branch does not incorporate the separate dev30 project-context work.

### Project check feedback and retry budgets

New project-file coding runs include a host decision in the verification feedback after each tool result. It identifies the next step and counts checks that gained, regressed, stayed passing, stayed failing, appeared, or disappeared. Comparisons use the check name or remote target together with its command. An edit can invalidate a previously passing receipt, so a regression asks for a fresh check. A finish request still requires verification against current files.

The thinking ladder stops escalating after two failed finish attempts present identical selected-check receipts and verification evidence. A newly executed check has a new frame and remains eligible for another attempt. Reopening a ledger requires the interpreter build recorded by that run.
