# Author: Rajib Dash

"""Policy gate, bounded Top-1/Top-K selection, and deterministic fallback.

Implements, for synthetic inputs only, the runtime policy proposed in
`docs/AI_Assisted_LTM_Rel20_Presenter_Edition.md` (slides 4, 7, 12, 14, 18):

  - confidence >= high_confidence                   -> TOP1
  - low_confidence <= confidence < high_confidence  -> TOPK (at most max_k)
  - anything else, including any scoring failure    -> BASELINE

The result is advisory: nothing here prepares a cell or sends a message.
Thresholds, reason codes, and the baseline rule are project choices, not
3GPP requirements.
"""

from __future__ import annotations

import enum
import json
import math
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from .config import PolicyConfig
from .data import MobilityFeatures

SCHEMA_VERSION = "1.0"


class DecisionMode(enum.Enum):
    TOP1 = "TOP1"
    TOPK = "TOPK"
    BASELINE = "BASELINE"


class ReasonCode(enum.Enum):
    """Why a decision was taken. The first five names come from slide 14."""

    AI_TOP1_HIGH_CONF = "AI_TOP1_HIGH_CONF"
    AI_TOPK_RISK_MITIGATION = "AI_TOPK_RISK_MITIGATION"
    FALLBACK_LOW_CONF = "FALLBACK_LOW_CONF"
    FALLBACK_TIMEOUT = "FALLBACK_TIMEOUT"
    FALLBACK_STALE_FEATURES = "FALLBACK_STALE_FEATURES"
    FALLBACK_AI_UNAVAILABLE = "FALLBACK_AI_UNAVAILABLE"
    FALLBACK_NO_ADMISSIBLE_TARGET = "FALLBACK_NO_ADMISSIBLE_TARGET"


class ProbabilityModel(Protocol):
    def predict_probability(self, features: MobilityFeatures) -> float: ...


@dataclass(frozen=True)
class CandidateCell:
    cell_id: str
    features: MobilityFeatures
    age_ms: float = 0.0

    def __post_init__(self) -> None:
        if not isinstance(self.cell_id, str) or not self.cell_id:
            raise ValueError("cell_id must be a non-empty string")
        if not math.isfinite(self.age_ms) or self.age_ms < 0:
            raise ValueError("age_ms must be a finite non-negative number")
        self.features.as_tuple()


@dataclass(frozen=True)
class CandidateRequest:
    ho_txn_id: str
    candidates: tuple[CandidateCell, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.ho_txn_id, str) or not self.ho_txn_id:
            raise ValueError("hoTxnId must be a non-empty string")
        if not self.candidates:
            raise ValueError("at least one candidate cell is required")
        if len({c.cell_id for c in self.candidates}) != len(self.candidates):
            raise ValueError("candidate cell identifiers must be unique")


@dataclass(frozen=True)
class RankedCandidate:
    cell_id: str
    score: float
    confidence: float


@dataclass(frozen=True)
class CandidateDecision:
    ho_txn_id: str
    mode: DecisionMode
    reason: ReasonCode
    # Cells to prepare, best first. Empty means "stay on the serving cell".
    selected_cells: tuple[str, ...]
    # Every scored cell, including those the policy did not select. Empty
    # when scoring failed or nothing was eligible to be scored.
    ranked_candidates: tuple[RankedCandidate, ...]
    validity_ms: float
    inference_ms: float
    model_version: str
    policy_version: str

    def to_dict(self) -> dict[str, Any]:
        """Return the versioned, JSON-serializable response."""
        return {
            "schemaVersion": SCHEMA_VERSION,
            "hoTxnId": self.ho_txn_id,
            "mode": self.mode.value,
            "reasonCode": self.reason.value,
            "selectedCells": list(self.selected_cells),
            "rankedCandidates": [
                {"cell": c.cell_id, "score": c.score, "confidence": c.confidence}
                for c in self.ranked_candidates
            ],
            "validityMs": self.validity_ms,
            "inferenceMs": self.inference_ms,
            "modelVersion": self.model_version,
            "policyVersion": self.policy_version,
        }


def baseline_select(
    candidates: Sequence[CandidateCell], margin_db: float
) -> tuple[str, ...]:
    """Pick the strongest neighbour at or above a fixed margin, without AI."""
    qualifying = [
        c for c in candidates if c.features.neighbor_margin_db >= margin_db
    ]
    if not qualifying:
        return ()
    best = min(qualifying, key=lambda c: (-c.features.neighbor_margin_db, c.cell_id))
    return (best.cell_id,)


class CandidatePolicy:
    """Rank candidate cells and apply the confidence/freshness/load policy.

    Scoring is synchronous, so the latency budget is checked when scoring
    returns: a late result is discarded, but a hung model is not interrupted.
    """

    def __init__(
        self,
        model: ProbabilityModel | None,
        config: PolicyConfig,
        decision_threshold: float = 0.5,
        model_version: str = "unversioned",
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        if not 0 <= decision_threshold <= 1:
            raise ValueError("decision_threshold must be between 0 and 1")
        self._model = model
        self._config = config
        self._decision_threshold = decision_threshold
        self._model_version = model_version
        self._clock = clock

    def decide(self, request: CandidateRequest) -> CandidateDecision:
        config = self._config
        fresh = [c for c in request.candidates if c.age_ms <= config.freshness_ms]
        if not fresh:
            return self._decision(request, (), ReasonCode.FALLBACK_STALE_FEATURES)

        admissible = [
            c for c in fresh if c.features.target_load <= config.max_target_load
        ]
        if not admissible:
            return self._decision(
                request, (), ReasonCode.FALLBACK_NO_ADMISSIBLE_TARGET
            )

        started = self._clock()
        try:
            ranked = self._rank(admissible)
        except Exception:  # Any model failure must reach the baseline path.
            ranked = None
        inference_ms = (self._clock() - started) * 1000

        if ranked is None:
            reason = ReasonCode.FALLBACK_AI_UNAVAILABLE
        elif inference_ms > config.latency_budget_ms:
            ranked, reason = None, ReasonCode.FALLBACK_TIMEOUT
        else:
            eligible = [
                c
                for c in ranked
                if c.score >= self._decision_threshold
                and c.confidence >= config.low_confidence
            ]
            if eligible:
                return self._ai_decision(request, ranked, eligible, inference_ms)
            reason = ReasonCode.FALLBACK_LOW_CONF

        return self._decision(
            request,
            baseline_select(admissible, config.baseline_margin_db),
            reason,
            ranked=ranked or (),
            inference_ms=inference_ms,
        )

    def _rank(self, candidates: Sequence[CandidateCell]) -> tuple[RankedCandidate, ...]:
        if self._model is None:
            raise RuntimeError("no model is loaded")
        ranked = []
        for candidate in candidates:
            score = self._model.predict_probability(candidate.features)
            if not 0 <= score <= 1:
                raise ValueError("model returned an invalid probability")
            # Confidence that switching is right: 0 at an even split, 1 when
            # certain. A confident "do not switch" also yields 0.
            confidence = max(0.0, 2 * score - 1)
            ranked.append(RankedCandidate(candidate.cell_id, score, confidence))
        return tuple(sorted(ranked, key=lambda c: (-c.score, c.cell_id)))

    def _ai_decision(
        self,
        request: CandidateRequest,
        ranked: tuple[RankedCandidate, ...],
        eligible: Sequence[RankedCandidate],
        inference_ms: float,
    ) -> CandidateDecision:
        if eligible[0].confidence >= self._config.high_confidence:
            mode, reason, limit = DecisionMode.TOP1, ReasonCode.AI_TOP1_HIGH_CONF, 1
        else:
            mode = DecisionMode.TOPK
            reason = ReasonCode.AI_TOPK_RISK_MITIGATION
            limit = self._config.max_k
        return self._decision(
            request,
            tuple(c.cell_id for c in eligible[:limit]),
            reason,
            mode=mode,
            ranked=ranked,
            inference_ms=inference_ms,
        )

    def _decision(
        self,
        request: CandidateRequest,
        selected: tuple[str, ...],
        reason: ReasonCode,
        mode: DecisionMode = DecisionMode.BASELINE,
        ranked: tuple[RankedCandidate, ...] = (),
        inference_ms: float = 0.0,
    ) -> CandidateDecision:
        return CandidateDecision(
            ho_txn_id=request.ho_txn_id,
            mode=mode,
            reason=reason,
            selected_cells=selected,
            ranked_candidates=ranked,
            validity_ms=self._config.validity_ms,
            inference_ms=inference_ms,
            model_version=self._model_version,
            policy_version=self._config.version,
        )


def load_request(path: str | Path) -> CandidateRequest:
    """Load a versioned candidate request from a JSON file."""
    values = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(values, dict):
        raise ValueError("candidate request must be a JSON object")
    if values.get("schemaVersion") != SCHEMA_VERSION:
        raise ValueError(f"schemaVersion must be {SCHEMA_VERSION!r}")
    try:
        return CandidateRequest(
            ho_txn_id=values["hoTxnId"],
            candidates=tuple(
                CandidateCell(
                    cell_id=item["cell"],
                    features=MobilityFeatures(
                        neighbor_margin_db=item["neighborMarginDb"],
                        target_load=item["targetLoad"],
                    ),
                    age_ms=item["ageMs"],
                )
                for item in values["candidateCells"]
            ),
        )
    except KeyError as error:
        raise ValueError(f"candidate request is missing {error}") from error
