# Release Notes: aidev-client 0.3.1

## Overview
This release implements the conformance probe generality fix (task T40, ledger debt §15 #107 / dogfood finding F-13): the checker no longer carries signet-specific path/request/account assumptions. External projects verify cleanly without proving their own correct 404/422 responses as contract mismatches.

## Key Changes

### 1. Generic Path Placeholder Synthesis (REQ-1)
- `_check_endpoint` now parses **all** template placeholders (`{...}`) instead of hardcoding three signet names.
- Unknown parameter names synthesize deterministic, syntactically-valid probe ids (`probe-<sha256[:12]>` of declaration id + name): stable across credential families within a declaration, distinct per slot, no brace leakage.
- Orchestration-semantic names (`task_id` from probe credentials; `user`/`name` from the supply hook, see 3) keep special supply.
- Effect: external path templates are no longer sent verbatim (fake-404 class eliminated).

### 2. Declaration-Driven Request Bodies (REQ-2)
- Endpoints may declare `"request": {"body": <object schema subset>}`; the checker synthesizes a minimal legal body (required keys only, types matched, array → `[]`, const → literal).
- Undeclared write methods keep empty-body probing, and the default expectation now **tolerates 400/404/422** on empty bodies (audit note `probe.status_tolerated`). GET faces and declared/supplied-body failures still report — tolerance never swallows drift.
- The old hardcoded signet body whitelist (`/api/users`, `/api/users/{user}/password`, `/api/tasks/{task_id}/sigt`, `/api/docs/{name}`) is retired from the engine into the signet supply module.

### 3. Probe Resource Supply Hook (REQ-3)
- New optional `surface.probe_supplies` declaration (`module:attr`, both kinds), loaded by local_verify bootstrap and injected as `check_contract(..., probe_supplies=hook)`.
- Hook shape: `hook(task_id, repository) -> {"params": {...}, "bodies": {...}, "cleanup": callable}`; body values may be dicts or per-family callables (fresh alias per family for account-creating faces).
- Without a hook, endpoints whose positive families depend on unsatisfiable placeholders degrade explicitly (single aggregated note `probe.resource_unavailable` per declaration with the skipped `families` list): no requests sent, no findings, **zero writes to the SUT store**. Hook errors fold into `probe.supplies_failed`.
- `skips` is an optional list out-param of `check_contract`; bootstrap prints findings + skips together.
- The engine no longer writes signet's `users.json` directly; account creation/teardown semantics moved to `aidev/probes_signet.py` (platform-side module, not part of the client zip).

### 4. Signet Semantics Moved Out of the Engine (REQ-4)
- `aidev/conformance.py` is free of business-path literals and signet resource-name supply literals (AST guard test enforces this going forward).
- `signet_probe_credentials` remains importable from `aidev.conformance` (T39 pinned face) and is re-exported by `aidev.probes_signet`.
- Live parity anchor: findings over the full 46-declaration legacy endpoint inventory against a real `create_app` instance are identical to the pre-fix baseline (10 findings @ 2eb4fd6) modulo attributable clearances only.

### 5. c2 + Documentation Dual Carrier (REQ-2/5)
- `validate_interfaces` accepts and validates the new `request` and `surface.probe_supplies` keys (strict: malformed forms rejected as `c2.interfaces_invalid`).
- doc/三件套编写规范.md §2.1 rewritten: placeholder synthesis, declaration-driven bodies, default 4xx tolerance, supply-hook paradigm, probe-account scoping/cleanup — T39 surface anchors preserved verbatim.

### 6. Client Package
- Version bump 0.3.0 → 0.3.1; `api_version` unchanged (protocol face intact).
- Zip members unchanged in shape (double entry + signet_client 7 files + aidev engine subset `__init__.py`/`conformance.py` + manifest + directories). `probes_signet` is a platform-side module (imports `aidev.authn`) and deliberately does not ride the zip; external projects point `probe_supplies` at their own supply modules loaded from the SUT worktree.

## Operator Migration Note (novel re-run)
After upgrading to this zip, re-run verify for any external task that previously reported `c8.conformance_*` findings caused by the checker (brace-literal paths, empty-body 4xx vs [200]-declared POSTs): most of those findings disappear without contract edits. For signet-side tasks whose contracts reference orchestration placeholders, declare `surface.probe_supplies = "aidev.probes_signet:signet_probe_supplies"` (or rely on the platform default path for signet's own surfaces). Contracts may now additionally declare `request.body` for write endpoints to get precise body synthesis instead of relying on supply maps.

## Breaking Changes
None for contract semantics. `check_contract` gains two optional trailing keyword parameters (`skips`, `probe_supplies`); positional call shape `(interfaces, surface, repository)` unchanged.

## Files Modified
- aidev/conformance.py (generic synthesis, declaration bodies, tolerance, degrade notes, whitelist retirement)
- aidev/probes_signet.py (new, platform-side supply hook + credentials re-export)
- aidev/specs.py (request / probe_supplies c2 validation)
- signet_client/local_verify.py (bootstrap loads probe_supplies, forwards skips)
- aidev/__init__.py (0.3.0 → 0.3.1)
- doc/三件套编写规范.md (§2.1 rewrite)
- tests/test_t40_*.py (nine quick-layer cases; count 38 → 47)
