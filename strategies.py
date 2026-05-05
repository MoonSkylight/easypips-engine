from dataclasses import dataclass, asdict
from typing import Literal, Optional, Dict, List, Type

import pandas as pd

Decision = Literal["BUY", "SELL", "WAIT"]


@dataclass
class StrategySignal:
    strategy: str
    market: str
    decision: Decision
    entry: Optional[float]
    stop_loss: Optional[float]
    tp1: Optional[float]
    tp2: Optional[float]
    tp3: Optional[float]
    confidence: int
    risk: str
    reason: str

    def to_dict(self) -> dict:
        return asdict(self)


class BaseStrategy:
    name = "base"

    def __init__(self, market: str, df: pd.DataFrame, timeframe: str = "5m"):
        self.market = market.upper()
        self.timeframe = timeframe
        self.df = self._clean(df)

    def _clean(self, df: pd.DataFrame) -> pd.DataFrame:
        out = df.copy()

        if isinstance(out.columns, pd.MultiIndex):
            out.columns = [str(c[0]).lower().strip() for c in out.columns]
        else:
            out.columns = [str(c).lower().strip() for c in out.columns]

        rename_map = {
            "datetime": "time",
            "date": "time",
        }
        out = out.rename(columns=rename_map)

        required = ["open", "high", "low", "close"]
        missing = [c for c in required if c not in out.columns]
        if missing:
            raise ValueError(f"Missing columns: {missing}")

        if "volume" not in out.columns:
            out["volume"] = 0

        out = out.dropna(subset=required).reset_index(drop=True)

        if len(out) < 20:
            raise ValueError("Not enough candles to analyze strategy.")

        return out

    def latest(self) -> pd.Series:
        return self.df.iloc[-1]

    def previous(self) -> pd.Series:
        return self.df.iloc[-2]

    def atr(self, period: int = 14) -> float:
        df = self.df.copy()
        df["prev_close"] = df["close"].shift(1)
        df["tr"] = df.apply(
            lambda r: max(
                r["high"] - r["low"],
                abs(r["high"] - r["prev_close"]) if pd.notna(r["prev_close"]) else 0,
                abs(r["low"] - r["prev_close"]) if pd.notna(r["prev_close"]) else 0,
            ),
            axis=1,
        )
        value = df["tr"].rolling(period).mean().iloc[-1]

        if pd.isna(value) or value <= 0:
            recent_high = df["high"].tail(period).max()
            recent_low = df["low"].tail(period).min()
            value = (recent_high - recent_low) / max(period, 1)

        return float(max(value, 0.00001))

    def ema(self, period: int) -> pd.Series:
        return self.df["close"].ewm(span=period, adjust=False).mean()

    def vwap(self) -> pd.Series:
        typical = (self.df["high"] + self.df["low"] + self.df["close"]) / 3
        vol = self.df["volume"].replace(0, 1)
        return (typical * vol).cumsum() / vol.cumsum()

    def trend(self) -> str:
        ema20 = self.ema(20).iloc[-1]
        ema50 = self.ema(50).iloc[-1]
        price = self.latest()["close"]

        if price > ema20 > ema50:
            return "bullish"
        if price < ema20 < ema50:
            return "bearish"
        return "sideways"

    def wick_rejection(self) -> str:
        c = self.latest()
        body = max(abs(c["close"] - c["open"]), 0.00001)
        upper = c["high"] - max(c["open"], c["close"])
        lower = min(c["open"], c["close"]) - c["low"]

        if lower >= body * 2:
            return "bullish"
        if upper >= body * 2:
            return "bearish"
        return "none"

    def liquidity_sweep(self, lookback: int = 20) -> str:
        if len(self.df) < lookback + 2:
            return "none"

        c = self.latest()
        prev = self.df.iloc[-lookback - 1 : -1]

        high = prev["high"].max()
        low = prev["low"].min()

        if c["high"] > high and c["close"] < high:
            return "sweep_high_reversal"
        if c["low"] < low and c["close"] > low:
            return "sweep_low_reversal"
        return "none"

    def support_resistance(self, lookback: int = 50) -> tuple[float, float]:
        prev = self.df.tail(min(lookback, len(self.df)))
        return float(prev["low"].min()), float(prev["high"].max())

    def levels(
        self,
        decision: Decision,
        rr1: float = 1.5,
        rr2: float = 2.5,
        rr3: float = 3.5,
    ) -> tuple[Optional[float], Optional[float], Optional[float], Optional[float], Optional[float]]:
        if decision == "WAIT":
            return None, None, None, None, None

        price = float(self.latest()["close"])
        atr = self.atr()

        if decision == "BUY":
            sl = price - atr
            risk = price - sl
            return (
                price,
                sl,
                price + risk * rr1,
                price + risk * rr2,
                price + risk * rr3,
            )

        sl = price + atr
        risk = sl - price
        return (
            price,
            sl,
            price - risk * rr1,
            price - risk * rr2,
            price - risk * rr3,
        )

    def build(self, decision: Decision, score: int, reasons: List[str]) -> StrategySignal:
        entry, sl, tp1, tp2, tp3 = self.levels(decision)
        confidence = max(0, min(int(score), 100))
        risk = "LOW" if confidence >= 80 else "MEDIUM" if confidence >= 65 else "HIGH"

        return StrategySignal(
            strategy=self.name,
            market=self.market,
            decision=decision,
            entry=entry,
            stop_loss=sl,
            tp1=tp1,
            tp2=tp2,
            tp3=tp3,
            confidence=confidence,
            risk=risk,
            reason=", ".join(reasons) if reasons else "No strong setup",
        )


class ICTSmartMoneyStrategy(BaseStrategy):
    name = "ict_smart_money_scalping"

    def analyze(self) -> StrategySignal:
        score_buy, score_sell = 0, 0
        buy, sell = [], []

        tr = self.trend()
        sweep = self.liquidity_sweep()
        wick = self.wick_rejection()
        price = self.latest()["close"]
        support, resistance = self.support_resistance()
        atr = self.atr()

        if tr == "bullish":
            score_buy += 20
            buy.append("higher timeframe bullish EMA alignment")
        if tr == "bearish":
            score_sell += 20
            sell.append("higher timeframe bearish EMA alignment")

        if sweep == "sweep_low_reversal":
            score_buy += 30
            buy.append("liquidity swept below recent lows and closed back above")
        if sweep == "sweep_high_reversal":
            score_sell += 30
            sell.append("liquidity swept above recent highs and closed back below")

        if wick == "bullish":
            score_buy += 15
            buy.append("bullish rejection wick")
        if wick == "bearish":
            score_sell += 15
            sell.append("bearish rejection wick")

        if abs(price - support) <= atr * 1.5:
            score_buy += 15
            buy.append("price near demand/support")
        if abs(price - resistance) <= atr * 1.5:
            score_sell += 15
            sell.append("price near supply/resistance")

        if score_buy >= 65 and score_buy > score_sell:
            return self.build("BUY", score_buy, buy)
        if score_sell >= 65 and score_sell > score_buy:
            return self.build("SELL", score_sell, sell)

        return self.build("WAIT", max(score_buy, score_sell), ["ICT/SMC confluence not strong enough"])


class PriceActionSmallAccountStrategy(BaseStrategy):
    name = "price_action_small_account_scalping"

    def analyze(self) -> StrategySignal:
        score_buy, score_sell = 0, 0
        buy, sell = [], []

        tr = self.trend()
        c = self.latest()
        vwap_now = self.vwap().iloc[-1]
        avg_vol = self.df["volume"].tail(30).mean()
        avg_vol = avg_vol if pd.notna(avg_vol) and avg_vol > 0 else 1
        strong_volume = c["volume"] >= avg_vol * 1.2

        support, resistance = self.support_resistance()
        buffer = self.atr() * 0.2

        if tr == "bullish":
            score_buy += 20
            buy.append("20 EMA above 50 EMA")
        if tr == "bearish":
            score_sell += 20
            sell.append("20 EMA below 50 EMA")

        if c["close"] > vwap_now:
            score_buy += 15
            buy.append("price above VWAP")
        if c["close"] < vwap_now:
            score_sell += 15
            sell.append("price below VWAP")

        if strong_volume:
            score_buy += 10
            score_sell += 10
            buy.append("volume expansion")
            sell.append("volume expansion")

        if c["close"] > resistance - buffer:
            score_buy += 20
            buy.append("breakout pressure near resistance")
        if c["close"] < support + buffer:
            score_sell += 20
            sell.append("breakdown pressure near support")

        if c["close"] > c["open"]:
            score_buy += 10
            buy.append("bullish candle close")
        if c["close"] < c["open"]:
            score_sell += 10
            sell.append("bearish candle close")

        if score_buy >= 65 and score_buy > score_sell:
            return self.build("BUY", score_buy, buy)
        if score_sell >= 65 and score_sell > score_buy:
            return self.build("SELL", score_sell, sell)

        return self.build("WAIT", max(score_buy, score_sell), ["price action setup not clean enough"])


class OpeningRangeBreakoutStrategy(BaseStrategy):
    name = "opening_range_breakout"

    def analyze(self) -> StrategySignal:
        if len(self.df) < 20:
            return self.build("WAIT", 0, ["not enough candles for ORB"])

        opening = self.df.iloc[:3]
        opening_high = opening["high"].max()
        opening_low = opening["low"].min()
        opening_range = opening_high - opening_low

        current = self.latest()["close"]
        atr = self.atr()
        tr = self.trend()

        score = 0
        reasons = []

        if opening_range <= atr * 2.5:
            score += 20
            reasons.append("opening range not too wide")

        if current > opening_high and tr == "bullish":
            score += 50
            reasons.append("bullish close above opening range with trend")
            return self.build("BUY", score, reasons)

        if current < opening_low and tr == "bearish":
            score += 50
            reasons.append("bearish close below opening range with trend")
            return self.build("SELL", score, reasons)

        return self.build("WAIT", score, ["no valid opening range breakout"])


class AlgoConfluenceStrategy(BaseStrategy):
    name = "algo_confluence_filter"

    def analyze(self) -> StrategySignal:
        score_buy, score_sell = 0, 0
        buy, sell = [], []

        tr = self.trend()
        sweep = self.liquidity_sweep()
        wick = self.wick_rejection()
        atr = self.atr()
        recent_range = self.df["high"].tail(20).max() - self.df["low"].tail(20).min()
        not_choppy = recent_range > atr * 4
        support, resistance = self.support_resistance()
        price = self.latest()["close"]

        if tr == "bullish":
            score_buy += 25
            buy.append("trend filter bullish")
        if tr == "bearish":
            score_sell += 25
            sell.append("trend filter bearish")

        if not_choppy:
            score_buy += 15
            score_sell += 15
            buy.append("market not choppy")
            sell.append("market not choppy")

        if sweep == "sweep_low_reversal" or wick == "bullish":
            score_buy += 25
            buy.append("smart-money bullish trigger")
        if sweep == "sweep_high_reversal" or wick == "bearish":
            score_sell += 25
            sell.append("smart-money bearish trigger")

        if abs(price - support) <= atr * 1.2:
            score_buy += 15
            buy.append("support/order-block confluence")
        if abs(price - resistance) <= atr * 1.2:
            score_sell += 15
            sell.append("resistance/order-block confluence")

        if score_buy >= 65 and score_buy > score_sell:
            return self.build("BUY", score_buy, buy)
        if score_sell >= 65 and score_sell > score_buy:
            return self.build("SELL", score_sell, sell)

        return self.build("WAIT", max(score_buy, score_sell), ["algo confluence not strong enough"])


STRATEGY_REGISTRY: Dict[str, Type[BaseStrategy]] = {
    "ict": ICTSmartMoneyStrategy,
    "price_action": PriceActionSmallAccountStrategy,
    "orb": OpeningRangeBreakoutStrategy,
    "algo": AlgoConfluenceStrategy,
}


def run_all_strategies(market: str, df: pd.DataFrame, timeframe: str = "5m") -> dict:
    signals: List[StrategySignal] = []

    for _, cls in STRATEGY_REGISTRY.items():
        try:
            signals.append(cls(market, df, timeframe).analyze())
        except Exception as exc:
            signals.append(
                StrategySignal(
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
            )

    buy_votes = sum(1 for s in signals if s.decision == "BUY")
    sell_votes = sum(1 for s in signals if s.decision == "SELL")
    wait_votes = sum(1 for s in signals if s.decision == "WAIT")

    active_scores = [s.confidence for s in signals if s.decision != "WAIT"]
    confidence = int(sum(active_scores) / len(active_scores)) if active_scores else 0

    if buy_votes >= 2 and buy_votes > sell_votes:
        final = "BUY"
    elif sell_votes >= 2 and sell_votes > buy_votes:
        final = "SELL"
    else:
        final = "WAIT"

    base = BaseStrategy(market, df, timeframe)
    entry, sl, tp1, tp2, tp3 = base.levels(final)

    risk = (
        "LOW" if confidence >= 80 and final != "WAIT"
        else "MEDIUM" if confidence >= 65 and final != "WAIT"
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
        "votes": {
            "BUY": buy_votes,
            "SELL": sell_votes,
            "WAIT": wait_votes,
        },
        "strategies": [s.to_dict() for s in signals],
        "disclaimer": "Educational AI analysis only. Not financial advice. Backtest before live trading.",
    }