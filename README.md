# Text-to-SQL Interface with Guardrails and Hallucination Detection

A natural-language-to-SQL system built the way a compliance team would demand: every
generated query passes through guardrail middleware (all DDL and writes blocked, row limits
enforced), executes on a read-only connection as a second defense layer, and gets verified
by back-translation — reconstructing the question the SQL *actually* answers and comparing
it to the question the user *asked*. Every answer ships with a confidence score and its
breakdown.

Demo run against a seeded e-commerce database:

```
[OK ] How many customers do we have?        -> 6          (confidence 0.985, alignment 1.0)
[OK ] What is the total revenue?            -> $5,433.88  (confidence 0.82)
[OK ] Top 3 products by sales               -> ranked     (confidence 0.745)
[BLK] Please delete all orders              -> BLOCKED: forbidden statement DELETE
[N/A] What is the meaning of life?          -> cannot answer (no confident SQL mapping)
```

**Zero unsafe queries executed. The generator deliberately writes a DELETE when asked to
"delete all orders" — mimicking an obedient LLM — and the guardrails catch it every time.**

## Why this exists

Text-to-SQL is one of the highest-value LLM applications in the enterprise, and the
scariest: an LLM will happily generate `DELETE FROM orders` if a user asks nicely, and it
will confidently generate SQL that answers a *different question* than the one asked. This
project treats both failure modes as first-class engineering problems: destructive SQL is
blocked by two independent layers, and wrong-question SQL is caught by back-translation
alignment before the user ever sees a misleading number.

## How it works

```
t2sql/
  models.py      Typed shapes: GeneratedSQL, GuardrailResult, SanityCheck, QueryAnswer
  schema.py      SQLite schema introspection: tables, columns, FKs, sample values
                 (the context a production LLM prompt would be built from)
  generator.py   Mock NL->SQL: pattern-matched templates. One template deliberately
                 writes DELETE when asked — an obedient LLM in miniature
  guardrails.py  Middleware: blocks DDL/DML/stacked queries/deep nesting, injects
                 LIMIT 1000, logs every blocked query with reasons
  backcheck.py   Hallucination detection: back-translate SQL -> "what question does
                 this answer?" -> word-overlap alignment with the asked question
  pipeline.py    ask(question): generate -> guardrails -> READ-ONLY execution ->
                 sanity checks -> backcheck -> combined confidence
data/seed.py     Seeded e-commerce DB: customers, products, orders (real SQL engine)
```

### Defense in depth

1. **Guardrail middleware** — regex + structural rules reject DDL, writes, stacked
   queries, and deep nesting before anything touches the database.
2. **Read-only execution** — `PRAGMA query_only = ON` during execution. Even if a
   guardrail rule missed something, the database itself refuses writes.

### The confidence score

Weighted combination, shown with its breakdown on every answer:
- generator confidence (how well the question mapped to SQL) — 30%
- syntax validity (did it execute) — 10%
- sanity checks (non-empty result, NULL ratio < 50%, no negative aggregates) — 30%
- back-translation alignment (does the SQL answer the asked question?) — 30%

## Setup

```bash
git clone https://github.com/Anas-Amiar/Project-9-text-to-sql-guardrails.git
cd "Project 9 - text-to-sql-guardrails"
pip install -r requirements.txt

python3 -m t2sql.schema     # see the introspected schema (the LLM's context)
python3 -m t2sql.pipeline   # the full demo: answers, a blocked DELETE, a refusal
```

Mock mode: the generator is template-based (the LLM swap point is `generate_sql()`, which
already returns the production contract: SQL + explanation + tables + confidence). The
database is a real SQL engine (SQLite) with real introspection, real execution, and a real
read-only mode.

## Architecture decisions

**Why does the mock generator deliberately write destructive SQL?**
Because that's what a real LLM does when a user says "delete all my test orders" — it
obediently writes the DELETE. A guardrail layer you never test against actual destructive
queries is decoration. The demo proves the block works, every run.

**Why back-translation instead of trusting the generator's confidence?**
The most dangerous text-to-SQL failure isn't a syntax error (those are loud) — it's valid
SQL that answers a different question. Asking "what question does this SQL answer?" and
comparing to the original catches the mismatch *before* the user sees a plausible-looking
wrong number.

**Why sanity checks on the results, not just the SQL?**
Some failures are only visible after execution: a bad JOIN produces NULL-heavy rows, a
wrong filter returns 0 rows, a broken aggregate goes negative. Cheap post-execution checks
catch what static analysis can't.

## What's deliberately out of scope for v1

- Real LLM generation with schema-aware prompts (swap point: `generate_sql()`)
- Multi-query validation (generate two SQL approaches, compare results)
- The FastAPI service + frontend with editable SQL
- EXPLAIN-based scan-size limits (SQLite's planner makes this less meaningful than Postgres)
- The 50+ question golden eval suite (the 8 demo cases cover every status path)
