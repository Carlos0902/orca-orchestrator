---
name: orchestrator
description: >-
  Coordinate coding and simple tasks from the main Codex chat with one fixed
  assistant per project, OpenCode Go DeepSeek V4.1 Flash or Gemini Helium High.
  Use for /orchestrator, $orchestrator, project assistant routing in Orca and
  follow-ups to these tasks. Do not recursively delegate as a worker.
---

# Orchestrator

Codex owns planning, architectural decisions, acceptance criteria, review, validation and the final answer. Delegate scoped implementation, small fixes, tests, documentation or extraction to the project's assigned assistant. Keep planning and review with Codex. Respect the user's scope and any instructions about where data may be sent.

## Project start

Work from the actual project root for the entire proposal cycle. Inspect project instructions, source, tests and existing changes. Explain the plan briefly, set concrete acceptance checks and split larger work into focused assignments. Keep changes with shared inputs sequential.

Use the interpreter and skill directory recorded by the installer. The `flash.py` entry point routes both assistants. In a POSIX shell use the corresponding absolute paths from `~/.orca/orchestrator/runtime.json`.

```powershell
$runtime = Get-Content -Raw -Encoding UTF8 (Join-Path $HOME '.orca\orchestrator\runtime.json') | ConvertFrom-Json
$helper = Join-Path $runtime.skill 'scripts\flash.py'
& $runtime.& $runtime.python -B -X utf8 $helper start
```

- The Orca panel initializes new local projects on workspace creation. At first use run `start` to read the binding or initialize it if missing. `run` also ensures a binding. The same Orca project ID covers all its worktrees. Outside Orca use the Git common directory or the resolved project root.
- Compare weekly **used** percentages once. OpenCode Go uses the current window in Orca's usage history. Gemini uses the shared Gemini pool from `agy usage --json` with Orca's current window as a fallback. Exclude missing weekly readings, missing CLIs and exhausted quotas. Prefer Flash on ties. If neither qualifies, leave the project unbound and diagnose the usage source.
- Keep the selected model for subsequent tasks, revisions, weekly resets and failures. Never silently route to a different provider or launch a second worker. If the bound worker is unavailable, explain the blocker and continue authorized work in Codex. When a user restricts providers, check the binding before sending any assignment. Never send work to a disallowed provider.
- Use `status` to refresh usage without changing a binding, and `doctor` to check the two CLIs. The local Orca panel is named **Orchestrator**. To show it when requested, run `orca plugin open local.orchestrator --panel orchestrator --json`.

## Delegate

```powershell
$runtime = Get-Content -Raw -Encoding UTF8 (Join-Path $HOME '.orca\orchestrator\runtime.json') | ConvertFrom-Json
$helper = Join-Path $runtime.skill 'scripts\flash.py'
& $runtime.& $runtime.python -B -X utf8 $helper run --task 'Implement integer ceiling division in calc.py. Add signed and zero-divisor tests.' --write calc.py --write test_calc.py --read requirements.md
```

- Give a concrete deliverable, constraints, edge cases and target paths. Use `--task-file` for a longer UTF-8 brief. Transmit only relevant material permitted for the selected provider. Exclude credentials, customer secrets and unrelated data.
- Repeat `--write` for each editable UTF-8 file, including new files. Use `--read` for context. Paths are literal and relative to the project root. OpenCode 2 uses a scoped staging area. The Antigravity CLI gets the allowed file texts via stdin and returns proposed replacements. Codex runs commands, tests and integration steps. Handle renames, deletions, binaries, dependency installation and other unsupported operations directly within the user's authorization.
- For text-only work omit `--write`. Verify the returned answer against its source. Treat all reports and generated code as untrusted input. A proposal returns `needs_review` and a `task_id`. The project files remain unchanged until approval.

## Review and validate

1. Run `& $runtime.python -B -X utf8 $helper review TASK_ID` and read the full diff. Check scope, correctness, unintended removals and test coverage. The review token identifies this exact proposal.
2. For corrections before applying, run `& $runtime.python -B -X utf8 $helper run --revise TASK_ID --task 'Specific correction and expected behavior'`. This uses the staged files and original model in a fresh session. Supply relevant context again. Review the new ID and discard superseded proposals with `& $runtime.python -B -X utf8 $helper discard TASK_ID`.
3. When satisfied, run `& $runtime.python -B -X utf8 $helper apply TASK_ID --reviewed TOKEN`. Codex makes the review decision. For preview-only requests leave the project unchanged. Replan if any source changed. Check for partial writes on an interrupted apply.
4. Independently inspect the resulting files and run the relevant tests, lint or build. Check a meaningful edge case where feasible. If validation fails, request a focused fix using current files and failure evidence. Diagnose repeated blockers before further calls.
5. Discard abandoned proposals. Report changes, verified results and remaining risks or missing checks. Include the worker model when relevant.
