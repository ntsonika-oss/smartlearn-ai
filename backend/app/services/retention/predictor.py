from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
import math
from typing import Dict, List, Optional, Protocol

from app.core.config import get_settings


SCIENTIFIC_DISCLAIMER = (
    "These scores represent estimated knowledge retention risk derived from your study "
    "intervals, quiz accuracy, revision frequency, and topic difficulty. They are decision-"
    "support estimates, not scientifically measured biological memory retention."
)


@dataclass
class RetentionInputFeatures:
    topic_id: str
    topic_title: str
    difficulty_level: str
    days_since_last_study: float
    quiz_scores: List[float]
    revision_count: int
    total_study_sessions: int
    total_study_minutes: int
    has_studied: bool


@dataclass
class RetentionOutput:
    model_version: str
    estimated_retention_score: float
    risk_score: float
    risk_level: str
    stability_days: float
    recommended_interval_days: int
    next_recommended_revision: date
    avg_quiz_score: Optional[float]
    recent_quiz_score: Optional[float]
    performance_trend: float
    factor_contributions: Dict[str, float]
    reasons: List[str]
    explanation: str


class RetentionPredictorProtocol(Protocol):
    """Interface allowing drop-in replacement with a trained ML model later."""

    model_version: str

    def predict(self, features: RetentionInputFeatures, now: Optional[datetime] = None) -> RetentionOutput:
        ...


class ExplainableRetentionModelV1:
    """
    Transparent, explainable baseline retention predictor grounded in an adapted
    Ebbinghaus exponential decay model modulated by spaced-repetition stability,
    recency-weighted quiz accuracy, performance trend, and topic difficulty.
    """

    model_version = "explainable_v1"

    BASE_STABILITY_DAYS = {
        "easy": 6.0,
        "medium": 3.8,
        "hard": 2.4,
    }

    @staticmethod
    def _clamp(value: float, low: float, high: float) -> float:
        return max(low, min(high, value))

    def predict(
        self,
        features: RetentionInputFeatures,
        now: Optional[datetime] = None,
    ) -> RetentionOutput:
        ref_now = now or datetime.now(timezone.utc)
        difficulty = features.difficulty_level if features.difficulty_level in self.BASE_STABILITY_DAYS else "medium"
        base_stability = self.BASE_STABILITY_DAYS[difficulty]

        scores = features.quiz_scores
        avg_quiz: Optional[float] = None
        recent_quiz: Optional[float] = None
        trend = 0.0

        if scores:
            avg_quiz = round(sum(scores) / len(scores), 1)
            recent_quiz = round(scores[-1], 1)
            # Exponential recency-weighted quiz mastery
            weights = [1.45 ** idx for idx in range(len(scores))]
            weighted_quiz = sum(s * w for s, w in zip(scores, weights)) / sum(weights)
            if len(scores) >= 2:
                earlier_avg = sum(scores[:-1]) / len(scores[:-1])
                trend = round(scores[-1] - earlier_avg, 1)
        else:
            weighted_quiz = None

        # Compute memory stability S in days
        rev_multiplier = 1.0 + 0.65 * min(features.revision_count, 8)
        quiz_multiplier = (
            0.50 + 0.85 * (weighted_quiz / 100.0)
            if weighted_quiz is not None
            else 0.78
        )
        study_multiplier = 0.85 + 0.25 * min(features.total_study_minutes / 90.0, 1.0)
        trend_multiplier = 1.0 + 0.15 * self._clamp(trend / 100.0, -0.5, 0.5)

        stability_days = round(
            base_stability
            * rev_multiplier
            * quiz_multiplier
            * study_multiplier
            * trend_multiplier,
            2,
        )
        stability_days = max(1.0, stability_days)

        days_elapsed = max(0.0, features.days_since_last_study)
        reasons: List[str] = []

        if not features.has_studied and not scores:
            # Topic has been added but never studied or quizzed yet
            initial_map = {"easy": 46.0, "medium": 38.0, "hard": 30.0}
            estimated_retention = initial_map[difficulty]
            reasons.append("Topic has not been studied or assessed yet.")
            reasons.append(f"Difficulty is set to {difficulty}, lowering baseline readiness.")
        else:
            decay_factor = math.exp(-days_elapsed / stability_days)
            mastery_anchor = 0.74 + 0.26 * ((weighted_quiz / 100.0) if weighted_quiz is not None else 0.65)
            raw_retention = 100.0 * decay_factor * mastery_anchor
            estimated_retention = round(self._clamp(raw_retention, 5.0, 99.0), 1)

            if days_elapsed >= 7:
                reasons.append(f"{days_elapsed:.1f} days have elapsed since your last study/revision.")
            elif days_elapsed >= 3:
                reasons.append(f"{days_elapsed:.1f} days since last review; memory decay is accelerating.")
            else:
                reasons.append(f"Studied recently ({days_elapsed:.1f} days ago), keeping decay low.")

            if recent_quiz is not None:
                if recent_quiz < 60:
                    reasons.append(f"Recent quiz accuracy ({recent_quiz:.0f}%) indicates conceptual gaps.")
                elif recent_quiz >= 80:
                    reasons.append(f"Strong recent quiz accuracy ({recent_quiz:.0f}%) reinforces stability.")
                else:
                    reasons.append(f"Moderate quiz accuracy ({recent_quiz:.0f}%) leaves room for reinforcement.")
            else:
                reasons.append("No quiz attempts recorded yet; estimate relies on study recency and difficulty.")

            if features.revision_count == 0:
                reasons.append("No completed revisions recorded yet (0 spaced-repetition cycles).")
            else:
                reasons.append(f"{features.revision_count} completed revision(s) extended memory stability to {stability_days:.1f}d.")

            if difficulty == "hard":
                reasons.append("High topic difficulty accelerates forgetting without frequent recall.")

            if trend <= -10:
                reasons.append(f"Recent performance dipped by {abs(trend):.0f}% compared to earlier attempts.")
            elif trend >= 10:
                reasons.append(f"Performance improved by +{trend:.0f}% across recent quizzes.")

        risk_score = round(100.0 - estimated_retention, 1)
        if estimated_retention >= 70.0:
            risk_level = "low"
        elif estimated_retention >= 45.0:
            risk_level = "medium"
        else:
            risk_level = "high"

        # Recommended interval targets retaining ~75% before next review
        ideal_interval = max(1, min(30, round(stability_days * (-math.log(0.75)))))
        if risk_level == "high":
            recommended_interval_days = 1
            next_revision = ref_now.date()
        elif risk_level == "medium":
            recommended_interval_days = min(ideal_interval, 3)
            next_revision = ref_now.date() + timedelta(days=1)
        else:
            recommended_interval_days = max(2, ideal_interval)
            next_revision = ref_now.date() + timedelta(days=recommended_interval_days)

        # Normalized factor contributions summing to a clear diagnostic breakdown
        time_decay_penalty = round(-min(60.0, (1.0 - math.exp(-days_elapsed / stability_days)) * 60.0), 1)
        quiz_boost = round(((weighted_quiz - 50.0) * 0.45) if weighted_quiz is not None else 0.0, 1)
        revision_boost = round(min(25.0, features.revision_count * 5.0), 1)
        difficulty_penalty = {"easy": 4.0, "medium": 0.0, "hard": -8.0}[difficulty]
        trend_impact = round(self._clamp(trend * 0.2, -10.0, 10.0), 1)

        factor_contributions = {
            "time_decay": time_decay_penalty,
            "quiz_mastery": quiz_boost,
            "revision_reinforcement": revision_boost,
            "difficulty_load": difficulty_penalty,
            "performance_trend": trend_impact,
        }

        explanation = " ".join(reasons)

        return RetentionOutput(
            model_version=self.model_version,
            estimated_retention_score=estimated_retention,
            risk_score=risk_score,
            risk_level=risk_level,
            stability_days=stability_days,
            recommended_interval_days=recommended_interval_days,
            next_recommended_revision=next_revision,
            avg_quiz_score=avg_quiz,
            recent_quiz_score=recent_quiz,
            performance_trend=trend,
            factor_contributions=factor_contributions,
            reasons=reasons,
            explanation=explanation,
        )


def get_retention_predictor() -> RetentionPredictorProtocol:
    """Factory returning the configured retention model backend."""
    settings = get_settings()
    # Designed so a trained scikit-learn / ML predictor can be plugged in via RETENTION_MODEL_BACKEND
    if settings.RETENTION_MODEL_BACKEND == "explainable_v1":
        return ExplainableRetentionModelV1()
    return ExplainableRetentionModelV1()
