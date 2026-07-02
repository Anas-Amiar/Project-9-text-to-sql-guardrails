from pydantic import BaseModel
from typing import Optional, Literal


class GeneratedSQL(BaseModel):
    sql: str
    explanation: str
    tables_used: list[str]
    generator_confidence: float    # the generator's own belief it mapped the question


class GuardrailResult(BaseModel):
    allowed: bool
    violations: list[str]          # every rule the query broke
    rewritten_sql: Optional[str] = None   # e.g. with LIMIT injected


class SanityCheck(BaseModel):
    name: str
    passed: bool
    detail: str


class QueryAnswer(BaseModel):
    question: str
    sql: Optional[str]
    status: Literal["answered", "blocked", "low_confidence", "cannot_answer"]
    rows: list[tuple] = []
    columns: list[str] = []
    confidence: float = 0.0
    confidence_breakdown: dict[str, float] = {}
    guardrail_violations: list[str] = []
    sanity_checks: list[SanityCheck] = []
    backcheck_question: Optional[str] = None
