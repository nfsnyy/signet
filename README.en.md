# aidev / signet — Assisted Development Platform

**[中文](README.md)** | English

A lightweight human-AI collaborative development platform backed by a Git state repository as the authoritative ledger: the operator (human) creates tasks, freezes specs, syncs proposals, verifies and closes out; agents work in workspaces against per-task capability tokens (sigt) — claiming, implementing, and submitting proposals. No state change enters the ledger without operator verification; agents never write the ledger directly.

## Prerequisites

- Python 3.11+.
- Git available on PATH (the ledger relies on Git commits and hash checks).
- The service needs FastAPI and uvicorn: `pip install -r requirements.txt` (the `aidev/` core is stdlib-only; third-party deps live in `aidev/web/` only).
- The platform is this repo itself; agent workspaces are materialized from task packages (under `workspaces/`, gitignored) and must not live inside the state repository.

## Quick Start (three steps for a new client)

1. **Get the thin client**: anonymously download the versioned zip at `GET /api/client/download` (both-role CLI entry points + shared client modules + empty workspace skeleton) and unzip it anywhere.
2. **Get the skills**: fetch the operator/agent SKILL.md files from the `/guide` page into your local skills directory.
3. **Get credentials by role and start**: the operator logs in via `/login` or CLI `login` for a session token; agents are **zero-login by token** — receive a task sigt from the operator and run `claim --handoff` directly, no account or login needed.

## Service Startup

The platform runs as a persistent HTTP service; the CLIs are thin shells (argument parsing + HTTP + JSON passthrough, no business logic):

```bash
python -m aidev.web.server --port 8000                      # zero-binding start (recommended for new users): register and switch the active project on /projects afterwards
python -m aidev.web.server --port 8000 --repo <state-repo-path>   # optional: bind the default project (legacy deployments); code changes take effect only after restart
```

- Startup does **not** require a bound repo: start without `--repo`, then register a project on `/projects` and switch the active project — an omitted `repo` resolves by the fixed precedence (REQ-11): explicit `repo` parameter > the sigt repo claim (capability-token requests) > the session **active project** (registry clone) > the bound repo, or a task id can be looked up across the registry (project boundaries enforced); an unbound host with neither sigt.repo nor an active project returns the guided error `repo.no_active_project`. `--repo` (or `SIGNET_STATE_REPO`) is an **optional** convenience binding the default project (an untyped "default project pointer") for legacy deployments; an explicit `repo=<project_id>` in the request takes precedence, and on an unbound host an explicit filesystem-path repo keeps the legacy direct-use semantics. Project registration accepts remote URLs and local path forms; reads are zero-network — pages serve the local clone as-is, while the explicit "Sync project" action (projects-page button or `POST /api/projects/{pid}/sync`) aligns with the remote, with the last-sync time shown on the project detail page; the top-bar switcher can also "Clear active project" (falling back to binding/guidance semantics). **Restart the service after any platform code change** — code loads at startup only.
- `SIGNET_PLATFORM_REPO` is unrelated to binding: it only helps the runner/CLI locate the **code under test** (platform repo working copy); the server never treats it as the state repo.
- Liveness probe: `GET /api/health` returns `{"status": "ok"}`, anonymous.
- Except anonymous surfaces (`/api/health`, `/api/login`, `/guide`, norms/client download), all `/api/*` endpoints require credentials — missing/bad credentials get a 401 JSON. Three credential forms: `Authorization: Bearer` session token, Bearer PAT (`pat-` prefix), or a sigt capability token (task-scoped).
- All API responses use one envelope: `{"ok": true, "result": ...}` or `{"ok": false, "error": {"code", "message", "details"}}`.
- See `api-catalog.json` at the repo root for all verb endpoints; `/openapi.json` is also served.

## Authentication & Credentials

- **Account store**: the server data dir `~/.signet/` (never in git) holds `users.json` (PBKDF2 password hashes), `server-secret` (HMAC key, 0600, lazily created), `pats.json` (PAT revocation list) and `service-audit.jsonl` (admin audit, append-only). New accounts are valid on next login; no restart needed.
- **Session tokens**: CLI `login` writes `~/.signet/client.json`; subsequent verbs carry it as Bearer automatically. Browser login holds an HttpOnly + SameSite=Lax cookie. Sessions live in an in-memory table and **die on service restart**.
- **PATs (personal access tokens)**: `pat-<b64url(json{v,user,scope,obo,exp[,project_id]})>-<hmac256-32hex>` — capability tokens isomorphic to sessions. Issue via the `/settings/pats` page or `POST /api/pats` (optional scope set, obo executor label, expiry, project binding); revoke via `POST /api/pats/{pat_id}/revoke` (instant). PATs are statelessly signed and **survive service restarts**; scope-gated endpoints enforce `authz.pat_scope_denied`.
- **Attribution (post REQ-10/T28)**: `actor` is determined by the credential (request body ignored); `on_behalf_of` **records the request body's declaration** (executor label), falling back to the local login cache when absent — zero-login token sessions **must pass** `--on_behalf_of` explicitly, or a shared HOME silently cross-contaminates identity. The event chain attributes by these two fields.
- **sigt (task capability token)**: `sigt-<b64url(json{v,task,actor,repo})>-<hmac256-32hex>`; an authoritative claim issues it in the `handoff_token` response, reissue goes through `sigt-reissue` (executor derived server-side from the latest claim record, no free `--actor`). Agents run **zero-login by token** throughout; sigts only operate after a claim (renew/submit/sync/evidence) — without an active lease, 403. `aidev-agent.py handoff-inspect <token>` parses locally (unverified flag; the server decides truth).
- **REQ-10 security model**: authoritative claim is a human action — only human principals (owner/operator interactive sessions or their PATs) are accepted; orchestration account labels (`agent-*`/`spec-*` prefixes) get 403 `authz.claim_human_only`. A sigt is a product of a claim; its identity is always derived from the claim record.
- **Identity lock**: forged or tampered signatures always 401; sigts calling operator-facing endpoints always 403; sigt task vs path task_id mismatch always 403.

### Credential Discipline

- CLI tokens, PATs, session cookies and sigts are used only on the local machine in the local workspace — **never sent anywhere else** (no chat pasting, no git, no deliverables).
- Dispatch cards carry only the sigt **file path** (`workspaces/<task>/.sigt-<executor>.txt`); the token itself never appears on the card. `claim --handoff`/`handoff-inspect` accept `@<file>` indirection or the raw token, never a bare path.
- `server-secret`, `users.json` and `pats.json` live only in the server data dir and never enter git.

## CLI Entry Points

Three entry scripts at the repo root with strictly separated verb surfaces:

- `python aidev-agent.py <verb>` — **agent side**: `status` / `log` / `health` (read-only), `claim` / `submit` / `block` / `enhancement` / `collab-send` / `collab-answer` / `sigt-reissue` (writes, via sigt or outbox proposals), `handoff-inspect` (local parse/verify), `login` (compatibility; unnecessary on the zero-login track).
- `python aidev-operator.py <verb>` — **operator side**: `login` / `init-repository` / `init-task` / `freeze` / `refreeze` / `sync` / `verify` / `reject` / `close` / `void` / `adjudicate` / `veto` / `inbox` / `log` / `health` / `sigt-reissue` / `doc-get` / `doc-put` / `user-create` / `user-disable` / `user-reset-password` / `user-list` / `requirement-closeout`.
- `python aidev-admin.py <verb>` — **admin side** (local machine): `create-user` / `disable-user` / `reset-password` / `list-users`.

The CLI resolves the service address in this order:

1. Env var `SIGNET_BASE_URL` (e.g. `http://127.0.0.1:8000`).
2. `base_url` in `~/.signet/client.json`.
3. Default `http://127.0.0.1:8000`.

The `--repo` argument accepts only a **logical project_id** or omission — omission resolves by the fixed precedence (REQ-11): the sigt repo claim (capability-token requests) > the session active project > the server-bound repo (an unbound host with neither returns the guided error `repo.no_active_project`); on a bound host filesystem path forms get 400 `repo.invalid_identifier`, while an unbound host keeps legacy direct-use semantics. The operator lease-relief verbs `release-lease`/`renew-lease` (REQ-11) go through the single action endpoint `POST /api/tasks/{id}/lease` (release records lease.released, renew records lease.renewed with a 24h extension; interactive login only).

## Task Lifecycle

```text
init-task (Draft) → operator authoritative claim (mints sigt) → dispatch card → agent claim --handoff (zero login)
  → drafting trio submit → operator reconciliation/rulings → owner sign-off → freeze (spec pinned)
  → implementation submit → operator reconciliation → frozen cases run in local cleanroom → manual walkthrough → verify
  → close --accept --ship (server-side merge & push)
```

- **The spec trio**: task-draft.md + acceptance-card.json + contract.json + mapping.json, content-addressed and pinned at freeze (per-file sha256 checks).
- **verify dual mode**: `--execute` runs frozen cases in a local cleanroom (temp exec dir + `allowed_env` whitelist + self-spawned instances; the server-side cleanroom was retired); `--results` uploads operator-run result documents and evidence (per-file sha256). safety-veto cases require an operator-rerun `manual_rerun`.
- **close --ship**: verified tasks are merged and pushed by the server-side clone (builtin projects without a `code_repo` land out-of-band, the shipped `commit_hash=null` pattern).
- **Requirement closeout**: `requirement-closeout` (CLI/page) — flips a requirement to `closed` when status is `confirmed` and entry coverage is 100%, recording a `requirement.closed` event with the entry list.

## State Repo & Commit Protocol

- **The authoritative copy is remote**: the task ledger is a Git repository; the server-bound repo is authoritative, and workspace `task.md` files are projections that may lag.
- **Agent action = proposal → sync verification**: agent writes only create outbox proposals; operator `sync` validates spec pins, lease ownership and state preconditions before ledger events. Enhancement acceptance window: task In Progress at registration and not flown at sync (In Progress/Implemented). Credential-bearing authoritative claims execute synchronously server-side (immediate effect + sigt issuance), bypassing outbox.
- **Never bulk-add**: `sync` and friends commit only registered proposal files and declared paths — never `git add -A`.

## Multi-Project (Single Instance)

- **The `/projects` page**: project registration (name + state_repo ledger repo + code_repo under development + ship-push credentials; state_repo/code_repo accept remote URLs and local path forms), credential management, disable/enable, **Sync project** (`/projects/{pid}/sync`, explicit alignment with the remote), and a **top-bar active-project switcher** (`/projects/{pid}/switch`, with Clear active project). Registration and configuration accept **only the logged-in human** (page form or `POST /api/projects`).
- **Resolution semantics**: an explicit `repo=<project_id>` targets that project; omission tries the active/bound repo first, then searches the server-side clones by task id. Project boundaries always apply: a PAT is limited to its bound project (cross-project 403 `authz.project_denied`); a disabled project rejects everything with 409 `project.disabled`.
- **Server-side holdings**: registry at `~/.signet/projects.json` + per-project state-repo clones in `~/.signet/clones/` + code credentials (GIT_ASKPASS-derived, fail-closed).
- `init-repository` is the low-level ledger-creation verb (T0-era semantics); the standard path for a new project is registration on the projects page.

## Scope & Threat Model

- **Scope**: a single-operator local trust domain — one machine, an operator plus several agents; **multiple projects = one instance with registry-based routing** (see below), not one server per port.
- **Identity & authorization**: accounts issue session tokens and PATs; sigts bind task and actor via HMAC; the event chain attributes by credential identity; forged/tampered signatures 401, overreach 403.
- **Not hostile-local-user resistant**: the protocol guards against misuse, credential forgery and process bypass; a local user with `~/.signet/` and an account password *is* that user. Before network exposure or multi-user sharing, add an HTTPS reverse proxy and finer-grained permissions (PAT scopes are the first step).

## Environment Check

`python scripts/check_env.py` prints a local environment summary (JSON): Python version, Git version, and the `project_id` from `project.json`. `--require-version X.Y` enforces a minimum Python. Repo root resolution: `SIGNET_PLATFORM_REPO` first, else the script's repo root.
