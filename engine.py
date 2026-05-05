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
        self.df["avg_volume"] = self.df["volume"].rolling(20).mean()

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

        strong_buy = (
            c["close"] > c["ema200"]
            and c["ema9"] > c["ema21"] > c["ema50"]
            and c["close"] > c["vwap"]
        )

        strong_sell = (
            c["close"] < c["ema200"]
            and c["ema9"] < c["ema21"] < c["ema50"]
            and c["close"] < c["vwap"]
        )

        if strong_buy:
            return "BUY", 32, "strong bullish trend: EMA stack + VWAP"

        if strong_sell:
            return "SELL", 32, "strong bearish trend: EMA stack + VWAP"

        return "WAIT", 0, "trend not strong enough"

    def vwap_filter(self):
        c = self.latest()

        if c["close"] > c["vwap"] and c["ema9"] > c["ema21"]:
            return "BUY", 14, "price above VWAP with bullish momentum"

        if c["close"] < c["vwap"] and c["ema9"] < c["ema21"]:
            return "SELL", 14, "price below VWAP with bearish momentum"

        return "WAIT", 0, "VWAP momentum not aligned"

    def liquidity_sweep_filter(self):
        if len(self.df) < 40:
            return "WAIT", 0, "not enough sweep data"

        c = self.latest()
        recent = self.df.iloc[-31:-1]

        recent_high = recent["high"].max()
        recent_low = recent["low"].min()

        swept_low = c["low"] < recent_low and c["close"] > recent_low and c["close"] > c["open"]
        swept_high = c["high"] > recent_high and c["close"] < recent_high and c["close"] < c["open"]

        if swept_low:
            return "BUY", 26, "liquidity sweep below support with bullish reclaim"

        if swept_high:
            return "SELL", 26, "liquidity sweep above resistance with bearish rejection"

        return "WAIT", 0, "no clean liquidity sweep"

    def support_resistance_filter(self):
        if len(self.df) < 60:
            return "WAIT", 0, "not enough support/resistance data"

        c = self.latest()
        recent = self.df.iloc[-60:-1]

        resistance = recent["high"].max()
        support = recent["low"].min()
        atr = self.atr()

        near_support = abs(c["close"] - support) <= atr * 0.7
        near_resistance = abs(c["close"] - resistance) <= atr * 0.7

        if near_support and c["close"] > c["open"] and c["close"] > c["vwap"]:
            return "BUY", 16, "support reaction with VWAP reclaim"

        if near_resistance and c["close"] < c["open"] and c["close"] < c["vwap"]:
            return "SELL", 16, "resistance rejection with VWAP loss"

        return "WAIT", 0, "no strong support/resistance reaction"

    def candle_confirmation(self):
        c = self.latest()

        body = abs(c["close"] - c["open"])
        candle_range = c["high"] - c["low"]

        if candle_range == 0:
            return "WAIT", 0, "invalid candle"

        body_ratio = body / candle_range
        upper_wick = c["high"] - max(c["open"], c["close"])
        lower_wick = min(c["open"], c["close"]) - c["low"]

        if body_ratio < 0.55:
            return "WAIT", 0, "candle body too weak"

        if c["close"] > c["open"] and upper_wick <= body * 1.4:
            return "BUY", 16, "strong bullish candle confirmation"

        if c["close"] < c["open"] and lower_wick <= body * 1.4:
            return "SELL", 16, "strong bearish candle confirmation"

        return "WAIT", 0, "wick risk candle"

    def rsi_filter(self):
        c = self.latest()
        rsi = c["rsi"]

        if pd.isna(rsi):
            return "WAIT", 0, "RSI unavailable"

        if 48 <= rsi <= 66:
            return "BUY", 10, "RSI bullish but not overbought"

        if 34 <= rsi <= 52:
            return "SELL", 10, "RSI bearish but not oversold"

        return "WAIT", 0, "RSI outside high-probability zone"

    def volatility_filter(self):
        c = self.latest()
        atr = self.atr()

        if atr < float(c["close"]) * 0.00030:
            return False, "volatility too low"

        if not pd.isna(c["avg_range"]) and c["range"] < c["avg_range"] * 0.55:
            return False, "current candle too small"

        return True, "volatility acceptable"

    def fakeout_filter(self, decision):
        c = self.latest()

        body = abs(c["close"] - c["open"])
        upper_wick = c["high"] - max(c["open"], c["close"])
        lower_wick = min(c["open"], c["close"]) - c["low"]

        if body == 0:
            return False, "doji candle risk"

        if decision == "BUY" and upper_wick > body * 1.8:
            return False, "upper wick too large for BUY"

        if decision == "SELL" and lower_wick > body * 1.8:
            return False, "lower wick too large for SELL"

        return True, "fakeout filter passed"

    def levels(self, decision):
        c = self.latest()
        price = float(c["close"])
        atr = self.atr()

        if decision == "BUY":
            sl = price - atr * 1.15
            tp1 = price + atr * 1.6
            tp2 = price + atr * 2.5
            tp3 = price + atr * 3.4
            return price, sl, tp1, tp2, tp3

        if decision == "SELL":
            sl = price + atr * 1.15
            tp1 = price - atr * 1.6
            tp2 = price - atr * 2.5
            tp3 = price - atr * 3.4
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

            votes[name] = {
                "direction": direction,
                "score": score,
                "reasons": [reason],
            }

            if direction == "BUY":
                buy_score += score
                buy_count += 1

            if direction == "SELL":
                sell_score += score
                sell_count += 1

        decision = "WAIT"
        confidence = 50
        signal_quality = "NO SIGNAL"
        reasons = []

        # HIGH ACCURACY RULE:
        # Need at least 4 aligned filters and strong score separation.
        if buy_count >= 4 and buy_score >= 72 and buy_score > sell_score + 22:
            decision = "BUY"
            confidence = min(94, buy_score + 5)

        elif sell_count >= 4 and sell_score >= 72 and sell_score > buy_score + 22:
            decision = "SELL"
            confidence = min(94, sell_score + 5)

        if decision in ["BUY", "SELL"]:
            vol_ok, vol_reason = self.volatility_filter()
            fake_ok, fake_reason = self.fakeout_filter(decision)

            reasons = [
                r
                for v in votes.values()
                if v["direction"] == decision
                for r in v["reasons"]
            ]

            reasons.extend([vol_reason, fake_reason])

            if not vol_ok or not fake_ok:
                decision = "WAIT"
                confidence = 50
                signal_quality = "NO SIGNAL"
                reasons.append("signal rejected by high-accuracy safety filters")

        if decision in ["BUY", "SELL"]:
            if confidence >= 84:
                signal_quality = "STRONG BUY" if decision == "BUY" else "STRONG SELL"
            else:
                decision = "WAIT"
                confidence = 50
                signal_quality = "NO SIGNAL"
                reasons.append("signal rejected: confidence below high-accuracy threshold")

        if not reasons:
            reasons = ["no high-accuracy setup right now"]

        entry, sl, tp1, tp2, tp3 = self.levels(decision)

        rr = None
        if decision in ["BUY", "SELL"] and entry and sl and tp1:
            risk_amount = abs(entry - sl)
            reward = abs(tp1 - entry)
            rr = round(reward / risk_amount, 2) if risk_amount > 0 else None

        risk_level = "LOW" if confidence >= 84 else "HIGH"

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
            risk=risk_level,
            rr_to_tp1=rr,
            spread_warning="No broker spread feed connected yet",
            news_warning="No live news calendar connected yet",
            reasons=reasons,
            strategy_votes=votes,
            invalidation=(
                f"Invalid if price hits stop loss at {sl}"
                if decision in ["BUY", "SELL"]
                else "No trade. Wait for high-accuracy alignment."
            ),
        )