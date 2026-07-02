"""
Hallucination detection via back-translation: reconstruct the question the
generated SQL actually answers, then compare it to the question the user
asked.  Big divergence = the SQL probably answers the wrong question.

In production the back-translation is an LLM call ("What question does this
SQL answer?").  In mock mode we reconstruct it from the parsed SQL, which
gives the same alignment signal deterministically.
"""

import re


def back_translate(sql: str) -> str:
    """Reconstruct the natural-language question this SQL answers."""
    s = sql.upper()
    m_from = re.search(r"FROM\s+(\w+)", s)
    table = m_from.group(1).lower() if m_from else "data"

    if "COUNT(*)" in s and "GROUP BY" not in s:
        return f"how many rows are in {table}"
    if "SUM(" in s and "GROUP BY" not in s:
        col = re.search(r"SUM\(([^)]+)\)", s).group(1).lower()
        return f"what is the total of {col} in {table}"
    if "AVG(" in s:
        col = re.search(r"AVG\(([^)]+)\)", s).group(1).lower()
        return f"what is the average {col} in {table}"
    if "GROUP BY" in s and "ORDER BY" in s and "LIMIT" in s:
        return f"what are the top {table} ranked by an aggregate"
    if "GROUP BY" in s:
        return f"what is the breakdown per group in {table}"
    if "WHERE" in s:
        cond = re.search(r"WHERE\s+(\w+)", s).group(1).lower()
        return f"which rows in {table} match a condition on {cond}"
    return f"list rows from {table}"


def alignment_score(question: str, back_question: str) -> float:
    """Word-overlap alignment between the asked and reconstructed questions."""
    stop = {"the", "a", "an", "is", "are", "in", "of", "what", "how", "which",
            "many", "much", "me", "all", "per", "by", "to", "and", "on", "rows"}
    q1 = {w for w in re.findall(r"[a-z]+", question.lower()) if w not in stop}
    q2 = {w for w in re.findall(r"[a-z]+", back_question.lower()) if w not in stop}
    # normalize simple plural/singular so 'customers' matches 'customer'
    norm = lambda ws: {w.rstrip("s") for w in ws}
    q1, q2 = norm(q1), norm(q2)
    if not q1 or not q2:
        return 0.0
    return len(q1 & q2) / min(len(q1), len(q2))
