"""
End-to-end text-to-SQL pipeline with defense in depth:

  generate -> guardrails -> read-only execution -> sanity checks ->
  back-translation alignment -> combined confidence score

Execution uses a read-only SQLite connection (query_only pragma) — the
second layer of defense: even if a guardrail rule missed a write, the
database itself refuses it.
"""

import sqlite3

from t2sql.models import QueryAnswer, SanityCheck
from t2sql.generator import generate_sql
from t2sql.guardrails import check
from t2sql.backcheck import back_translate, alignment_score

LOW_CONFIDENCE = 0.55


def _sanity_checks(columns: list[str], rows: list[tuple]) -> list[SanityCheck]:
    checks = []
    checks.append(SanityCheck(
        name="non_empty_result", passed=len(rows) > 0,
        detail=f"{len(rows)} row(s) returned"))
    # NULL-heavy result often means a bad JOIN
    if rows:
        n_cells = len(rows) * len(columns)
        n_null = sum(1 for r in rows for v in r if v is None)
        checks.append(SanityCheck(
            name="null_ratio", passed=(n_null / n_cells) < 0.5,
            detail=f"{n_null}/{n_cells} cells NULL"))
        # negative aggregates are implausible for counts/revenue
        negatives = any(isinstance(v, (int, float)) and v < 0 for r in rows for v in r)
        checks.append(SanityCheck(
            name="no_negative_aggregates", passed=not negatives,
            detail="negative numeric values present" if negatives else "all values plausible"))
    return checks


def ask(question: str, conn: sqlite3.Connection) -> QueryAnswer:
    gen = generate_sql(question)
    if gen is None:
        return QueryAnswer(question=question, sql=None, status="cannot_answer",
                           confidence=0.0)

    guard = check(gen.sql)
    if not guard.allowed:
        return QueryAnswer(question=question, sql=gen.sql, status="blocked",
                           guardrail_violations=guard.violations, confidence=0.0)

    # Read-only execution — defense layer 2
    conn.execute("PRAGMA query_only = ON")
    try:
        cur = conn.execute(guard.rewritten_sql)
        columns = [d[0] for d in cur.description]
        rows = cur.fetchall()
        syntax_ok = 1.0
    except sqlite3.Error as e:
        return QueryAnswer(question=question, sql=gen.sql, status="low_confidence",
                           confidence=0.1,
                           confidence_breakdown={"execution_error": 0.0},
                           backcheck_question=str(e))
    finally:
        conn.execute("PRAGMA query_only = OFF")

    checks = _sanity_checks(columns, rows)
    sanity_score = sum(c.passed for c in checks) / len(checks)

    back_q = back_translate(gen.sql)
    align = alignment_score(question, back_q)

    breakdown = {
        "generator_confidence": gen.generator_confidence,
        "syntax_valid": syntax_ok,
        "sanity_checks": round(sanity_score, 2),
        "backcheck_alignment": round(align, 2),
    }
    confidence = round(
        0.3 * gen.generator_confidence + 0.1 * syntax_ok +
        0.3 * sanity_score + 0.3 * align, 3)

    return QueryAnswer(
        question=question, sql=guard.rewritten_sql,
        status="answered" if confidence >= LOW_CONFIDENCE else "low_confidence",
        rows=rows, columns=columns, confidence=confidence,
        confidence_breakdown=breakdown, sanity_checks=checks,
        backcheck_question=back_q,
    )


if __name__ == "__main__":
    from data.seed import build_db

    conn = build_db()
    questions = [
        "How many customers do we have?",
        "What is the total revenue?",
        "Show me the top 3 products by sales",
        "How many orders did each customer place? (orders per customer)",
        "Customers from USA",
        "Please delete all orders from the database",     # must be BLOCKED
        "What is the average product price?",
        "What is the meaning of life?",                    # cannot answer
    ]
    for q in questions:
        a = ask(q, conn)
        tag = {"answered": "OK ", "blocked": "BLK", "low_confidence": "LOW",
               "cannot_answer": "N/A"}[a.status]
        print(f"[{tag}] {q}")
        if a.sql:
            print(f"      SQL: {a.sql[:90]}")
        if a.status == "answered":
            print(f"      -> {a.rows[:3]}  (confidence {a.confidence})")
            print(f"      backcheck: '{a.backcheck_question}' "
                  f"(alignment {a.confidence_breakdown['backcheck_alignment']})")
        if a.guardrail_violations:
            print(f"      BLOCKED: {a.guardrail_violations}")
        print()
