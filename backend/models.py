from pydantic import BaseModel
from typing import List, Optional

class Clause(BaseModel):
    clause_id: int
    heading: Optional[str]
    text: str
