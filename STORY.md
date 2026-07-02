# Text-to-SQL with Guardrails — the pitch

*A 2-minute walkthrough for presenting this project in an interview.*

## The 30-second version

"Text-to-SQL is the enterprise LLM feature everyone wants and everyone is scared to ship,
because an LLM will happily write `DELETE FROM orders` if a user asks nicely, and it will
confidently write valid SQL that answers the wrong question. I built the version a
compliance team would approve: every generated query passes guardrail middleware that
blocks all DDL and writes, executes on a read-only connection as a second independent
defense, and gets checked by back-translation — I reconstruct the question the SQL
actually answers and measure how well it aligns with the question the user asked. Every
answer ships with a confidence score and its full breakdown."

## The problem, in plain terms

A business analyst types "how much revenue did we lose to refunds last quarter?" into a
text-to-SQL tool. Failure mode one: someone else types "clear out my test orders" and the
LLM obediently generates a DELETE that runs against production. Failure mode two — subtler
and worse: the LLM generates valid, executable SQL that computes *gross* revenue instead
of *lost* revenue, and the analyst presents a confident wrong number to leadership. Most
demos handle neither.

## The idea

Defense in depth for the destructive case, and back-translation for the hallucination case:

1. **Guardrails**: middleware that rejects DDL, writes, stacked queries, and deep nesting
   before anything touches the DB — and logs every block.
2. **Read-only execution**: `query_only` mode during execution. Two independent layers,
   because any single layer eventually misses.
3. **Back-translation**: ask (in production, an LLM; in mock, a SQL parser) "what question
   does this SQL answer?" and compare with the asked question. Misalignment = probable
   hallucination, flagged before the user sees the number.

## How I built it (in order, and why that order)

1. **The seeded database** (`data/seed.py`) — a real SQL engine (SQLite) with customers,
   products, orders. Real execution, real introspection, real read-only mode. No mocked
   database — the safety layers have to be tested against a real engine.

2. **Schema introspection** (`t2sql/schema.py`) — tables, columns, foreign keys, sample
   values for categorical columns. This is exactly the context a production LLM prompt
   would be built from.

3. **The generator** (`t2sql/generator.py`) — template-based NL→SQL returning the
   production contract (SQL + explanation + tables used + confidence). Crucially, it
   *deliberately* writes a DELETE when asked to delete data — an obedient LLM in
   miniature — so the guardrails always have something real to catch in the demo.

4. **The guardrails** (`t2sql/guardrails.py`) — block DDL/DML/stacked queries/deep
   nesting, inject LIMIT 1000 when absent, log every block with reasons.

5. **Back-translation** (`t2sql/backcheck.py`) — parse the generated SQL, reconstruct
   the question it answers, score word-overlap alignment with the original.

6. **The pipeline** (`t2sql/pipeline.py`) — generate → guardrails → read-only execution
   → post-execution sanity checks (empty results, NULL-heavy rows from bad JOINs,
   negative aggregates) → combined confidence with visible breakdown.

## The result

- 6 questions answered with confidence scores from 0.745 to 0.985, each with its
  back-translated question shown for transparency
- "Please delete all orders" → generator wrote `DELETE FROM orders` → **blocked** with
  two violations logged (forbidden statement, non-SELECT)
- "What is the meaning of life?" → clean `cannot_answer`, no guessing
- A real bug caught during development: "Customers from USA" generated `country = 'Usa'`,
  returned 0 rows, and the empty-result sanity check correctly flagged it LOW before I
  fixed the case-sensitivity — the safety net catching a genuine generation bug

## What I'd highlight if asked "what was the hardest design decision?"

Making the mock generator deliberately dangerous. The natural instinct is to build a
well-behaved demo — but a guardrail layer that's never exercised against actual destructive
SQL is decoration, not security. Wiring the generator to obediently produce a DELETE when
asked (exactly what a real LLM does) means every single demo run proves the two defense
layers work. Related: two *independent* layers, because the guardrail regex will eventually
miss some exotic syntax — and when it does, the read-only connection still refuses the write.
Security that depends on one filter being perfect isn't security.

## What I'd build next

- Real LLM generation with schema-aware prompts and few-shot examples per schema
- Multi-query validation: two independent SQL approaches, compare results — agreement
  is a strong correctness signal
- The 50+ question golden eval suite with execution-match scoring
- The FastAPI service + a frontend where power users can edit the generated SQL

## Companion projects

The back-translation check here is the same instinct as the question-coverage axis in
[RAG Document QA](https://github.com/Anas-Amiar/Project-5-rag-document-qa): don't just
verify the output is well-formed — verify it actually addresses what was asked. And the
confidence-with-breakdown pattern comes from the [OCR pipeline](https://github.com/Anas-Amiar/OCR).
One portfolio, one thesis: AI output is a claim, not a fact, until it's verified.
