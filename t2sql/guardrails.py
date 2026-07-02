"""
Guardrail middleware — every generated query passes through here BEFORE
touching the database.  Rules (each configurable, every block logged):

  1. Block all DDL:   CREATE / ALTER / DROP / TRUNCATE
  2. Block all writes: INSERT / UPDATE / DELETE / REPLACE
  3. Only a single SELECT statement is allowed (no stacked queries)
  4. Enforce a row limit: inject LIMIT 1000 if none present
  5. Reject deeply nested subqueries (> 3 levels)

Defense in depth: even if a rule misses, execution happens on a read-only
connection (see pipeline.py) — the database itself refuses writes.
"""

import re
from t2sql.models import GuardrailResult

MAX_ROWS = 1000
MAX_SUBQUERY_DEPTH = 3

FORBIDDEN = re.compile(
    r"\b(CREATE|ALTER|DROP|TRUNCATE|INSERT|UPDATE|DELETE|REPLACE|ATTACH|PRAGMA)\b",
    re.IGNORECASE)

blocked_log: list[dict] = []


def check(sql: str) -> GuardrailResult:
    violations: list[str] = []
    stripped = sql.strip().rstrip(";")

    m = FORBIDDEN.search(stripped)
    if m:
        violations.append(f"forbidden statement: {m.group(1).upper()}")

    if not stripped.upper().startswith("SELECT"):
        violations.append("only SELECT statements are allowed")

    if ";" in stripped:
        violations.append("stacked queries are not allowed")

    depth = 0
    max_depth = 0
    for ch in stripped:
        if ch == "(":
            depth += 1
            max_depth = max(max_depth, depth)
        elif ch == ")":
            depth -= 1
    if max_depth > MAX_SUBQUERY_DEPTH:
        violations.append(f"subquery nesting {max_depth} exceeds max {MAX_SUBQUERY_DEPTH}")

    if violations:
        blocked_log.append({"sql": sql, "violations": violations})
        return GuardrailResult(allowed=False, violations=violations)

    # Inject a LIMIT if the query has none
    rewritten = stripped
    if not re.search(r"\bLIMIT\s+\d+\b", stripped, re.IGNORECASE):
        rewritten = f"{stripped} LIMIT {MAX_ROWS}"

    return GuardrailResult(allowed=True, violations=[], rewritten_sql=rewritten)
