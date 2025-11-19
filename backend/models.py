# backend/models.py
from pydantic import BaseModel
from typing import List, Dict, Any

class Clause(BaseModel):
    clause_id: int
    heading: str
    text: str
    risk_score: float = 0.0

class ClauseAnalysis(BaseModel):
    clause: Dict[str, Any]
    classification: Dict[str, Any]
    cases: List[Dict[str, Any]]
    compliance: Dict[str, Any]
    explain: Dict[str, Any]
