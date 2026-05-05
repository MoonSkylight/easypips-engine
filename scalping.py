from dataclasses import asdict, dataclass
from typing import Literal, Optional

import pandas as pd

ScalpDecision = Literal["BUY", "SELL", "WAIT"]


@dataclass
class ScalpSignal:
    market: str
    timeframe: str
    decision: ScalpDecision
    entry: Optional[float]
    stop_loss: Optional[float]
    tp1: Optional[float]
    tp2: Optional[float]
    confidence: int
    risk: str
    reason: str
    invalidation: str

    def to_dict(self) -> dict:
        return asdict(self)


class ScalpingStrategy:
    """
    EasyPips Scalping Strategy v1.

    This module is designed for 1m, 5m, and 15m scalping.
    It combines:
    - fast EMA direction
    - VWAP-style mean filter
    - liquidity sweep detection
    - rejection candle confirmation
    - ATR-based stop loss and targets

    It is rule-based first so it can be backtested before AI weighting is added.
    """

    def __init__(self, market: str, df: pd.DataFrame, timeframe: str = "5m"):
        self.market = market.upper()
        self.timeframe = timeframe
        self.df = self._prepare_data(df)

    def _prepare_data(self, df: pd.DataFrame) -> pd.DataFrame:
        data = df.copy()
        data.columns = [str(c).lower().strip() for c in data.columns]
        required = {"open", "high", "low", "close"}
        missing = required - set(data.columns)
        if missing:
            raise ValueError(f"Missing required columns: {sorted(missing)}")
        if "volume" not in data.columns:
            data["volume"] = 0
        for col in ["open", "high", "low", "close", "volume"]:
            data[col] = pd.to_numeric(data[col], errors="coerce")
        data = data.dropna(subset=["open", "high", "low", "close"]).reset_index(drop=True)
        if len(data) < 80:
            raise ValueError("Need at least 80 candles for scalping analysis")
        return data

    def latest(self) -> pd.Series:
        return self.df.iloc[-1]

    def atr(self, period: int = 14) -> float:
        data = self.df.copy()
        data["prev_close"] = data["close"].shift(1)
        tr1 = data["high"] - data["low"]
        tr2 = (data["high"] - data["prev_close"]).abs()
        tr3 = (data["low"] - data["prev_close"]).abs()
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
        value = tr.rolling(period).mean().iloc[-1]
        return float(value) if pd.notna(value) and value > 0 else float(tr.mean())

    def round_price(self, value: Optional[float]) -> Optional[float]:
        if value is None:
            return None
        if self.market in {"EURUSD", "AUDUSD"}:
            return round(value, 5)
        if self.market == "GBPJPY":
            return round(value, 3)
        return round(value, 2)

    def ema_bias(self) -> str:
        close = self.df["close"]
        ema9 = close.ewm(span=9, adjust=False).mean().iloc[-1]
        ema21 = close.ewm(span=21, adjust=False).mean().iloc[-1]
        ema50 = close.ewm(span=50, adjust=False).mean().iloc[-1]
        price = close.iloc[-1]
        if price > ema9 > ema21 > ema50:
            return "bullish"
        if price < ema9 < ema21 < ema50:
            return "bearish"
        return "mixed"

    def rolling_vwap(self, lookback: int = 50) -> float:
        recent = self.df.tail(lookback)
        vol = recent["volume"].replace(0, 1)
        typical = (recent["high"] + recent["low"] + recent["close"]) / 3
        return float((typical * vol).sum() / vol.sum())

    def vwap_bias(self) -> str:
        price = float(self.latest()["close"])
        vwap = self.rolling_vwap()
        if price > vwap:
            return "bullish"
        if price < vwap:
            return "bearish"
        return "neutral"

    def liquidity_sweep(self, lookback: int = 20) -> str:
        c = self.latest()
        prev = self.df.iloc[-lookback - 1:-1]
        recent_high = prev["high"].max()
        recent_low = prev["low"].min()
        if c["high"] > recent_high and c["close"] < recent_high:
            return "swept_high_rejected"
        if c["low"] < recent_low and c["close"] > recent_low:
            return "swept_low_rejected"
        return "none"

    def rejection_candle(self) -> str:
        c = self.latest()
        body = abs(c["close"] - c["open"])
        body = body if body > 0 else 0.000001
        upper = c["high"] - max(c["open"], c["close"])
        lower = min(c["open"], c["close"]) - c["low"]
        if lower >= body * 1.5 and c["close"] > c["open"]:
            return "bullish_rejection"
        if upper >= body * 1.5 and c["close"] < c["open"]:
            return "bearish_rejection"
        return "none"

    def impulse_confirmation(self, lookback: int = 3) -> str:
        recent = self.df.tail(lookback)
        move = recent["close"].iloc[-1] - recent["open"].iloc[0]
        avg_range = (self.df.tail(20)["high"] - self.df.tail(20)["low"]).mean()
        if avg_range <= 0:
            return "neutral"
        if move > avg_range * 0.8:
            return "bullish"
        if move < -avg_range * 0.8:
            return "bearish"
        return "neutral"

    def score(self) -> tuple[int, int, list[str], list[str]]:
        buy = 0
        sell = 0
        buy_reasons: list[str] = []
        sell_reasons: list[str] = []

        ema = self.ema_bias()
        vwap = self.vwap_bias()
        sweep = self.liquidity_sweep()
        rejection = self.rejection_candle()
        impulse = self.impulse_confirmation()

        if ema == "bullish":
            buy += 25
            buy_reasons.append("fast EMAs aligned bullish")
        if ema == "bearish":
            sell += 25
            sell_reasons.append("fast EMAs aligned bearish")

        if vwap == "bullish":
            buy += 15
            buy_reasons.append("price above rolling VWAP")
        if vwap == "bearish":
            sell += 15
            sell_reasons.append("price below rolling VWAP")

        if sweep == "swept_low_rejected":
            buy += 25
            buy_reasons.append("low liquidity swept and rejected")
        if sweep == "swept_high_rejected":
            sell += 25
            sell_reasons.append("high liquidity swept and rejected")

        if rejection == "bullish_rejection":
            buy += 15
            buy_reasons.append("bullish rejection candle")
        if rejection == "bearish_rejection":
            sell += 15
            sell_reasons.append("bearish rejection candle")

        if impulse == "bullish":
            buy += 20
            buy_reasons.append("bullish impulse confirmation")
        if impulse == "bearish":
            sell += 20
            sell_reasons.append("bearish impulse confirmation")

        return buy, sell, buy_reasons, sell_reasons

    def levels(self, decision: ScalpDecision):
        price = float(self.latest()["close"])
        atr = self.atr()
        if decision == "BUY":
            sl = price - atr * 0.8
            tp1 = price + atr * 1.2
            tp2 = price + atr * 2.0
            return tuple(self.round_price(x) for x in [price, sl, tp1, tp2])
        if decision == "SELL":
            sl = price + atr * 0.8
            tp1 = price - atr * 1.2
            tp2 = price - atr * 2.0
            return tuple(self.round_price(x) for x in [price, sl, tp1, tp2])
        return None, None, None, None

    def analyze(self) -> ScalpSignal:
        buy, sell, buy_reasons, sell_reasons = self.score()
        if buy >= 70 and buy > sell:
            decision: ScalpDecision = "BUY"
            confidence = min(buy, 100)
            reasons = buy_reasons
        elif sell >= 70 and sell > buy:
            decision = "SELL"
            confidence = min(sell, 100)
            reasons = sell_reasons
        else:
            decision = "WAIT"
            confidence = max(buy, sell)
            reasons = ["scalp setup not clean enough"]

        entry, sl, tp1, tp2 = self.levels(decision)
        risk = "LOW" if confidence >= 85 else "MEDIUM" if confidence >= 70 else "HIGH"
        if decision == "BUY" and sl is not None:
            invalidation = f"Scalp invalid if price closes below {sl}"
        elif decision == "SELL" and sl is not None:
            invalidation = f"Scalp invalid if price closes above {sl}"
        else:
            invalidation = "Wait for EMA/VWAP alignment plus liquidity rejection"

        return ScalpSignal(
            market=self.market,
            timeframe=self.timeframe,
            decision=decision,
            entry=entry,
            stop_loss=sl,
            tp1=tp1,
            tp2=tp2,
            confidence=int(confidence),
            risk=risk,
            reason=", ".join(reasons),
            invalidation=invalidation,
        )
