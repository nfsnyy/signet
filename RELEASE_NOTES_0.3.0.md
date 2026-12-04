# Release Notes: aidev-client 0.3.0

## Overview
This release implements REQ-14 (P0): conformance surface adaptation for external projects, removing the hard dependency on the aidev platform本体 and enabling verification of arbitrary external SUTs.

## Key Changes

### 1. Conformance Bootstrap Generalization (AC-01)
- **Removed hardcoded signet-specific imports** from CONFORMANCE_BOOTSTRAP subprocess
- Bootstrap now uses importlib to dynamically load:
  - ASGI app factory from surface.app declaration
  - Credentials hook from surface.credentials declaration (optional)
- Zero signet-specific literals in bootstrap code path

### 2. Surface Declaration Schema (AC-04)
- **New optional surface field** in interfaces declaration:
  `json
  {
    "kind": "asgi",
    "app": "module:factory_function",
    "credentials": "module:credentials_hook"
  }
  `
- Supports two kinds:
  - asgi: In-process ASGI app with factory pattern
  - http: External HTTP service (base_url)
- Schema validation in aidev/specs.py with detailed error messages

### 3. Legacy Default Surface (AC-02)
- **Backward compatibility**: Existing contracts without surface declaration continue to work
- LEGACY_DEFAULT_SURFACE constant provides signet-specific defaults
- Marked with #105 retirement comment for future cleanup

### 4. CLI/Environment Override Channels (AC-03)
- **New CLI flags** for verify --execute:
  - --conformance-surface: Override surface declaration at runtime
  - --conformance-user-token: Inject user_token for credential probing
- **Environment variables**:
  - SIGNET_CONFORMANCE_SURFACE
  - SIGNET_CONFORMANCE_USER_TOKEN
- CLI flags take precedence over environment variables
- Enables verification of in-flight contracts without refreezing

### 5. Public Credentials Hook (AC-02)
- **New public function** signet_probe_credentials(task_id, repository) in aidev/conformance.py
- Returns dict with keys: {user_token, sigt, session_cookie}
- Enables explicit surface declarations for signet platform tasks

### 6. Documentation Updates (AC-04)
- Updated doc/三件套编写规范.md §2.1:
  - Surface declaration paradigm (two kinds)
  - CLI/environment override channels
  - Legacy default retirement notice (#105)
  - Signet explicit declaration example
  - T23 write endpoint probing methodology (#38①)

### 7. Aidev Engine Subset in Client Package (AC-01)
- **Client zip now includes minimal aidev engine subset**: aidev/__init__.py + aidev/conformance.py
- Enables conformance probing when zip is extracted and used as PYTHONPATH
- Minimal set chosen: conformance.py depends only on stdlib, no internal import closure
- Solves the ModuleNotFoundError in real-world unzip layout
- build_client_package() updated to include engine subset in manifest and zip structure

### 8. Test Coverage (AC-02)
- **Four new test cases** added to quick layer:
  - case-conformance-external-sut: External SUT with asgi surface
  - case-conformance-signet-guard: Signet backward compatibility + explicit declaration
  - case-conformance-override: CLI/env override channels
  - case-surface-schema-c2: Surface schema validation
- Quick layer count: 34 → 38 tests

## Migration Guide

### For Existing Signet Tasks
No changes required. Existing contracts continue to work via LEGACY_DEFAULT_SURFACE.

### For New External Projects
Add explicit surface declaration to your contract:
`json
{
  "interfaces": {
    "version": 1,
    "surface": {
      "kind": "asgi",
      "app": "your_module:create_app",
      "credentials": "your_module:get_credentials"
    },
    "endpoints": [...],
    "forms": [...],
    "events": [...]
  }
}
`

### For In-Flight Contracts (No Refreeze)
Use CLI override:
`ash
python -m signet_client.cli verify --execute \
  --task-id <task_id> \
  --conformance-surface '{"kind":"http","base_url":"http://localhost:8000"}' \
  --conformance-user-token <token>
`

## Breaking Changes
None. This release is fully backward compatible.

## Files Modified
- signet_client/local_verify.py: Bootstrap generalization + override channels
- aidev/conformance.py: Public credentials hook
- aidev/specs.py: Surface schema validation
- aidev/__init__.py: Version bump 0.2.0 → 0.3.0
- doc/三件套编写规范.md: Documentation updates
- tests/test_conformance_*.py: Four new test cases
- aidev/distribution.py: Engine subset in client package

## Verification
All four new test cases pass:
- ✓ External SUT conformance (asgi surface)
- ✓ Signet guard (backward compatibility + explicit declaration)
- ✓ CLI/env override channels
- ✓ Surface schema validation

Quick layer: 38/38 tests pass (excluding pre-existing Windows-specific failure in test_git_credential_hygiene).
