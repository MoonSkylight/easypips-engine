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
    def __init__(self, market, df, timeframe="5m"):
        self.market = market
        self.df = df.copy()
        self.timeframe = timeframe
        self.prepare()

    def prepare(self):
        self.df.columns = [str(c).lower() for c in self.df.columns]
        self.df = self.df.dropna().copy()

        self.df["ema9"] = self.df["close"].ewm(span=9, adjust=False).mean()
        self.df["ema21"] = self.df["close"].ewm(span=21, adjust=False).mean()
        self.df["ema50"] = self.df["close"].ewm(span=50, adjust=False).mean()

        typical = (self.df["high"] + self.df["low"] + self.df["close"]) / 3
        vol = self.df["volume"].replace(0, 1)
        self.df["vwap"] = (typical * vol).cumsum() / vol.cumsum()

        delta = self.df["close"].diff()
        gain = delta.clip(lower=0).rolling(14).mean()
        loss = (-delta.clip(upper=0)).rolling(14).mean()
        rs = gain / loss.replace(0, 1)
        self.df["rsi"] = 100 - (100 / (1 + rs))

    def latest(self):
        return self.df.iloc[-1]

    def previous(self):
        return self.df.iloc[-2]

    def atr(self):
        tr = (self.df["high"] - self.df["low"]).rolling(14).mean().iloc[-1]
        if pd.isna(tr) or tr == 0:
            tr = float(self.df["high"].iloc[-1] - self.df["low"].iloc[-1])
        if tr == 0:
            tr = float(self.df["close"].iloc[-1]) * 0.001
        return float(tr)

    def trend(self):
        c = self.latest()
        if c["ema9"] > c["ema21"] > c["ema50"]:
            return {"direction": "BUY", "score": 30, "reasons": ["EMA trend bullish"]}
        if c["ema9"] < c["ema21"] < c["ema50"]:
            return {"direction": "SELL", "score": 30, "reasons": ["EMA trend bearish"]}
        return {"direction": "WAIT", "score": 0, "reasons": ["EMA trend unclear"]}

    def vwap_vote(self):
        c = self.latest()
        if c["close"] > c["vwap"]:
            return {"direction": "BUY", "score": 15, "reasons": ["Price above VWAP"]}
        if c["close"] < c["vwap"]:
            return {"direction": "SELL", "score": 15, "reasons": ["Price below VWAP"]}
        return {"direction": "WAIT", "score": 0, "reasons": ["Price near VWAP"]}

    def candle(self):
        c = self.latest()
        body = abs(c["close"] - c["open"])
        rng = c["high"] - c["low"]

        if rng == 0:
            return {"direction": "WAIT", "score": 0, "reasons": ["Zero candle range"]}

        if body / rng >= 0.45:
            if c["close"] > c["open"]:
                return {"direction": "BUY", "score": 18, "reasons": ["Bullish momentum candle"]}
            return {"direction": "SELL", "score": 18, "reasons": ["Bearish momentum candle"]}

        return {"direction": "WAIT", "score": 0, "reasons": ["Candle confirmation weak"]}

    def breakout(self):
        if len(self.df) < 12:
            return {"direction": "WAIT", "score": 0, "reasons": ["Not enough data for breakout"]}

        c = self.latest()
        p = self.previous()

        prior_high = float(self.df["high"].iloc[-11:-1].max())
        prior_low = float(self.df["low"].iloc[-11:-1].min())

        if c["close"] > prior_high and c["close"] > p["close"]:
            return {"direction": "BUY", "score": 20, "reasons": ["Breakout above recent high"]}

        if c["close"] < prior_low and c["close"] < p["close"]:
            return {"direction": "SELL", "score": 20, "reasons": ["Breakout below recent low"]}

        return {"direction": "WAIT", "score": 0, "reasons": ["No breakout confirmation"]}

    def rsi_vote(self):
        r = float(self.latest()["rsi"])
        if 45 <= r <= 68:
            return {"direction": "BUY", "score": 10, "reasons": [f"RSI supportive for buy ({r:.1f})"]}
        if 32 <= r <= 55:
            return {"direction": "SELL", "score": 10, "reasons": [f"RSI supportive for sell ({r:.1f})"]}
        return {"direction": "WAIT", "score": 0, "reasons": [f"RSI not supportive ({r:.1f})"]}

    def levels(self, decision):
        c = self.latest()
        price = float(c["close"])
        a = self.atr()

        if decision == "BUY":
            sl = price - a * 1.10
            tp1 = price + a * 1.00
            tp2 = price + a * 1.80
            tp3 = price + a * 2.80
            rr = abs(tp1 - price) / max(abs(price - sl), 1e-9)
            return price, sl, tp1, tp2, tp3, round(rr, 2)

        if decision == "SELL":
            sl = price + a * 1.10
            tp1 = price - a * 1.00
            tp2 = price - a * 1.80
            tp3 = price - a * 2.80
            rr = abs(tp1 - price) / max(abs(price - sl), 1e-9)
            return price, sl, tp1, tp2, tp3, round(rr, 2)

        return None, None, None, None, None, None

    def analyze(self):
        votes = {
            "trend": self.trend(),
            "vwap": self.vwap_vote(),
            "candle": self.candle(),
            "breakout": self.breakout(),
            "rsi": self.rsi_vote(),
        }

        buy_score = sum(v["score"] for v in votes.values() if v["direction"] == "BUY")
        sell_score = sum(v["score"] for v in votes.values() if v["direction"] == "SELL")
        buy_count = sum(1 for v in votes.values() if v["direction"] == "BUY")
        sell_count = sum(1 for v in votes.values() if v["direction"] == "SELL")

        reasons = []
        for v in votes.values():
            reasons.extend(v["reasons"])

        decision = "WAIT"
        confidence = 50

        if buy_count >= 2 and buy_score >= 45 and buy_score > sell_score:
            decision = "BUY"
            confidence = min(95, buy_score + 10)
        elif sell_count >= 2 and sell_score >= 45 and sell_score > buy_score:
            decision = "SELL"
            confidence = min(95, sell_score + 10)

        entry, sl, tp1, tp2, tp3, rr = self.levels(decision)

        invalidation = "No trade. Wait for alignment."
        if decision in ["BUY", "SELL"] and sl is not None:
            invalidation = f"Invalid if price hits stop loss at {sl:.5f}"

        return Signal(
            market=self.market,
            timeframe=self.timeframe,
            decision=decision,
            signal_quality=f"STRONG {decision}" if decision != "WAIT" else "NO SIGNAL",
            entry=entry,
            stop_loss=sl,
            tp1=tp1,
            tp2=tp2,
            tp3=tp3,
            confidence=confidence,
            risk="LOW" if confidence >= 80 else "MEDIUM",
            rr_to_tp1=rr,
            spread_warning="No broker spread feed connected",
            news_warning="No live news filter connected",
            reasons=reasons,
            strategy_votes=votes,
            invalidation=invalidation,
        )