---
name: deep-code-review-python
description: Exhaustive code review for the paradox-stats Python codebase. TRIGGER when: user says "review this codebase", "deep review", "full review", "code audit", "review all code", "review this PR", "review this ticket", "review this Jira", or provides a GitHub PR URL or Jira ticket ID. Asks for exhaustive-mode confirmation if no artifact is given.
---

# Deep Code Review — Python (paradox-stats)

## Overview

Unfocused reviews sample rather than audit — peripheral files, workers, config loaders, and utility modules go unchecked and systemic issues compound. This skill drives a subagent fleet through every Python file in scope, applies Python-specific quality checks grounded in five expert lenses, and surfaces systemic patterns, not per-file symptoms.

**Iron Law:** Every file in scope is either cited in the report with a verdict, or explicitly listed as "no issues found." No file leaves the inventory silently.

**Executor:** AI agent, invoked by a developer for PR review or full codebase audit. Spawns parallel subagents for large file sets. Completeness over speed.

## Announce at Start

Say this before any other action:

> "Starting deep code review (Python / paradox-stats). [If no PR or Jira artifact given: 'No PR or Jira ticket was provided — do you want an exhaustive review of the entire codebase? If not, paste a PR URL or Jira ticket ID to scope the review.'] I'll build a complete file inventory, dispatch parallel subagents, apply Python-specific checks and five expert-anchor checkpoints, and write a structured markdown report. No file leaves the inventory unexamined."

Wait for scope confirmation before reading any file.

## Steps

### K1 — Determine Review Mode

**1a. PR link given:** Extract PR number; fetch diff via GitHub MCP tools (`mcp__plugin_greenfi-engineering_github-operations__get_pull_request`). Set SCOPE=PR. File list = changed files in the diff only.

**1b. Jira ticket given:** Fetch ticket via Jira MCP tools. Extract any linked PR URLs from description and comments. If a PR is found, proceed as 1a. If no PR is linked, set SCOPE=TICKET; list files mentioned in the ticket description plus files matching the ticket's component/area. State the interpreted file list and ask: "Is this the right scope? Reply yes, or remove any entries." Wait for confirmation.

**1c. Nothing given:** Ask: "No PR or Jira ticket was provided. Should I perform an exhaustive review of the entire codebase? (yes / no — provide a link instead)" Wait. If yes: SCOPE=FULL. If no: wait for a link and return to 1a or 1b.

**Gate:** State `SCOPE={PR|TICKET|FULL}` before reading any file.

---

### K2 — Fetch Scope Artifacts

**SCOPE=PR:** List every filename from the diff. State the count.

**SCOPE=TICKET:** List every derived filename. State the count.

**SCOPE=FULL:**
```bash
find . -name "*.py" -not -path "*/__pycache__/*" -not -path "*/.venv/*" -not -path "*/venv/*" -not -path "*/dist/*"
```
Separate test files (`test_*.py`, `*_test.py`, files under `tests/`) from production files. Record both counts.

**Gate:** State: `"N production files, M test files in scope."`

---

### K3 — Build Complete File Inventory (Gawande FM1+FM2)

Create this table with every file from K2:

| File path | Status |
|-----------|--------|
| ...       | PENDING |

Every file starts as PENDING. No file is added or removed after this step without a logged reason.

**Gate:** Inventory row count == file count from K2. State: `"Inventory: N files queued. 0 may be skipped without a logged reason."`

---

### K4 — Dispatch Parallel Subagents

Group files by module/directory. Assign each group to a subagent with:
- Its file list
- The K5 checklist
- The five anchor checkpoint questions (K6–K10)
- Output format: findings as `file:line`, severity (CRITICAL/HIGH/MEDIUM/LOW/INFO)

Collect all subagent results before proceeding to K6.

---

### K5 — Python-Specific Review Checklist

Apply every item below to every file in scope. Record findings with `file:line` and severity. Cross-reference `coding-standards-python` for project-specific conventions.

**Type Annotations**
- Every public function and method has type annotations on all parameters and the return value
- No `Any` type used without a comment explaining why the type cannot be narrowed
- No implicit `Optional` — use `X | None` (Python 3.10+) or `Optional[X]` explicitly

**Exception Handling**
- No bare `except:` or `except Exception:` without re-raising or logging with full traceback
- No swallowed exception: `except ...: pass` without an explanatory comment
- Custom exception types defined for domain errors; raw `Exception("message")` is not raised directly
- No `try/except` block wrapping more than 3 lines — each block handles one specific failure point

**Async Correctness**
- No blocking I/O calls (`requests.get`, `open()`, `time.sleep`) inside `async def` functions
- Every `async def` that performs I/O uses `await`; no synchronous call in an async context
- `asyncio.gather` used for concurrent async calls; sequential `await` inside a loop only when ordering is required

**Hard-Coded Values — flag every instance**
- String literals appearing more than once (API paths, status codes, config keys, error messages) → module-level constant or a dedicated `constants.py`
- Numeric literals other than 0 and 1 in logic → named constant
- Timeout, retry count, and rate-limit values inline → config dataclass field or named constant
- Environment-specific values (host names, ports, bucket names) as string literals → environment variable with a documented default

**Mutable Default Arguments — flag every instance; each is a bug**
- No function with `def f(x=[])`, `def f(x={})`, or `def f(x=SomeClass())`
- Fix: use `None` as the default and assign the mutable value inside the function body

**Resource Management**
- Every file handle, database connection, and HTTP session uses a `with` statement or is explicitly closed in a `finally` block
- No resource opened without a corresponding close path in every code branch

**Repeated Code and Structure**
- Any block of 5 or more lines that appears more than once (even with minor variation) → extract to a named function
- Any module exceeding 300 lines → flag for split evaluation; state whether a clear responsibility boundary exists
- No circular imports; import order within each file is stdlib → third-party → local

**Logging and Observability**
- No `print()` calls in production code paths; all output uses the `logging` module
- Log messages at INFO and above include structured context (request ID, resource ID, relevant identifiers) at the call site
- No sensitive data (passwords, tokens, PII fields) in log messages at any level

**None and Truthiness Checks**
- `is None` and `is not None` used for None checks, never `== None` or `!= None`
- No implicit truthiness check on a value that could legitimately be `0`, `""`, or `[]` when only `None` should be falsy — use explicit `is None` instead

**Class and Module Design**
- Dataclasses or Pydantic models used for data-only structures with no behavior
- No class with more than 7 public methods without documented justification
- Every module with public names has an `__all__` list, or every public name is intentional and documented in a module-level docstring

**Testing**
- Every public function has at least one test covering the happy path
- Tests use `pytest` parametrize for multiple input cases; no copy-pasted test bodies with minor variations
- No test imports from another test file; shared test utilities live in `conftest.py`
- Mocks stop at external service boundaries — internal implementation details are not mocked

---

### K6 — Gawande Gate: Inventory Completion

**6a.** Count inventory rows still PENDING. That number must be 0.

**6b.** For every module directory in scope, at least one of these is true: at least one finding exists with a file in that module, or the statement `"No issues found in {module}"` appears explicitly.

If 6a > 0: name every PENDING file; assign to a subagent immediately; do not write the report until count reaches 0.

If 6b has gaps: list the unchecked modules and review them now.

**Gate:** State: `"Inventory complete: N files reviewed, 0 pending. All M modules have verdicts."`

---

### K7 — Schneier Gate: Boundary and Failure Mode Review

For each item below, the code either has explicit, documented handling (state what it does) or receives a CRITICAL or HIGH finding:

- Every FastAPI/HTTP route handler: what does it do on a missing required field, an unexpected type in the request body, or an oversized payload?
- Every background worker or scheduled job: what does it do when it raises an exception mid-run? Does it retry, dead-letter, log and exit, or silently terminate?
- Every external service call (database, cache, third-party API): what does it do on a connection timeout? On an unexpected HTTP status code? On a partial response?
- Every value read from environment variables or config files: what does it do when the variable is missing, empty, or not parseable to the expected type?
- Every file or stream operation: what does it do on a permission error, a corrupted or truncated payload, or an empty file?

---

### K8 — Fowler Gate: Pattern Classification

For every finding involving repeated code, duplicated logic, or hard-coded values:

1. Name the smell: Magic Number, Duplicate Code, Shotgun Surgery, Feature Envy, Data Clumps, Long Method, Primitive Obsession, or equivalent.
2. State the single abstraction that eliminates the pattern: a named constant, a helper function, a base class, a shared module.
3. State how many sites in the codebase contain this pattern — not just the instance that triggered the finding.

A finding that identifies a problem without naming the smell, the fix, and the site count is incomplete — rewrite it before including it in the report.

---

### K9 — Beck Gate: Abstraction Survivability

For every abstract base class, Protocol, decorator, or generalized utility found during review:

- State the requirement shift (a 20% change in behavior or input shape) that would break this abstraction.
- If the abstraction breaks on any plausible extension: flag HIGH — "brittle abstraction."
- If the abstraction has exactly one concrete implementation with no documented expansion plan: flag MEDIUM — "premature abstraction."
- If the abstraction survives the 20%-shift test: state that explicitly as a passing verdict.

---

### K10 — Kim Gate: Time-to-Safe-Change

For every module reviewed, estimate in minutes how long a Python engineer unfamiliar with this codebase would need to safely make a targeted, single-function change.

Add time for each signal present:
- Missing type annotations on a public function: +10 min per function
- No docstring on a public function with non-obvious behavior: +10 min per function
- Untested function: +15 min per function
- No module-level docstring explaining the module's purpose: +15 min
- Global state or module-level side effects on import: +20 min
- Implicit dependencies (functions reading global or module-level state without parameters): +15 min

**Estimate > 60 minutes: flag the module HIGH — "maintainability barrier." List every signal that contributed to the estimate.**

---

### K11 — Produce Structured Report

Write `review-report.md` in the current working directory. The file must contain all five sections below before this gate passes.

**Section 1 — Header:**
```
# Deep Code Review — Python (paradox-stats)
Date: {YYYY-MM-DD}
Scope: {FULL | PR #{number} | Jira {ticket-id}}
Files reviewed: {N}
Modules reviewed: {M}
```

**Section 2 — Executive Summary:**
3–5 bullet points naming the most critical systemic issues found. Each bullet names the issue category, the affected area, and the risk if unaddressed.

**Section 3 — Findings (one block per finding):**
```
### [{SEVERITY}] {Short title}
File: `path/to/file.py:line`
Category: {Type Safety | Exception Handling | Async | Hard-Coded Values | Repeated Code | Resource Management | Logging | Design | Testing | Maintainability}
Smell: {Fowler smell name, or "N/A"}
Finding: {One sentence describing what is wrong}
Impact: {One sentence describing what degrades or fails as a result}
Fix: {Concrete action or short code snippet — never "improve this" or "consider X"}
```

**Section 4 — Module-Level Verdicts:**
```
| Module | Files | Critical | High | Medium | Low | Time-to-Change (min) |
|--------|-------|----------|------|--------|-----|----------------------|
```

**Section 5 — File Inventory:**
```
| File | Status | Finding count |
|------|--------|---------------|
```

**Gate:** State: `"Report written to review-report.md. N findings: X critical, Y high, Z medium, W low."`

---

## Proof Requirements

| Deliverable | Done when |
|-------------|-----------|
| SCOPE set | One of {PR, TICKET, FULL} stated before any file is read |
| Artifacts fetched | File list stated with production + test counts |
| Inventory built | Row count == artifact count; all rows start PENDING |
| K5 applied | Every file has findings or explicit "no issues found" |
| Gawande gate (K6) | 0 PENDING rows; every module has a verdict — stated explicitly |
| Schneier gate (K7) | Every boundary item documented as handled or flagged CRITICAL/HIGH |
| Fowler gate (K8) | Every pattern finding has smell name + abstraction fix + site count |
| Beck gate (K9) | Every abstraction has a survivability verdict |
| Kim gate (K10) | Every module has a time estimate; >60 min modules flagged HIGH |
| Report (K11) | `review-report.md` exists with all five sections; finding count stated |

---

## State Persistence

For large codebases requiring multiple context turns, write to `review-state.json` after K3:
```json
{
  "scope": "FULL",
  "inventory": [{"file": "path/to/file.py", "status": "PENDING"}],
  "findings": [],
  "modules_complete": []
}
```
Update `status` and `findings` after each subagent returns. If context resets, resume from this file rather than restarting.

---

## Red Flags

| Thought | Reality |
|---------|---------|
| "I've reviewed the main files — that covers the important stuff" | K6 requires 0 PENDING files. There is no "important stuff" exemption. |
| "This looks like the same pattern as an earlier finding" | K8 requires counting all sites. One-instance findings are incomplete. |
| "This abstraction is fine — it's a standard Python pattern" | K9 requires a stated 20%-shift failure mode, not an assertion of normalcy. |
| "I'll note this could be a maintainability concern" | K10 requires a minute estimate. A note is not a gate. |
| "The exception handling looks reasonable throughout" | K7 requires per-boundary documentation or a finding. "Reasonable" is not documentation. |
| "No PR or ticket was given — I'll just review what's visible" | K1c requires asking the user before choosing scope. |
| "I'll add the inventory to the report after I finish writing findings" | K11 requires all five sections before the gate passes. |
| "The subagents covered most modules — I'll fill in the rest from memory" | Subagent results must be collected before K6. Memory is not a source. |
| "Type hints are optional in Python — I'll skip that check" | Missing type annotations directly add to the Kim time estimate and are a K5 violation. |

---

## Integration

Called by: User or any agent starting a review in paradox-stats
Calls: Parallel subagents (one per module group), GitHub MCP tools, Jira MCP tools
References: `coding-standards-python` for project-specific conventions
Output: `review-report.md` in current directory; `review-state.json` if multi-turn
