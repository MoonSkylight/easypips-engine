from dataclasses import asdict
from typing import Dict, List, Optional

import pandas as pd

from strategies import (
    BaseStrategy,
    STRATEGY_REGISTRY,
    StrategySignal,
)

DEFAULT_WEIGHTS = {
    "ict": {"win_rate": 58.0, "profit_factor": 1.25, "drawdown": 12.0},
    "price_action": {"win_rate": 61.0, "profit_factor": 1.35, "drawdown": 10.0},
    "orb": {"win_rate": 54.0, "profit_factor": 1.15, "drawdown": 15.0},
    "algo": {"win_rate": 64.0, "profit_factor": 1.48, "drawdown": 9.0},
}


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(value, high))


def metric_to_weight(win_rate: float, profit_factor: float, drawdown: float) -> float:
    win_score = clamp((win_rate - 45.0) / 25.0, 0.0, 1.0)
    pf_score = clamp((profit_factor - 1.0) / 1.0, 0.0, 1.0)
    dd_penalty = clamp(drawdown / 30.0, 0.0, 1.0)

    weight = (win_score * 0.45) + (pf_score * 0.45) + ((1.0 - dd_penalty) * 0.10)
    return round(max(weight, 0.05), 4)


def build_weight_table(
    custom_metrics: Optional[Dict[str, Dict[str, float]]] = None
) -> Dict[str, float]:
    metrics = custom_metrics or DEFAULT_WEIGHTS
    return {
        name: metric_to_weight(
            values.get("win_rate", 50.0),
            values.get("profit_factor", 1.0),
            values.get("drawdown", 20.0),
        )
        for name, values in metrics.items()
    }


def run_weighted_strategies(
    market: str,
    df: pd.DataFrame,
    timeframe: str = "5m",
    custom_metrics: Optional[Dict[str, Dict[str, float]]] = None,
    min_vote_weight: float = 0.55,
    min_confidence: int = 60,
) -> dict:
    signals: List[StrategySignal] = []
    weights = build_weight_table(custom_metrics)

    weighted_buy = 0.0
    weighted_sell = 0.0
    active_confidences: List[float] = []

    for strategy_key, cls in STRATEGY_REGISTRY.items():
        try:
            signal = cls(market, df, timeframe).analyze()
        except Exception as exc:
            signal = StrategySignal(
                strategy=cls.name,
                market=market.upper(),
                decision="WAIT",
                entry=None,
                stop_loss=None,
                tp1=None,
                tp2=None,
                tp3=None,
                confidence=0,
                risk="HIGH",
                reason=f"strategy error: {exc}",
            )

        signals.append(signal)

        strategy_weight = weights.get(strategy_key, 0.1)
        if signal.decision == "BUY":
            weighted_buy += strategy_weight * (signal.confidence / 100.0)
            active_confidences.append(signal.confidence)
        elif signal.decision == "SELL":
            weighted_sell += strategy_weight * (signal.confidence / 100.0)
            active_confidences.append(signal.confidence)

    final = "WAIT"
    decision_strength = 0.0

    if weighted_buy >= min_vote_weight and weighted_buy > weighted_sell:
        final = "BUY"
        decision_strength = weighted_buy
    elif weighted_sell >= min_vote_weight and weighted_sell > weighted_buy:
        final = "SELL"
        decision_strength = weighted_sell

    avg_conf = int(sum(active_confidences) / len(active_confidences)) if active_confidences else 0
    confidence = int(clamp((avg_conf * 0.7) + (decision_strength * 100 * 0.3), 0, 100))

    if final != "WAIT" and confidence < min_confidence:
        final = "WAIT"

    base = BaseStrategy(market, df, timeframe)
    entry, sl, tp1, tp2, tp3 = base.levels(final)

    risk = (
        "LOW" if confidence >= 85 and final != "WAIT"
        else "MEDIUM" if confidence >= 70 and final != "WAIT"
        else "HIGH"
    )

    return {
        "market": market.upper(),
        "timeframe": timeframe,
        "decision": final,
        "entry": entry,
        "stop_loss": sl,
        "tp1": tp1,
        "tp2": tp2,
        "tp3": tp3,
        "confidence": confidence,
        "risk": risk,
        "weighted_votes": {
            "BUY": round(weighted_buy, 4),
            "SELL": round(weighted_sell, 4),
        },
        "weights_used": weights,
        "strategies": [asdict(s) for s in signals],
        "disclaimer": "Educational AI analysis only. Not financial advice. Backtest before live trading.",
    }