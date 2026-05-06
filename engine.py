from dataclasses import dataclass
import pandas as pd


@dataclass
class Signal:
    market: str
    timeframe: str
    decision: str
    signal_quality: str
    entry: float | None
    stop_loss: float | None
    tp1: float | None
    tp2: float | None
    tp3: float | None
    confidence: int
    risk: str
    rr_to_tp1: float | None
    spread_warning: str
    news_warning: str
    reasons: list
    strategy_votes: dict
    invalidation: str


class EasyPipsEngine:
    def __init__(self, market: str, df: pd.DataFrame, timeframe: str = "5m"):
        self.market = market
        self.df = df.copy()
        self.timeframe = timeframe
        self.prepare()

    def prepare(self):
        if isinstance(self.df.columns, pd.MultiIndex):
            self.df.columns = [c[0] for c in self.df.columns]

        self.df.columns = [str(c).lower() for c in self.df.columns]
        self.df = self.df.dropna()

        if "volume" not in self.df.columns:
            self.df["volume"] = 1

        self.df["ema9"] = self.df["close"].ewm(span=9, adjust=False).mean()
        self.df["ema21"] = self.df["close"].ewm(span=21, adjust=False).mean()
        self.df["ema50"] = self.df["close"].ewm(span=50, adjust=False).mean()
        self.df["ema200"] = self.df["close"].ewm(span=200, adjust=False).mean()

        typical = (self.df["high"] + self.df["low"] + self.df["close"]) / 3
        volume = self.df["volume"].replace(0, 1)
        self.df["vwap"] = (typical * volume).cumsum() / volume.cumsum()

        delta = self.df["close"].diff()
        gain = delta.clip(lower=0).rolling(14).mean()
        loss = (-delta.clip(upper=0)).rolling(14).mean()
        rs = gain / loss.replace(0, 1)
        self.df["rsi"] = 100 - (100 / (1 + rs))

        self.df["range"] = self.df["high"] - self.df["low"]
        self.df["avg_range"] = self.df["range"].rolling(20).mean()

    def latest(self):
        return self.df.iloc[-1]

    def atr(self, period: int = 14):
        df = self.df.copy()
        df["prev_close"] = df["close"].shift(1)

        df["tr"] = df.apply(
            lambda x: max(
                x["high"] - x["low"],
                abs(x["high"] - x["prev_close"]) if pd.notna(x["prev_close"]) else 0,
                abs(x["low"] - x["prev_close"]) if pd.notna(x["prev_close"]) else 0,
            ),
            axis=1,
        )

        value = df["tr"].rolling(period).mean().iloc[-1]

        if pd.isna(value) or value == 0:
            value = float(df["high"].iloc[-1] - df["low"].iloc[-1])

        if value == 0:
            value = float(df["close"].iloc[-1]) * 0.001

        return float(value)

    def trend_filter(self):
        c = self.latest()

        buy = c["close"] > c["ema50"] and c["ema9"] > c["ema21"]
        sell = c["close"] < c["ema50"] and c["ema9"] < c["ema21"]

        if buy:
            return "BUY", 28, "bullish EMA trend"

        if sell:
            return "SELL", 28, "bearish EMA trend"

        return "WAIT", 0, "trend not clean"

    def vwap_filter(self):
        c = self.latest()

        if c["close"] > c["vwap"]:
            return "BUY", 14, "price above VWAP"

        if c["close"] < c["vwap"]:
            return "SELL", 14, "price below VWAP"

        return "WAIT", 0, "VWAP neutral"

    def liquidity_sweep_filter(self):
        if len(self.df) < 35:
            return "WAIT", 0, "not enough liquidity data"

        c = self.latest()
        recent = self.df.iloc[-31:-1]

        recent_high = recent["high"].max()
        recent_low = recent["low"].min()

        if c["low"] < recent_low and c["close"] > recent_low and c["close"] > c["open"]:
            return "BUY", 22, "liquidity sweep low and reclaim"

        if c["high"] > recent_high and c["close"] < recent_high and c["close"] < c["open"]:
            return "SELL", 22, "liquidity sweep high and rejection"

        return "WAIT", 0, "no liquidity sweep"

    def support_resistance_filter(self):
        if len(self.df) < 50:
            return "WAIT", 0, "not enough support resistance data"

        c = self.latest()
        recent = self.df.iloc[-50:-1]
        support = recent["low"].min()
        resistance = recent["high"].max()
        atr = self.atr()

        near_support = abs(c["close"] - support) <= atr * 0.8
        near_resistance = abs(c["close"] - resistance) <= atr * 0.8

        if near_support and c["close"] > c["open"]:
            return "BUY", 15, "support reaction"

        if near_resistance and c["close"] < c["open"]:
            return "SELL", 15, "resistance rejection"

        return "WAIT", 0, "no strong support resistance reaction"

    def candle_confirmation(self):
        c = self.latest()

        body = abs(c["close"] - c["open"])
        candle_range = c["high"] - c["low"]

        if candle_range == 0:
            return "WAIT", 0, "invalid candle"

        body_ratio = body / candle_range

        if body_ratio < 0.42:
            return "WAIT", 0, "weak candle body"

        if c["close"] > c["open"]:
            return "BUY", 15, "bullish confirmation candle"

        if c["close"] < c["open"]:
            return "SELL", 15, "bearish confirmation candle"

        return "WAIT", 0, "neutral candle"

    def rsi_filter(self):
        c = self.latest()
        rsi = c["rsi"]

        if pd.isna(rsi):
            return "WAIT", 0, "RSI unavailable"

        if 45 <= rsi <= 68:
            return "BUY", 9, "RSI supports BUY"

        if 32 <= rsi <= 55:
            return "SELL", 9, "RSI supports SELL"

        return "WAIT", 0, "RSI not ideal"

    def volatility_filter(self):
        c = self.latest()
        atr = self.atr()

        if atr < float(c["close"]) * 0.0002:
            return False, "volatility too low"

        if not pd.isna(c["avg_range"]) and c["range"] < c["avg_range"] * 0.45:
            return False, "current candle too small"

        return True, "volatility acceptable"

    def levels(self, decision):
        c = self.latest()
        price = float(c["close"])
        atr = self.atr()

        if decision == "BUY":
            sl = price - atr * 1.15
            tp1 = price + atr * 1.20
            tp2 = price + atr * 2.00
            tp3 = price + atr * 3.00
            return price, sl, tp1, tp2, tp3

        if decision == "SELL":
            sl = price + atr * 1.15
            tp1 = price - atr * 1.20
            tp2 = price - atr * 2.00
            tp3 = price - atr * 3.00
            return price, sl, tp1, tp2, tp3

        return None, None, None, None, None

    def analyze(self):
        checks = {
            "trend": self.trend_filter(),
            "vwap": self.vwap_filter(),
            "liquidity_sweep": self.liquidity_sweep_filter(),
            "support_resistance": self.support_resistance_filter(),
            "candle": self.candle_confirmation(),
            "rsi": self.rsi_filter(),
        }

        votes = {}
        buy_score = 0
        sell_score = 0
        buy_count = 0
        sell_count = 0

        for name, result in checks.items():
            direction, score, reason = result
            votes[name] = {"direction": direction, "score": score, "reasons": [reason]}

            if direction == "BUY":
                buy_score += score
                buy_count += 1

            if direction == "SELL":
                sell_score += score
                sell_count += 1

        decision = "WAIT"
        confidence = 50
        reasons = []

        if buy_count >= 3 and buy_score >= 58 and buy_score > sell_score + 10:
            decision = "BUY"
            confidence = min(92, buy_score + 10)

        elif sell_count >= 3 and sell_score >= 58 and sell_score > buy_score + 10:
            decision = "SELL"
            confidence = min(92, sell_score + 10)

        if decision in ["BUY", "SELL"]:
            vol_ok, vol_reason = self.volatility_filter()
            reasons = [
                r
                for v in votes.values()
                if v["direction"] == decision
                for r in v["reasons"]
            ]
            reasons.append(vol_reason)

            if not vol_ok:
                decision = "WAIT"
                confidence = 50
                reasons.append("rejected by volatility filter")

        if not reasons:
            reasons = ["no clean setup right now"]

        entry, sl, tp1, tp2, tp3 = self.levels(decision)

        rr = None
        if decision in ["BUY", "SELL"] and entry and sl and tp1:
            risk_amount = abs(entry - sl)
            reward = abs(tp1 - entry)
            rr = round(reward / risk_amount, 2) if risk_amount > 0 else None

        signal_quality = "NO SIGNAL"
        if decision == "BUY":
            signal_quality = "STRONG BUY" if confidence >= 75 else "BUY"
        elif decision == "SELL":
            signal_quality = "STRONG SELL" if confidence >= 75 else "SELL"

        return Signal(
            market=self.market,
            timeframe=self.timeframe,
            decision=decision,
            signal_quality=signal_quality,
            entry=entry,
            stop_loss=sl,
            tp1=tp1,
            tp2=tp2,
            tp3=tp3,
            confidence=confidence,
            risk="LOW" if confidence >= 75 else "MEDIUM",
            rr_to_tp1=rr,
            spread_warning="No broker spread feed connected yet",
            news_warning="No live news calendar connected yet",
            reasons=reasons,
            strategy_votes=votes,
            invalidation=(
                f"Invalid if price hits stop loss at {sl}"
                if decision in ["BUY", "SELL"]
                else "No trade. Wait for confirmation."
            ),
        )