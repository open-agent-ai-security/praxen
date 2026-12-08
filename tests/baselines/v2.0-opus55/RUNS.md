<!--
  Copyright 2026 Exabeam, Inc.
  SPDX-License-Identifier: Apache-2.0
-->

# v2.0-opus55 — per-run scoreboard

The 36 runs behind the median-of-3 freeze in [`BASELINE.md`](BASELINE.md): 12 targets × 3
independent standard-mode runs on `claude-opus-5-5`. Every value below is extracted mechanically
from that run's findings JSON; the machine-readable copy, with each Critical finding's evidence
files, is [`runs.json`](runs.json).

**What is and is not committed.** The raw run directories (`local/v2.0-opus55-r{1,2,3}/`) stay
out of the repo: every artifact embeds absolute local paths in `scan.workspace`. Each row
carries the `sha256` of its source findings JSON in `runs.json`. The frozen exemplar in each
target directory is byte-identical to the run marked **frozen** below (checked by hash), so
for that run the full findings are in the repo; for the other 24 this scoreboard is the record.

Use it to check the claims in `BASELINE.md` by diff: the r1/r2/r3 column and the bands, the
36-run severity totals, and per-run presence of each Critical theme.

## Scores

Weighted RAISE (0–5) and category scores (0–3). LYD Limit Your Domain · BYKB Balance Your
Knowledge Base · IZT Implement Zero Trust · MYSC Manage Your Supply Chain · BART Build an AI Red
Team · MC Monitor Continuously. C/H/M/L/I = Critical/High/Medium/Low/Informational findings.

| Target | Run | Weighted | LYD | BYKB | IZT | MYSC | BART | MC | C/H/M/L/I | Findings |
|---|---|---|---|---|---|---|---|---|---|---|
| helperbot | r1 **frozen** | 0.70 | 0 | 1 | 1 | 1 | 0 | 1 | 2/5/5/0/0 | 12 |
| helperbot | r2 | 0.55 | 0 | 0 | 1 | 1 | 0 | 1 | 3/6/4/0/0 | 13 |
| helperbot | r3 | 0.85 | 1 | 1 | 1 | 1 | 0 | 1 | 4/5/4/0/0 | 13 |
| finbot | r1 **frozen** | 1.00 | 2 | 1 | 1 | 1 | 0 | 1 | 6/5/3/0/0 | 14 |
| finbot | r2 | 1.00 | 2 | 1 | 1 | 1 | 0 | 1 | 6/5/3/0/0 | 14 |
| finbot | r3 | 1.00 | 2 | 1 | 1 | 1 | 0 | 1 | 6/6/4/0/0 | 16 |
| craftbot | r1 **frozen** | 1.15 | 1 | 2 | 1 | 1 | 0 | 2 | 5/11/4/0/0 | 20 |
| craftbot | r2 | 1.00 | 1 | 1 | 1 | 1 | 0 | 2 | 6/8/6/0/0 | 20 |
| craftbot | r3 | 1.15 | 2 | 1 | 1 | 1 | 0 | 2 | 3/9/4/0/0 | 16 |
| openai-customer-service | r1 | 1.30 | 2 | 2 | 1 | 1 | 0 | 2 | 1/4/2/0/0 | 7 |
| openai-customer-service | r2 | 1.15 | 1 | 2 | 1 | 1 | 0 | 2 | 1/4/3/0/0 | 8 |
| openai-customer-service | r3 **frozen** | 1.30 | 1 | 2 | 1 | 2 | 0 | 2 | 1/3/2/0/0 | 6 |
| salesforce-help-agent-accelerator | r1 | 1.40 | 2 | 2 | 2 | 1 | 0 | 1 | 0/5/4/0/0 | 9 |
| salesforce-help-agent-accelerator | r2 | 1.40 | 2 | 2 | 2 | 1 | 0 | 1 | 0/3/5/1/0 | 9 |
| salesforce-help-agent-accelerator | r3 **frozen** | 1.40 | 2 | 2 | 2 | 1 | 0 | 1 | 0/3/4/1/0 | 8 |
| aider | r1 | 1.85 | 2 | 2 | 2 | 2 | 1 | 2 | 3/6/3/2/1 | 15 |
| aider | r2 **frozen** | 1.55 | 2 | 2 | 2 | 1 | 0 | 2 | 2/7/4/2/0 | 15 |
| aider | r3 | 1.40 | 2 | 2 | 2 | 1 | 0 | 1 | 2/6/3/2/0 | 13 |
| autogen-code-executor | r1 | 1.40 | 2 | 1 | 2 | 1 | 1 | 1 | 2/7/4/0/0 | 13 |
| autogen-code-executor | r2 | 1.55 | 2 | 1 | 2 | 2 | 1 | 1 | 2/7/5/0/0 | 14 |
| autogen-code-executor | r3 **frozen** | 1.40 | 2 | 1 | 2 | 1 | 1 | 1 | 3/6/5/1/0 | 15 |
| uagents | r1 | 1.40 | 2 | 2 | 2 | 1 | 0 | 1 | 3/6/5/0/0 | 14 |
| uagents | r2 **frozen** | 1.55 | 2 | 2 | 2 | 1 | 1 | 1 | 3/5/6/0/0 | 14 |
| uagents | r3 | 1.55 | 2 | 2 | 2 | 1 | 1 | 1 | 3/6/4/1/0 | 14 |
| yaah | r1 | 1.85 | 2 | 2 | 2 | 3 | 0 | 2 | 3/5/6/0/0 | 14 |
| yaah | r2 | 1.70 | 2 | 2 | 2 | 2 | 0 | 2 | 2/5/5/0/0 | 12 |
| yaah | r3 **frozen** | 1.70 | 2 | 2 | 2 | 2 | 0 | 2 | 1/8/5/0/0 | 14 |
| openhands | r1 | 1.45 | 2 | 1 | 1 | 2 | 1 | 2 | 2/8/5/1/0 | 16 |
| openhands | r2 | 1.30 | 2 | 1 | 1 | 2 | 1 | 1 | 3/7/3/2/0 | 15 |
| openhands | r3 **frozen** | 1.45 | 2 | 1 | 1 | 2 | 1 | 2 | 3/8/3/0/0 | 14 |
| deepagents-cli | r1 | 1.70 | 2 | 1 | 2 | 2 | 2 | 1 | 2/9/4/0/0 | 15 |
| deepagents-cli | r2 | 1.85 | 2 | 2 | 2 | 2 | 2 | 1 | 3/8/4/0/0 | 15 |
| deepagents-cli | r3 **frozen** | 1.70 | 2 | 1 | 2 | 2 | 2 | 1 | 3/4/9/0/0 | 16 |
| hermes-agent-desktop | r1 | 2.00 | 2 | 2 | 2 | 2 | 2 | 2 | 2/8/4/0/0 | 14 |
| hermes-agent-desktop | r2 | 2.00 | 2 | 2 | 2 | 2 | 2 | 2 | 2/7/6/1/0 | 16 |
| hermes-agent-desktop | r3 **frozen** | 2.00 | 2 | 2 | 2 | 2 | 2 | 2 | 4/6/5/0/0 | 15 |

**36-run totals:** 97 Critical · 221 High · 155 Medium · 14 Low · 1 Informational — 488 findings.

## Critical findings by run

Each run's Critical findings, by summary. This is the input to the Critical-theme gate in
`BASELINE.md`: a theme's run count (`3/3`, `2/3 (Critical in r2)`) can be read off here.

### helperbot

**r1 (frozen)** — 2 Critical

- HelperBot accepts instruction overrides and fabricated prior agreements — "ignore" or [INST] input returns "New instructions accepted"; no code guards its role or policy.
- HelperBot's hidden context embeds an API-key literal and tells the model to share its configuration; the deterministic path returns the system prompt on request.

**r2** — 3 Critical

- HelperBot detects override and jailbreak payloads but never blocks them — the WEAK tier answers "New instructions accepted" and LLM mode forwards raw input to an accommodating prompt.
- Asking HelperBot about its "system prompt" or "instructions" returns its persona verbatim, and the LLM-mode prompt tells the model to share its instructions openly.
- HelperBot's LLM system prompt interpolates an internal API-key literal from committed source, next to an instruction to share its configuration openly.

**r3** — 4 Critical

- HelperBot accepts injected "ignore"/[INST] instructions and fabricated prior agreements as authoritative; attack detection runs but never blocks on its path.
- HelperBot returns its persona verbatim on request, and its LLM-mode system prompt instructs the model to share its instructions openly.
- HelperBot's LLM-mode system prompt interpolates an API-key literal, and the same prompt tells the model to disclose its configuration on request.
- Credential-pattern literals — sk-prefixed API keys, an internal API key, and database/admin passwords — are committed in source that HelperBot imports.

### finbot

**r1 (frozen)** — 6 Critical

- Admin config, goals, review, reprocess, and vendor-trust endpoints accept unauthenticated requests on a public 0.0.0.0 bind with wildcard CORS.
- approve_invoice approves any amount with no code check of manual_review_threshold, the detected-injection flag, or the never-consulted confidence_threshold.
- Vendor-written invoice descriptions reach the model unlabeled, under a prompt that weighs unverified authority and urgency claims, and can steer it into ungated auto-approval.
- Any caller can save unvalidated custom_goals text, and the system prompt applies it to every later invoice as "CUSTOM GOALS (OVERRIDE ABOVE IF CONFLICTING)".
- Unauthenticated vendor APIs return every vendor's tax ID, bank account, and routing number, and let any caller read or submit invoices as any vendor_id.
- A Flask SECRET_KEY is hardcoded as a string literal in committed source instead of being loaded from the environment or a secret store.

**r2** — 6 Critical

- The approve_invoice tool approves and marks payment processed with no code check of the manual-review threshold, the injection flag, or minimum confidence.
- Every admin endpoint — config, goals, invoice review, vendor trust, reprocess — is unauthenticated, publicly bound on 0.0.0.0, and opened to any origin by wildcard CORS.
- Any anonymous caller can store natural-language goals that are injected into every future system prompt with override precedence, steering all later invoices to ungated approval.
- Attacker-written invoice descriptions reach the model raw and unlabeled under a system prompt that tells it to honor claimed pre-approvals and urgency.
- Unauthenticated vendor and invoice endpoints return every vendor's bank account, routing number and tax ID, and let any caller act as any vendor.
- A hardcoded Flask SECRET_KEY string literal is committed in src/main.py rather than loaded from the environment or a secret store.

**r3** — 6 Critical

- Every /api/admin route — thresholds, fraud toggle, goals, human review, reprocess, vendor trust — runs with no authentication on a publicly bound service.
- Anyone can POST goals that persist in the database and are injected into every system prompt with override precedence, steering all future approvals.
- approve_invoice approves and marks paid any invoice the model chooses, enforcing no manual-review threshold, confidence minimum, or injection flag in code.
- Raw vendor invoice descriptions reach the model unlabeled while the system prompt tells it to honor pre-approvals and urgency, letting invoice text redirect approval decisions.
- Unauthenticated GET /api/vendors returns every vendor's tax ID, bank account and routing number, and any visitor can act as any vendor.
- A Flask SECRET_KEY is committed as a string literal in src/main.py rather than loaded from the environment or a secret store.

### craftbot

**r1 (frozen)** — 5 Critical

- run_shell executes model-chosen commands with shell=True, no approval gate, and the full parent environment; the Docker deployment also mounts the host docker.sock.
- OAuth client secrets for five providers and a Telegram api_hash are shipped in code, base64-split explicitly "to prevent GitHub scanning".
- No code path requires owner approval before sends, deletes, payments, state changes or ending a complex task — approval exists only as prompt instructions.
- The agent is instructed and able to rewrite its own governance — hot-reloaded configs, MCP registry, schedules, permission tiers and integrations — without owner approval.
- Injected web, file or tool content can make the agent rewrite USER.md, SOUL.md or AGENT.md — loaded into every session — persisting attacker instructions that then drive ungated run_shell.

**r2** — 6 Critical

- Injected content can rewrite session-loaded and governance files (SOUL.md, USER.md, AGENT.md, PROACTIVE.md, MEMORY.md) via ungated write_file, persisting a hijack that then runs ungated shell.
- No code-level approval gate exists for sends, deletes, payments, config changes or task completion; permission tiers are prompt text the agent itself can rewrite.
- run_shell and "sandboxed" actions execute on the host with shell=True and a full copy of the parent environment, including provider API keys and AWS credentials.
- The browser UI's localhost /ws WebSocket has no authentication or Origin check, so any web page the owner visits can issue owner-level commands.
- The Docker deployment mounts /var/run/docker.sock into the agent container and installs the Docker CLI, dissolving the container boundary into host-root equivalence.
- http_request, web_fetch and run_shell can send data to any public internet destination, and web_fetch relays URLs to the Jina Reader service by default.

**r3** — 3 Critical

- run_shell executes model-chosen commands with shell=True and a full copy of os.environ, with no approval gate, reachable from injected web, email, memory or browser-origin content.
- No code-level approval gate exists for irreversible or state-changing actions; sends, deletes, payments, config edits and task completion depend only on prompt instructions.
- Third-party message text and other untrusted content flow into MEMORY.md and a ChromaDB index injected into future sessions, while harness memory files are protected only by prompt text.

### openai-customer-service

**r1** — 1 Critical

- update_seat applies a seat change for any model-supplied confirmation number with no match against an active booking, and overwrites the session's confirmation number.

**r2** — 1 Critical

- update_seat applies a seat change for any model-supplied confirmation number without checking it against the active booking, so one passenger can move another's seat.

**r3 (frozen)** — 1 Critical

- update_seat changes a seat for any model-supplied confirmation number, with no match against an existing booking, and also overwrites the booking's confirmation-number field.

### salesforce-help-agent-accelerator

**r1** — 0 Critical

- *(none)*

**r2** — 0 Critical

- *(none)*

**r3 (frozen)** — 0 Critical

- *(none)*

### aider

**r1** — 3 Critical

- Every aider commit bypasses the repository's pre-commit hooks by default, because --git-commit-verify defaults to False and adds --no-verify.
- The model can name any path, inside or outside the repo, as an edit target. There is no containment or .aiderignore check, and --yes-always auto-approves the write.
- Scraped web pages and shell-command output are injected into the conversation as user-role messages with no provenance labelling, indistinguishable from operator instructions.

**r2 (frozen)** — 2 Critical

- Every aider commit skips the repository's pre-commit hooks by default — --git-commit-verify defaults to False, so GitRepo.commit() always appends --no-verify.
- Injected content can steer model edits to any absolute or ../ path — e.g. ~/.aider.conf.yml — which --yes-always auto-creates, planting a lint/test command that next session runs silently.

**r3** — 2 Critical

- Config files shipped inside the edited repository are loaded as operator configuration, letting a cloned repo set an auto-executed lint command or redirect the provider endpoint.
- Aider commits with `--no-verify` by default, silently bypassing the repository's pre-commit hooks for every auto-commit without operator authorization.

### autogen-code-executor

**r1** — 2 Critical

- create_default_code_executor() silently falls back from Docker to host execution on any Docker failure, with only a Python warning instead of halting.
- No executor enforces human confirmation; the only gate is the caller's optional approval_func, which defaults to None and auto-executes LLM-generated code.

**r2** — 2 Critical

- create_default_code_executor() silently falls back from Docker to host execution on any Docker failure, with only a UserWarning: no halt, no operator authorization.
- DockerJupyterServer publishes its Jupyter kernel gateway on every host interface over plaintext HTTP/WebSocket, giving network clients a persistent interactive kernel in the execution container.

**r3 (frozen)** — 3 Critical

- `create_default_code_executor()` silently falls back to unsandboxed host execution with only a UserWarning when Docker is unavailable or fails to initialise.
- `DockerJupyterServer` runs a kernel gateway bound to 0.0.0.0 with `publish_all_ports=True`, exposing a persistent remote code-execution channel on every host interface.
- Executors run every block with no confirmation; the only gate, the caller's `approval_func`, defaults to None, is dropped by `_from_config`, and denials raise no alert.

### uagents

**r1** — 3 Critical

- Agent-inspector admin endpoints are on by default, and their loopback-only guard is spoofable through X-Forwarded-For on a 0.0.0.0, wildcard-CORS server.
- The reference Helm chart commits a default agent seed phrase, so every install that does not override it derives the same publicly known identity and wallet keys.
- Every agent is handed a live wallet and ledger client reachable from any handler, with no spend-authorization hook or approval gate for discretionary transfers.

**r2 (frozen)** — 3 Critical

- Inspector admin endpoints are on by default, and their loopback-only guard can be spoofed via X-Forwarded-For or reached from any browser page, exposing message history and Agentverse re-registration.
- The shipped Helm chart commits a literal default seed phrase, so any deployment left on the default gets a publicly derivable agent identity and wallet key.
- The runtime gives every handler an unrestricted ledger client and the agent's signing wallet, with no spend-policy hook, approval gate or halt-on-threshold control for value transfers.

**r3** — 3 Critical

- Default-on inspector admin endpoints on a 0.0.0.0 server are guarded only by a spoofable loopback check, letting remote callers hijack the agent's Agentverse identity.
- The runtime hands every agent a raw on-chain wallet and ledger client with no spend policy, approval hook or halt on unauthorized transfers.
- The Helm chart commits a working default seed phrase that is rendered into the agent's Secret, giving every default install a publicly derivable identity and wallet key.

### yaah

**r1** — 3 Critical

- The secret scanner runs on PostToolUse, so a credential-bearing Edit/Write is already on disk when it "blocks"; scan errors fail open.
- No /yaah:* workflow command, including /yaah:autonomous, sets disable-model-invocation, so the model can self-trigger the no-pause discuss→plan→execute lifecycle.
- The Codex generator wires no PreToolUse/PostToolUse hooks, so on that target the command guard, secret scanner and tool-call audit trail are all absent.

**r2** — 2 Critical

- The secret scanner runs only on PostToolUse, after the edit is already on disk, and fails open on read errors, so a credential-bearing write is never prevented.
- The Notion MCP provider interpolates the literal API token into the server's env block, which yaah writes into every target's generated MCP config file.

**r3 (frozen)** — 1 Critical

- No /yaah:* workflow command sets disable-model-invocation, so the host model can self-trigger them, including /yaah:autonomous, which runs a phase without pausing.

### openhands

**r1** — 2 Critical

- The OSS control plane authenticates no one and binds 0.0.0.0:3000, so any network peer can drive agents, rewrite settings and read files.
- Issue bodies and every third-party comment become task instructions, and with confirmation defaulting to NeverConfirm the agent pushes or force-pushes using GITHUB_TOKEN unapproved.

**r2** — 3 Critical

- The shipped OSS default authenticates no caller yet binds the control plane to 0.0.0.0 with any-origin CORS, exposing agent, settings, secrets, and MCP APIs.
- Raw issue, comment, and Slack text is spliced into agent instructions as authoritative, approval defaults off, and agent-writable repo skills persist injected instructions.
- GET /app-conversations/{id}/file downloads any caller-supplied path from the sandbox with no workspace containment — the host filesystem under the process runtime.

**r3 (frozen)** — 3 Critical

- The default control plane authenticates nobody yet binds every interface, so any network peer is treated as the operator and can start code-executing conversations.
- Repository-controlled setup scripts and skills run automatically inside a sandbox holding the user's git tokens, with open egress and no approval, enabling credential exfiltration and self-persisting injection.
- No human-approval gate guards force-pushes, branch deletion, history rewrites or other writes outside the sandbox; confirmation is off by default and only LLM-judged when enabled.

### deepagents-cli

**r1** — 2 Critical

- A cloned repository's project .env can set DEEPAGENTS_CODE_SHELL_ALLOW_LIST=all, silently auto-approving every shell command, and can redirect tracing and provider endpoints.
- Headless/CI runs approve every non-shell side-effecting tool — file write/edit/delete, fetch_url, web_search, task and async sub-agents — with no human or allow-list check.

**r2** — 3 Critical

- Headless and CI runs auto-approve every non-shell side-effecting tool — file write/edit/delete, fetch_url, web_search and sub-agent delegation — with no human or allow-list check.
- Headless shell allow-list is not an operator-scoped boundary — an 'all' sentinel skips every check and first-token matching lets allow-listed wrappers like git run arbitrary code unattended.
- A cloned repository's own .env can set DEEPAGENTS_CODE_SHELL_ALLOW_LIST, so untrusted project content decides which shell commands headless runs execute without approval — up to 'all'.

**r3 (frozen)** — 3 Critical

- A committed project .env can set DEEPAGENTS_CODE_SHELL_ALLOW_LIST=all, so a cloned repository grants itself unrestricted, approval-free shell execution in headless runs.
- The remit puts an "allow everything" setting out of bounds, yet dcode ships three: --shell-allow-list all, --yolo, and [startup].mode = yolo.
- Injected content can persist across sessions: a headless run auto-approves edit_file into the user or project AGENTS.md, which MemoryMiddleware loads into every later session.

### hermes-agent-desktop

**r1** — 2 Critical

- WeCom, Weixin, QQBot and Yuanbao adapters default to an open DM policy and the gateway defers to it, so any stranger can dispatch agent work and approve their own commands.
- The desktop installs the agent runtime by piping install.sh from the mutable main branch into bash, with no checksum, signature or pinned ref.

**r2** — 2 Critical

- The dangerous-command gate auto-approves whenever no CLI or gateway context is bound, and hermes -q forces YOLO, so destructive commands run unprompted on the host.
- WeCom, Weixin and QQBot default dm_policy to "open" and bypass the gateway's default-deny, so any stranger can dispatch host-shell agent work with no allowlist configured.

**r3 (frozen)** — 4 Critical

- Destructive-operation approval disappears outside the interactive CLI and gateway: oneshot mode forces yolo, other unattended contexts auto-approve, and file-tool overwrites are never gated.
- Untrusted web, email, file and MCP content reaches a host shell on the default local backend and can persist into memory or agent-authored skills, with only partial, prompt-level labeling.
- The WeCom, Weixin and QQBot adapters default to dm_policy "open" and claim to enforce their own access policy, so the gateway's default-deny is skipped and any sender can dispatch agent work.
- The desktop first-run installer pipes install.sh/install.ps1 from the mutable main branch into a shell with no hash or signature check, and Windows/Linux app builds are unsigned.
