# Author: Rajib Dash

import json
import math
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class PolicyConfig:
    """Tunable limits for `ltm_agent.policy`; experimental, not 3GPP values."""

    version: str = "1.0"
    high_confidence: float = 0.8
    low_confidence: float = 0.4
    max_k: int = 2
    freshness_ms: float = 200
    latency_budget_ms: float = 20
    validity_ms: float = 50
    max_target_load: float = 0.9
    baseline_margin_db: float = 3.0

    def __post_init__(self) -> None:
        if not isinstance(self.version, str) or not self.version:
            raise ValueError("policy version must be a non-empty string")
        if not 0 <= self.low_confidence <= self.high_confidence <= 1:
            raise ValueError(
                "confidence thresholds must satisfy 0 <= low <= high <= 1"
            )
        if not isinstance(self.max_k, int) or self.max_k < 1:
            raise ValueError("max_k must be a positive integer")
        for name in ("freshness_ms", "latency_budget_ms", "validity_ms"):
            value = getattr(self, name)
            if not math.isfinite(value) or value <= 0:
                raise ValueError(f"{name} must be a finite positive number")
        if not 0 <= self.max_target_load <= 1:
            raise ValueError("max_target_load must be between 0 and 1")
        if not math.isfinite(self.baseline_margin_db):
            raise ValueError("baseline_margin_db must be finite")


@dataclass(frozen=True)
class AgentConfig:
    seed: int = 7
    samples: int = 160
    train_fraction: float = 0.8
    epochs: int = 800
    learning_rate: float = 0.1
    decision_threshold: float = 0.5
    policy: PolicyConfig = field(default_factory=PolicyConfig)

    def __post_init__(self) -> None:
        if self.samples < 4:
            raise ValueError("samples must be at least 4")
        if not 0 < self.train_fraction < 1:
            raise ValueError("train_fraction must be between 0 and 1")
        if self.epochs < 1:
            raise ValueError("epochs must be positive")
        if not math.isfinite(self.learning_rate) or self.learning_rate <= 0:
            raise ValueError("learning_rate must be a finite positive number")
        if not 0 <= self.decision_threshold <= 1:
            raise ValueError("decision_threshold must be between 0 and 1")


def load_config(path: str | Path) -> AgentConfig:
    values = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(values, dict):
        raise ValueError("configuration must be a JSON object")
    if "policy" in values:
        if not isinstance(values["policy"], dict):
            raise ValueError("policy configuration must be a JSON object")
        values["policy"] = PolicyConfig(**values["policy"])
    return AgentConfig(**values)
