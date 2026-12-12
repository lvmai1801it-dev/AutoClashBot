from dataclasses import dataclass, field
from datetime import datetime
from uuid import uuid4

@dataclass
class Session:
    started_at: datetime
    id: str = field(default_factory=lambda: uuid4().hex, init=False)
    ended_at: datetime | None = None
    iterations: int = 0
    last_iteration_ms: float = 0.0
    errors: int = 0
    last_error: str | None = None
