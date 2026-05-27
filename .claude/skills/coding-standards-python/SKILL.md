---
name: coding-standards-python
description: Python/FastAPI implementation standards for paradox-stats. TRIGGER when:
  about to write or modify any .py file, starting GREEN phase, user says "implement",
  "add endpoint", "write the code", "add function", "create [file].py", or any
  code-writing task in the paradox-stats repo.
---

## Overview

Without this skill, FastAPI/Python code that passes tests silently introduces bare
`except Exception` blocks that swallow tracebacks, Pydantic models with untyped
nullable fields that fail at runtime, fat route handlers that mix business logic
with HTTP concerns, and log lines that can't be filtered in production.

**Executor:** AI agent, before writing any .py function or route body in paradox-stats.

**Iron Law:** No function body is written until the Pike gate (Step 2) and Pydantic
gate (Step 4) results are written in conversation. No commit until the 7-item
compliance checklist (Step 9) shows all PASS.

---

## Announce at Start

"Applying coding-standards-python to [file/function]. Seven gates before commit:
Pike → Constants → Fowler → Pydantic → implement → Exception → Handler purity →
Schlawack. Each gate result written in conversation."

---

## Steps

### Step 1 — State Scope

Write: `"Scope: [file path] — [function/endpoint name(s) to implement]"`

**Output:** Scope written before any gate.

---

### Step 2 — Pike Gate: Name Before Body (KILLER)

For each function or method to be written, write its intended name as a single
`verb_noun` identifier (snake_case) before writing any body.

Examples: `load_season_data`, `aggregate_team_stats`, `filter_plays_by_tick`.

If the intended behavior requires "and" anywhere in a natural description —
split into two functions with separate names before writing either body.

Write in conversation:
```
Pike gate:
  load_season_data — single-purpose: PASS
  parse_and_filter — FAIL: splits into parse_plays() + filter_by_tick()
```

**Output:** Pike gate written; zero FAIL entries before Step 3.

---

### Step 3 — Constants Gate (KILLER)

List every string literal the planned implementation will contain.

For each literal:
- Used more than once in this changeset → module-level constant (`UPPER_SNAKE`)
- Referenced in any `test_*.py` file → module-level constant
- Used exactly once, never in tests → inline permitted

Define all constants at the top of the relevant module before writing any function.

Write in conversation:
```
Constants gate:
  "game_clock_total_seconds" — 3 uses — GAME_CLOCK_FIELD
  "2011" — test-only — SEASON_YEAR
  "ok" — 1 use, no test reference — inline permitted
```

**Output:** Constants gate table written; all promoted literals declared at module
level before any function body is written.

---

### Step 4 — Pydantic Gate: Explicit Types (KILLER)

For every Pydantic model created or modified in this changeset:

1. Every field has an explicit Python type annotation — no `Any`, no bare `dict`
2. Nullable fields use `Optional[X]` (not `X | None` unless Python 3.10+ is confirmed)
   and carry a default of `None`
3. Every field has a `Field(description="...")` with a one-sentence description
4. Model has a `model_config = ConfigDict(frozen=True)` unless mutation is explicitly required

Write in conversation:
```
Pydantic gate:
  TeamStats:
    passing_yards: int — typed: PASS, Field: PASS
    win_prob: Optional[float] — typed: PASS, nullable explicit: PASS, Field: PASS
    player_name: str — typed: PASS, Field: MISSING → add Field(description=...)
```

**Output:** Pydantic gate written per model; every field has explicit type,
Optional on nullable, and Field(description=...) before implementation is written.

---

### Step 5 — Fowler Duplication Scan (KILLER)

Before writing any new logic block longer than 3 lines, run:

```bash
grep -rn "[first distinctive function call or variable name from planned logic]" .
```

If a matching logic block of >3 lines already exists:
1. Write: `"Fowler: duplication at [file:line] — extracting to [function_name]"`
2. Write the extracted function first
3. Replace the existing inline instance with a call to it
4. The new implementation calls the same extracted function

Write in conversation:
```
Fowler scan: [no duplication found]
  — or —
Fowler scan: duplication at routers/game.py:45 — extracted filter_plays_by_tick()
```

**Output:** Fowler scan result written; any extracted function exists before
new logic is written.

---

### Step 6 — Write Implementation

Write the function body or bodies from Step 1.

If the body reaches 25 lines, split at the first operation that can be given
an independent name before continuing.

**Output:** Implementation written.

---

### Step 7 — Exception Scan (KILLER)

Read every `except` clause in the written code:

**Bare `except Exception` or `except:`** — not permitted. Replace with the most
specific exception type available (`ValueError`, `KeyError`, `HTTPException`,
`nfl_data_py.DataNotFoundError`, etc.).

**After catching:** the handler must either:
- Recover fully (return a valid response), or
- Re-raise with context: `raise ServiceError("context message") from err`

`except SomeError: pass` and `except SomeError as e: print(e)` are not permitted.

Write in conversation:
```
Exception scan:
  except Exception → except KeyError: re-raises with context
  except ValueError → specific type, recovers with 422 response
  Result: clean
```

**Output:** Exception scan written; zero bare `except Exception`; every handler
recovers or re-raises with `from err`.

---

### Step 8 — Handler Purity Scan (KILLER)

For every FastAPI route handler (`@router.get`, `@router.post`, etc.) in the
changeset, read the body:

A handler body may contain only:
1. Request parameter extraction (accessing path/query params, request body)
2. One call to a service function
3. Return of the service result (or HTTPException on error)

If the handler body contains any of: pandas operations, nfl_data_py calls,
aggregation logic, filtering, data transformation — extract that logic to a
service function in `services/` before committing.

Write in conversation:
```
Handler purity scan:
  GET /game/{id}/stats: extracts tick param → calls get_game_stats() → returns result
  Result: clean
  — or —
  GET /game/{id}/stats: contains DataFrame.groupby() → extracted to aggregate_stats()
```

**Output:** Handler purity scan written; every route handler delegates all
business logic to a service function.

---

### Step 9 — Schlawack Logging Scan (KILLER)

For every `logging.*` call in the changeset:

**Message argument** — must be a static string: `"game_stats.aggregate: complete"`
Not: `f"aggregated {n} plays for {game_id}"` or `"aggregated %d plays" % n`

**Variable values** — pass as `extra={}` dict with consistent keys:
```python
logger.info(
    "game_stats.aggregate: complete",
    extra={"game_id": game_id, "tick": tick, "play_count": len(plays)},
)
```

Any `print()` used for observability: replace with `logger.*`.

Write in conversation:
```
Schlawack scan:
  2 logging calls — all clean
  1 print() → replaced with logger.info + extra fields
```

**Output:** Schlawack scan written; all logging calls use static message and
`extra={}` keyed fields; no `print()` for observability.

---

### Step 10 — Compliance Checklist (KILLER)

Write this checklist in conversation with PASS or FAIL for each item:

```
Compliance — coding-standards-python:
  [PASS/FAIL] 1. Pike:      every function named verb_noun; no mixed-concern body
  [PASS/FAIL] 2. Constants: all repeated/test-referenced literals are module constants
  [PASS/FAIL] 3. Fowler:    no >3-line logic block duplicated; extractions first
  [PASS/FAIL] 4. Pydantic:  every field typed, Optional on nullable, Field(description)
  [PASS/FAIL] 5. Exceptions: no bare `except Exception`; every handler recovers or re-raises
  [PASS/FAIL] 6. Handlers:  route bodies contain only param extraction + service call + return
  [PASS/FAIL] 7. Logging:   all logging calls use static message + extra={} keyed fields
```

Any FAIL: fix the item, re-run its scan, update to PASS.
Do not run `git add` until all 7 show PASS.

**Output:** 7/7 PASS checklist written in conversation before any `git add`.

---

## Proof Requirements

- **Step 2:** Pike gate written; zero FAIL entries before Step 3.
- **Step 3:** Constants gate written; all promoted literals declared at module
  level before any function body written.
- **Step 4:** Pydantic gate written per model; every field has explicit type,
  Optional on nullable, Field(description=...).
- **Step 5:** Fowler scan written; any extracted function exists before new logic.
- **Step 7:** Exception scan written; zero bare `except Exception`; every
  handler recovers or re-raises with `from err`.
- **Step 8:** Handler purity scan written; zero handlers containing business logic.
- **Step 9:** Schlawack scan written; all logging calls conform.
- **Step 10:** 7/7 PASS checklist written before `git add`.

---

## State Persistence

N/A — single session. Output is the compliance checklist in conversation
and the committed code.

---

## Red Flags

| Thought | Reality |
|---|---|
| "except Exception is fine — I'll log it" | Logging a bare Exception loses the type. Catch the specific exception the code can actually throw. |
| "The route handler is short — no need to extract a service function" | Short today. The next ticket adds filtering. Extract now; the service layer is where the next ticket's logic lands. |
| "I'll add Field() descriptions at the end when I document" | Documentation written after the fact describes what the field became, not what it was designed to be. Write it first. |
| "I know there's no duplication — I wrote this module" | The Fowler scan is a grep, not a memory assertion. Run it. |
| "This f-string in the log message has the game_id right there" | The game_id goes in `extra={"game_id": ...}`. The message is a static string. This is what makes logs filterable. |
| "These two concerns are related — splitting is over-engineering" | "Related" is how every fat function gets justified. Pike gate: name it first. If "and" appears, split. |
| "The checklist is obviously passing" | The checklist is a written gate. Write it. |

---

## Integration

```
Called by: superpowers:test-driven-development (GREEN phase, before writing
           implementation); standalone before any .py file creation or
           significant modification in paradox-stats
Calls: none
Output: 7-item compliance checklist written in conversation with 7/7 PASS;
        committed .py code that passes all 7 gates
```
