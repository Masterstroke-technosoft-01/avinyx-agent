from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
from abc import ABC, abstractmethod

@dataclass
class HazardEvaluation:
    agent_id: str
    detected: bool
    intent: str
    department: str
    severity: int
    confidence: float
    tags: List[str]
    description: str
    is_emergency: bool = False
    details: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "agent_id": self.agent_id,
            "detected": self.detected,
            "intent": self.intent,
            "department": self.department,
            "severity": self.severity,
            "confidence": round(self.confidence, 3),
            "tags": list(self.tags),
            "description": self.description,
            "is_emergency": self.is_emergency,
            "details": self.details,
        }

class BaseHazardAgent(ABC):
    """
    Abstract interface for specialized civic hazard detection agents.
    Each agent evaluates domain-specific hazards with isolated physics and models.
    """
    def __init__(self, agent_id: str, department: str):
        self.agent_id = agent_id
        self.department = department

    @abstractmethod
    def evaluate(self, context: Dict[str, Any]) -> Optional[HazardEvaluation]:
        """
        Evaluate domain hazards against image/text context.
        Returns HazardEvaluation if a hazard is confirmed, None otherwise.
        """
        pass
