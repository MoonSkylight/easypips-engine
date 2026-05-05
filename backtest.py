import yfinance as yf
from engine import EasyPipsEngine
from functools import lru_cache

SYMBOLS = {
    "XAUUSD": "GC=F",
    "EURUSD": "EURUSD=X",
    "GBPJPY": "GBPJPY=X",
    "AUDUSD": "AUDUSD=X",
    "OIL": "CL=F",
    "SP500": "^GSPC",
    "NASDAQ": "^IXIC",
}


def normalize(df):
    if df.empty:
        return df

    if hasattr(df.columns, "nlevels") and df.columns.nlevels > 1:
        df.columns = [c[0] for c in df.columns]

    df = df.reset_index()
    df.columns = [str(c).lower() for c in df.columns]

    df = df.rename(
        columns={
            "datetime": "time",
            "date": "time",
            "open": "open",
            "high": "high",
            "low": "low",
            "close": "close",
            "volume": "volume",
        }
    )

    return df


@lru_cache(maxsize=64)
def download_data(symbol: str, period: str, interval: str):
    data = yf.download(symbol, period=period, interval=interval, progress=False)
    return normalize(data)


def run_backtest(market="XAUUSD", interval="1h", period="1mo"):
    market = market.upper()
    symbol = SYMBOLS.get(market)

    if not symbol:
        return {"error": f"Unsupported market: {market}"}

    data = download_data(symbol, period, interval)

    if data.empty:
        return {"error": "No market data returned"}

    trades = []

    warmup = 220 if interval == "1h" else 120
    max_hold_candles = 20

    if len(data) < warmup + max_hold_candles:
        warmup = max(50, int(len(data) * 0.35))

    for i in range(warmup, len(data) - max_hold_candles):
        past = data.iloc[:i].copy()

        try:
            engine = EasyPipsEngine(market, past, interval)
            signal = engine.analyze()
        except Exception:
            continue

        if signal.decision not in ["BUY", "SELL"]:
            continue

        entry = signal.entry
        sl = signal.stop_loss
        tp1 = signal.tp1

        if entry is None or sl is None or tp1 is None:
            continue

        future = data.iloc[i : i + max_hold_candles]
        result = "EXPIRED"
        exit_price = None

        for _, candle in future.iterrows():
            high = float(candle["high"])
            low = float(candle["low"])

            if signal.decision == "BUY":
                if low <= sl:
                    result = "SL_HIT"
                    exit_price = sl
                    break
                if high >= tp1:
                    result = "TP1_HIT"
                    exit_price = tp1
                    break

            if signal.decision == "SELL":
                if high >= sl:
                    result = "SL_HIT"
                    exit_price = sl
                    break
                if low <= tp1:
                    result = "TP1_HIT"
                    exit_price = tp1
                    break

        trades.append(
            {
                "market": market,
                "timeframe": interval,
                "decision": signal.decision,
                "quality": signal.signal_quality,
                "confidence": signal.confidence,
                "entry": entry,
                "stop_loss": sl,
                "tp1": tp1,
                "result": result,
                "exit_price": exit_price,
                "reasons": signal.reasons,
            }
        )

    wins = len([t for t in trades if t["result"] == "TP1_HIT"])
    losses = len([t for t in trades if t["result"] == "SL_HIT"])
    expired = len([t for t in trades if t["result"] == "EXPIRED"])
    closed = wins + losses

    win_rate = round((wins / closed) * 100, 2) if closed > 0 else 0

    return {
        "market": market,
        "symbol": symbol,
        "period": period,
        "interval": interval,
        "total_trades": len(trades),
        "closed_trades": closed,
        "wins": wins,
        "losses": losses,
        "expired": expired,
        "win_rate": win_rate,
        "note": "Backtest is for the selected pair only. Historical results are estimates, not guarantees.",
        "trades": trades[-50:],
    }


def run_backtest_all(interval="1h", period="1mo"):
    results = []
    total_trades = 0
    wins = 0
    losses = 0
    expired = 0

    for market in SYMBOLS.keys():
        result = run_backtest(market, interval, period)

        results.append(result)

        if "error" in result:
            continue

        total_trades += result["total_trades"]
        wins += result["wins"]
        losses += result["losses"]
        expired += result["expired"]

    closed = wins + losses
    win_rate = round((wins / closed) * 100, 2) if closed > 0 else 0

    return {
        "period": period,
        "interval": interval,
        "total_trades": total_trades,
        "wins": wins,
        "losses": losses,
        "expired": expired,
        "win_rate": win_rate,
        "note": "Combined backtest across all markets.",
        "markets": results,
    }


def run_backtest_performance(interval="1h", period="1mo"):
    results = []

    for market in SYMBOLS.keys():
        result = run_backtest(market, interval, period)

        if "error" in result:
            results.append(
                {
                    "market": market,
                    "total_trades": 0,
                    "wins": 0,
                    "losses": 0,
                    "expired": 0,
                    "win_rate": 0,
                    "error": result["error"],
                }
            )
            continue

        results.append(
            {
                "market": result["market"],
                "total_trades": result["total_trades"],
                "wins": result["wins"],
                "losses": result["losses"],
                "expired": result["expired"],
                "win_rate": result["win_rate"],
            }
        )

    valid = [r for r in results if r["total_trades"] > 0]

    if not valid:
        return {"error": "No valid performance data"}

    best = max(valid, key=lambda x: x["win_rate"])
    worst = min(valid, key=lambda x: x["win_rate"])

    total_trades = sum(r["total_trades"] for r in valid)
    wins = sum(r["wins"] for r in valid)
    losses = sum(r["losses"] for r in valid)
    expired = sum(r["expired"] for r in valid)

    closed = wins + losses
    avg_win_rate = round((wins / closed) * 100, 2) if closed > 0 else 0

    return {
        "summary": {
            "period": period,
            "interval": interval,
            "total_trades": total_trades,
            "wins": wins,
            "losses": losses,
            "expired": expired,
            "average_win_rate": avg_win_rate,
            "best_pair": best["market"],
            "best_win_rate": best["win_rate"],
            "worst_pair": worst["market"],
            "worst_win_rate": worst["win_rate"],
            "recommended_pair": best["market"],
        },
        "pairs": results,
        "note": "Fast performance mode uses selected period. Use 1mo first, 6mo after testing.",
    }


if __name__ == "__main__":
    print(run_backtest_performance("1h", "1mo"))