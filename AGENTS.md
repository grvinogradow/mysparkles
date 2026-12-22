# AGENTS.md

Guidance for AI coding agents working on this repository.

## What this is

**mySparkles** — a Windows system-tray app (pystray) that runs local GGUF models
from the tray. Each model is launched as a separate `llama-server.exe` process
with its own port; models can be loaded, stopped, and opened in a browser
independently. Ships as a PyInstaller `--onedir --windowed` build.

## Layout

```
main.py                    Entry point: logging, config loading, Main lifecycle,
                           --interrupt and --self-test CLI modes
core/
  tray.py                  pystray Icon + menu; load/unload actions
  models.py                Process/Models: spawn llama-server, watch, stop, unload_all
  interrupt.py             Detached helper that sends Ctrl+Break to a server console
  serve.py                 Placeholder (empty Server class)
  instances/model.py       Model dataclass; argument merging and command building
settings/
  settings.py              Configuration loading/validation (settings.yaml, models.yaml)
  defaults/                Shipped default YAMLs, copied to the user config dir on first run
tests/                     pytest suite (Mock-based; no real processes or tray)
assets/                    icon.png / icon.svg
VERSION                    Plain-text MAJOR.MINOR.PATCH; the release workflow tags from it
.github/workflows/release.yml  Manual release: test -> PyInstaller -> zip -> GitHub Release
```

User config lives in `%LOCALAPPDATA%\grvinogradow\mySparkles` (platformdirs);
logs in `%LOCALAPPDATA%\grvinogradow\mySparkles\logs`.

## Commands

```powershell
# Setup (venv already exists at .venv)
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt

# Tests (run from repo root)
.venv\Scripts\python.exe -m pytest tests -q

# Run the app from source
.venv\Scripts\python.exe main.py

# Smoke test without tray (constructs Main only)
.venv\Scripts\python.exe main.py --self-test
```

There is no linter/formatter config; match the surrounding style.

## Release flow

1. Bump `VERSION` (single line, `MAJOR.MINOR.PATCH`, ASCII).
2. Commit and push `main`.
3. Run the **Release** workflow manually (`workflow_dispatch`). It runs tests,
   builds with PyInstaller, verifies `--self-test`, zips `dist/mySparkles`,
   creates tag `v<VERSION>`, and publishes the GitHub Release.
4. The workflow fails if the tag already exists — bump `VERSION` before re-running.

## Architecture notes and gotchas

- Each server needs an isolated console (`CREATE_NEW_CONSOLE` when visible,
  `CREATE_NO_WINDOW` when hidden). Ctrl+Break reaches every process sharing it.
- **Stopping a model server**: `Models.unload` does not kill the child directly on
  Windows. It runs the `--interrupt` helper (detached) which attaches to the
  server's console and sends Ctrl+Break, then `wait(timeout)` and `kill()` as a
  fallback. In frozen builds the helper is `[sys.executable, "--interrupt"]`; in
  dev it is `python -I -S core/interrupt.py` (the venv launcher can give the
  child a new console, so use `sys._base_executable`).
- **Frozen vs dev**: `main()` chdir's to the executable's directory when frozen;
  `Resources` paths resolve relative to `main.py` otherwise. PyInstaller bundles
  `assets/icon.png`, `settings/defaults`, and `VERSION` — keep `--add-data`
  entries in sync with anything new loaded at runtime.
- **Config errors are user-facing**: `ConfigurationError` carries the offending
  path; `main()` opens it in notepad. Keep error messages actionable.
- Models with missing weight files are skipped silently at load time (warning
  only) — that is intentional, not a bug.

## Conventions

- Commit messages: imperative mood, short, no conventional-commit prefixes
  (e.g. `Add launch arguments submenu and tray menu title`).
- PowerShell quoting breaks `git commit -m` with embedded quotes; use
  `git commit -F <file>` for multi-line or quoted messages.
- Dependencies are pinned in `requirements.txt`; keep pins in sync with what
  the code actually uses (pystray internals like `_util.win32` are relied on).
- Tests are Mock-based and must not spawn real `llama-server.exe` or open a
  real tray icon.

## Agent behavior

- Prefer direct verification over speculative reasoning.
- Check attribute nesting and object types before investigating library internals.
- Avoid repeatedly reconsidering conclusions already supported by evidence.
- If the user confirms that a fix works, stop investigating.
- Do not modify unrelated files.
- Do not commit, push, or publish releases without explicit user approval.
- Do not add inline code comments unless explicitly requested.
- Keep changes minimal and consistent with the existing architecture.

## Regression policy

- Regressions are unacceptable unless explicitly approved by the user.
- Preserve existing functionality and behavior when implementing new features.
- Never silently remove, weaken, or break existing functionality for implementation convenience.
- If a change requires sacrificing existing behavior, explain the trade-off and ask for approval before proceeding.
- Prefer simple, maintainable solutions over unnecessary complexity.
- Existing implementations may be simplified or replaced as long as their intended behavior is preserved.
- Passing tests alone does not guarantee the absence of regressions.

## Implementation efficiency

- Keep implementation effort proportional to task complexity.
- Avoid repeatedly reconsidering decisions without new information.
- Do not overengineer simple features.
- Once a reasonable implementation plan is established, proceed with implementation.
- Write focused tests for changed behavior.
- Avoid unnecessary exploration of unrelated code.
- User-facing settings must persist across application restarts.
