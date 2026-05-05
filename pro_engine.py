from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Literal, Optional
import math
import pandas as pd

Decision = Literal["BUY", "SELL", "WAIT"]


@dataclass
class ProSignal:
    market: str
    timeframe: str
    decision: Decision
    entry: Optional[float]
    stop_loss: Optional[float]
    tp1: Optional[float]
    tp2: Optional[float]
    tp3: Optional[float]
    confidence: int
    risk: str
    rr_to_tp1: Optional[float]
    spread_warning: str
    news_warning: str
    reasons: list[str] = field(default_factory=list)
    strategy_votes: dict = field(default_factory=dict)
    invalidation: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


class ProAIEngine:
    """
    EasyPips Pro AI Engine.

    This is an analysis engine, not a guaranteed predictor.
    It combines market structure, candle behaviour, liquidity, momentum,
    volatility, and strategy voting into BUY / SELL / WAIT outputs.
    """

    def __init__(self, market: str, df: pd.DataFrame, timeframe: str = "5m"):
        self.market = market.upper()
        self.timeframe = timeframe
        self.df = self._prepare(df)

    def _prepare(self, df: pd.DataFrame) -> pd.DataFrame:
        out = df.copy()
        out.columns = [str(c).lower().strip() for c in out.columns]
        rename_map = {
            "open": "open", "high": "high", "low": "low", "close": "close",
            "volume": "volume", "datetime": "time", "date": "time", "timestamp": "time",
        }
        out = out.rename(columns={c: rename_map.get(c, c) for c in out.columns})
        required = {"open", "high", "low", "close"}
        missing = required - set(out.columns)
        if missing:
            raise ValueError(f"Missing columns: {sorted(missing)}")
        if "volume" not in out.columns:
            out["volume"] = 0
        for col in ["open", "high", "low", "close", "volume"]:
            out[col] = pd.to_numeric(out[col], errors="coerce")
        out = out.dropna(subset=["open", "high", "low", "close"]).reset_index(drop=True)
        if len(out) < 120:
            raise ValueError("Need at least 120 candles for pro analysis")
        return out

    def latest(self) -> pd.Series:
        return self.df.iloc[-1]

    def round_price(self, value: Optional[float]) -> Optional[float]:
        if value is None or math.isnan(value):
            return None
        if self.market in {"EURUSD", "AUDUSD"}:
            return round(value, 5)
        if self.market == "GBPJPY":
            return round(value, 3)
        return round(value, 2)

    def atr(self, period: int = 14) -> float:
        df = self.df.copy()
        df["prev_close"] = df["close"].shift(1)
        df["tr"] = pd.concat([
            df["high"] - df["low"],
            (df["high"] - df["prev_close"]).abs(),
            (df["low"] - df["prev_close"]).abs(),
        ], axis=1).max(axis=1)
        atr = df["tr"].rolling(period).mean().iloc[-1]
        if pd.isna(atr) or atr <= 0:
            atr = df["tr"].mean()
        return float(atr)

    def add_indicators(self) -> pd.DataFrame:
        df = self.df.copy()
        df["ema9"] = df["close"].ewm(span=9, adjust=False).mean()
        df["ema21"] = df["close"].ewm(span=21, adjust=False).mean()
        df["ema50"] = df["close"].ewm(span=50, adjust=False).mean()
        df["range"] = df["high"] - df["low"]
        df["body"] = (df["close"] - df["open"]).abs()
        df["upper_wick"] = df["high"] - df[["open", "close"]].max(axis=1)
        df["lower_wick"] = df[["open", "close"]].min(axis=1) - df["low"]
        typical = (df["high"] + df["low"] + df["close"]) / 3
        vol = df["volume"].replace(0, 1)
        df["vwap"] = (typical * vol).cumsum() / vol.cumsum()
        return df

    def trend_bias(self) -> str:
        df = self.add_indicators()
        c = df.iloc[-1]
        if c["close"] > c["ema9"] > c["ema21"] > c["ema50"]:
            return "bullish"
        if c["close"] < c["ema9"] < c["ema21"] < c["ema50"]:
            return "bearish"
        return "mixed"

    def candle_signal(self) -> tuple[str, list[str]]:
        df = self.add_indicators()
        c = df.iloc[-1]
        p = df.iloc[-2]
        reasons = []
        bias = "neutral"
        body_ratio = c["body"] / max(c["range"], 0.000001)

        if p["close"] < p["open"] and c["close"] > c["open"] and c["close"] > p["open"] and c["open"] < p["close"]:
            bias = "bullish"
            reasons.append("bullish engulfing")
        if p["close"] > p["open"] and c["close"] < c["open"] and c["open"] > p["close"] and c["close"] < p["open"]:
            bias = "bearish"
            reasons.append("bearish engulfing")
        if c["lower_wick"] > c["body"] * 2 and c["close"] > c["open"]:
            bias = "bullish"
            reasons.append("bullish rejection wick")
        if c["upper_wick"] > c["body"] * 2 and c["close"] < c["open"]:
            bias = "bearish"
            reasons.append("bearish rejection wick")
        if body_ratio > 0.65:
            reasons.append("strong momentum candle")
        return bias, reasons

    def liquidity_signal(self, lookback: int = 30) -> tuple[str, list[str]]:
        c = self.latest()
        prev = self.df.iloc[-lookback - 1:-1]
        hi = prev["high"].max()
        lo = prev["low"].min()
        reasons = []
        if c["low"] < lo and c["close"] > lo:
            reasons.append("swept sell-side liquidity below recent low")
            return "bullish", reasons
        if c["high"] > hi and c["close"] < hi:
            reasons.append("swept buy-side liquidity above recent high")
            return "bearish", reasons
        return "neutral", reasons

    def structure_signal(self, lookback: int = 80) -> tuple[str, list[str]]:
        df = self.df.tail(lookback)
        mid = len(df) // 2
        old_high = df.iloc[:mid]["high"].max()
        old_low = df.iloc[:mid]["low"].min()
        new_high = df.iloc[mid:]["high"].max()
        new_low = df.iloc[mid:]["low"].min()
        reasons = []
        if new_high > old_high and new_low > old_low:
            reasons.append("higher highs and higher lows")
            return "bullish", reasons
        if new_high < old_high and new_low < old_low:
            reasons.append("lower highs and lower lows")
            return "bearish", reasons
        return "mixed", reasons

    def pro_scalper_votes(self) -> dict:
        votes = {}
        trend = self.trend_bias()
        candle, candle_reasons = self.candle_signal()
        liquidity, liquidity_reasons = self.liquidity_signal()
        structure, structure_reasons = self.structure_signal()
        df = self.add_indicators()
        c = df.iloc[-1]
        atr = self.atr()

        def vote(name: str, direction: str, score: int, reasons: list[str]):
            votes[name] = {"direction": direction, "score": score, "reasons": reasons}

        # Strategy 1: liquidity sweep + rejection
        if liquidity == "bullish" and candle == "bullish":
            vote("liquidity_reversal", "BUY", 88, liquidity_reasons + candle_reasons)
        elif liquidity == "bearish" and candle == "bearish":
            vote("liquidity_reversal", "SELL", 88, liquidity_reasons + candle_reasons)
        else:
            vote("liquidity_reversal", "WAIT", 40, ["no clean sweep and rejection"])

        # Strategy 2: EMA scalper continuation
        if trend == "bullish" and c["close"] > c["vwap"]:
            vote("ema_vwap_scalper", "BUY", 75, ["EMA trend bullish", "price above VWAP"])
        elif trend == "bearish" and c["close"] < c["vwap"]:
            vote("ema_vwap_scalper", "SELL", 75, ["EMA trend bearish", "price below VWAP"])
        else:
            vote("ema_vwap_scalper", "WAIT", 45, ["EMA/VWAP not aligned"])

        # Strategy 3: breakout impulse
        recent = self.df.iloc[-21:-1]
        high = recent["high"].max()
        low = recent["low"].min()
        body = abs(c["close"] - c["open"])
        if c["close"] > high and body > atr * 0.45:
            vote("breakout_impulse", "BUY", 78, ["breakout above recent high", "impulse candle"])
        elif c["close"] < low and body > atr * 0.45:
            vote("breakout_impulse", "SELL", 78, ["breakout below recent low", "impulse candle"])
        else:
            vote("breakout_impulse", "WAIT", 42, ["no clean impulse breakout"])

        # Strategy 4: structure confirmation
        if structure == "bullish" and trend in {"bullish", "mixed"}:
            vote("market_structure", "BUY", 68, structure_reasons)
        elif structure == "bearish" and trend in {"bearish", "mixed"}:
            vote("market_structure", "SELL", 68, structure_reasons)
        else:
            vote("market_structure", "WAIT", 43, structure_reasons or ["structure not clean"])

        return votes

    def news_risk(self) -> tuple[str, int]:
        # Placeholder for free economic-calendar integration later.
        # Keep penalty at 0 until a real API/calendar is connected.
        return "No live news calendar connected yet", 0

    def spread_risk(self) -> tuple[str, int]:
        # Placeholder until broker spread is connected. Yahoo/free data has no real spread.
        return "No broker spread feed connected yet", 0

    def combine_votes(self) -> tuple[Decision, int, list[str], dict]:
        votes = self.pro_scalper_votes()
        buy = sum(v["score"] for v in votes.values() if v["direction"] == "BUY")
        sell = sum(v["score"] for v in votes.values() if v["direction"] == "SELL")
        wait = sum(v["score"] for v in votes.values() if v["direction"] == "WAIT")
        total_possible = max(len(votes) * 100, 1)

        reasons = []
        for name, v in votes.items():
            if v["direction"] != "WAIT":
                reasons.append(f"{name}: " + "; ".join(v["reasons"][:2]))

        news_warning, news_penalty = self.news_risk()
        spread_warning, spread_penalty = self.spread_risk()
        penalty = news_penalty + spread_penalty

        if buy > sell and buy >= 150:
            confidence = int(min(95, max(55, (buy / total_possible) * 100 + 20 - penalty)))
            return "BUY", confidence, reasons, votes
        if sell > buy and sell >= 150:
            confidence = int(min(95, max(55, (sell / total_possible) * 100 + 20 - penalty)))
            return "SELL", confidence, reasons, votes
        confidence = int(max(25, min(64, max(buy, sell, wait) / total_possible * 100 + 15)))
        return "WAIT", confidence, ["strategies are not aligned enough"], votes

    def levels(self, decision: Decision) -> tuple[Optional[float], Optional[float], Optional[float], Optional[float], Optional[float], Optional[float]]:
        if decision == "WAIT":
            return None, None, None, None, None, None
        price = float(self.latest()["close"])
        atr = self.atr()
        recent = self.df.tail(40)
        if decision == "BUY":
            swing_low = float(recent["low"].min())
            sl = min(price - atr * 0.9, swing_low - atr * 0.15)
            risk = price - sl
            tp1, tp2, tp3 = price + risk * 2, price + risk * 3, price + risk * 4
        else:
            swing_high = float(recent["high"].max())
            sl = max(price + atr * 0.9, swing_high + atr * 0.15)
            risk = sl - price
            tp1, tp2, tp3 = price - risk * 2, price - risk * 3, price - risk * 4
        rr = abs(tp1 - price) / max(abs(price - sl), 0.000001)
        return tuple(self.round_price(x) for x in [price, sl, tp1, tp2, tp3]) + (round(rr, 2),)

    def analyze(self) -> ProSignal:
        decision, confidence, reasons, votes = self.combine_votes()
        entry, sl, tp1, tp2, tp3, rr = self.levels(decision)
        spread_warning, _ = self.spread_risk()
        news_warning, _ = self.news_risk()
        risk = "LOW" if confidence >= 82 else "MEDIUM" if confidence >= 68 else "HIGH"
        invalidation = "No trade; wait for strategy alignment."
        if decision == "BUY" and sl is not None:
            invalidation = f"Invalid if price closes below {sl}."
        elif decision == "SELL" and sl is not None:
            invalidation = f"Invalid if price closes above {sl}."
        return ProSignal(
            market=self.market,
            timeframe=self.timeframe,
            decision=decision,
            entry=entry,
            stop_loss=sl,
            tp1=tp1,
            tp2=tp2,
            tp3=tp3,
            confidence=confidence,
            risk=risk,
            rr_to_tp1=rr,
            spread_warning=spread_warning,
            news_warning=news_warning,
            reasons=reasons,
            strategy_votes=votes,
            invalidation=invalidation,
        )
