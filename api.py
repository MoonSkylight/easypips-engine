from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import yfinance as yf

from engine import EasyPipsEngine
from scalping import ScalpingStrategy
from strategies import run_all_strategies, STRATEGY_REGISTRY

app = FastAPI(title="EasyPips AI Engine", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

SYMBOLS = {
    "XAUUSD": "GC=F",      # Gold futures proxy for testing
    "EURUSD": "EURUSD=X",
    "GBPJPY": "GBPJPY=X",
    "AUDUSD": "AUDUSD=X",
    "OIL": "CL=F",        # WTI crude futures proxy for testing
}


@app.get("/")
def root():
    return {
        "app": "EasyPips AI Engine",
        "status": "running",
        "markets": list(SYMBOLS.keys()),
        "example": "/signal/EURUSD",
        "scalping_example": "/scalp/EURUSD?interval=5m",
    }


@app.get("/signal/{market}")
def get_signal(market: str):
    market = market.upper()
    symbol = SYMBOLS.get(market)

    if not symbol:
        raise HTTPException(status_code=404, detail="Market not supported")

    try:
        data = yf.download(symbol, period="60d", interval="1h", progress=False, auto_adjust=False)
        if data.empty:
            raise ValueError("No market data returned")

        data = data.reset_index()
        data.columns = [str(c).replace("('", "").split(",")[0].replace("'", "").strip() for c in data.columns]
        data = data.rename(
            columns={
                "Datetime": "time",
                "Date": "time",
                "Open": "open",
                "High": "high",
                "Low": "low",
                "Close": "close",
                "Volume": "volume",
            }
        )

        engine = EasyPipsEngine(market, data)
        signal = engine.analyze()
        return signal.to_dict()

    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/signals")
def get_all_signals():
    results = {}
    for market in SYMBOLS.keys():
        try:
            results[market] = get_signal(market)
        except Exception as exc:
            results[market] = {"error": str(exc)}
    return results


@app.get("/scalp/{market}")
def get_scalp_signal(market: str, interval: str = "5m"):
    market = market.upper()
    symbol = SYMBOLS.get(market)

    if not symbol:
        raise HTTPException(status_code=404, detail="Market not supported")

    allowed_intervals = {"1m", "5m", "15m"}
    if interval not in allowed_intervals:
        raise HTTPException(status_code=400, detail="Scalping interval must be 1m, 5m, or 15m")

    try:
        period = "7d" if interval == "1m" else "30d"
        data = yf.download(symbol, period=period, interval=interval, progress=False, auto_adjust=False)
        if data.empty:
            raise ValueError("No market data returned")

        data = data.reset_index()
        data.columns = [str(c).replace("('", "").split(",")[0].replace("'", "").strip() for c in data.columns]
        data = data.rename(
            columns={
                "Datetime": "time",
                "Date": "time",
                "Open": "open",
                "High": "high",
                "Low": "low",
                "Close": "close",
                "Volume": "volume",
            }
        )

        strategy = ScalpingStrategy(market, data, timeframe=interval)
        signal = strategy.analyze()
        return signal.to_dict()

    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/scalps")
def get_all_scalp_signals(interval: str = "5m"):
    results = {}
    for market in SYMBOLS.keys():
        try:
            results[market] = get_scalp_signal(market, interval=interval)
        except Exception as exc:
            results[market] = {"error": str(exc)}
    return results


@app.get("/strategy/{strategy_name}/{market}")
def get_strategy_signal(strategy_name: str, market: str, interval: str = "5m"):
    market = market.upper()
    symbol = SYMBOLS.get(market)

    if not symbol:
        raise HTTPException(status_code=404, detail="Market not supported")

    strategy_key = strategy_name.lower()
    if strategy_key not in STRATEGY_REGISTRY:
        raise HTTPException(status_code=404, detail=f"Strategy not supported. Use one of: {list(STRATEGY_REGISTRY.keys())}")

    allowed_intervals = {"1m", "5m", "15m", "1h"}
    if interval not in allowed_intervals:
        raise HTTPException(status_code=400, detail="Interval must be 1m, 5m, 15m, or 1h")

    try:
        period = "7d" if interval == "1m" else "60d"
        data = yf.download(symbol, period=period, interval=interval, progress=False, auto_adjust=False)
        if data.empty:
            raise ValueError("No market data returned")

        data = data.reset_index()
        data.columns = [str(c).replace("('", "").split(",")[0].replace("'", "").strip() for c in data.columns]
        data = data.rename(columns={"Datetime":"time","Date":"time","Open":"open","High":"high","Low":"low","Close":"close","Volume":"volume"})

        strategy = STRATEGY_REGISTRY[strategy_key](market, data, timeframe=interval)
        return strategy.analyze().to_dict()

    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/ai-combo/{market}")
def get_ai_combo_signal(market: str, interval: str = "5m"):
    market = market.upper()
    symbol = SYMBOLS.get(market)

    if not symbol:
        raise HTTPException(status_code=404, detail="Market not supported")

    allowed_intervals = {"1m", "5m", "15m", "1h"}
    if interval not in allowed_intervals:
        raise HTTPException(status_code=400, detail="Interval must be 1m, 5m, 15m, or 1h")

    try:
        period = "7d" if interval == "1m" else "60d"
        data = yf.download(symbol, period=period, interval=interval, progress=False, auto_adjust=False)
        if data.empty:
            raise ValueError("No market data returned")

        data = data.reset_index()
        data.columns = [str(c).replace("('", "").split(",")[0].replace("'", "").strip() for c in data.columns]
        data = data.rename(columns={"Datetime":"time","Date":"time","Open":"open","High":"high","Low":"low","Close":"close","Volume":"volume"})

        return run_all_strategies(market, data, timeframe=interval)

    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
