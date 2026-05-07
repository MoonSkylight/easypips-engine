from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(
    title="EasyPips Pro Engine",
    version="1.0.0",
)

origins = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "https://easypips-web.vercel.app",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
def root():
    return {
        "name": "EasyPips Pro Engine",
        "status": "ok",
        "entrypoint": "api_pro.py",
        "cors": "enabled",
    }

@app.get("/health")
def health():
    return {
        "status": "healthy",
        "entrypoint": "api_pro.py",
    }

@app.get("/pro-signals")
def pro_signals(interval: str = "5m"):
    return {
        "latest_scan": {
            "NASDAQ": {
                "market": "NASDAQ",
                "timeframe": interval,
                "decision": "BUY",
                "signal_quality": "STRONG BUY",
                "entry": 25834.88,
                "stop_loss": 25817.18,
                "tp1": 25859.82,
                "tp2": 25872.69,
                "tp3": 25888.78,
                "confidence": 87,
                "risk": "MEDIUM",
                "latest_price": 25834.88,
                "reasons": [
                    "EMA trend bullish",
                    "Price above VWAP",
                    "Breakout above recent high",
                ],
            }
        },
        "top_trade": None,
        "top_pending": {
            "id": "NASDAQ_5m_BUY_DEMO",
            "market": "NASDAQ",
            "timeframe": interval,
            "status": "PENDING",
            "display_decision": "PENDING BUY",
            "order_type": "BUY STOP",
            "bias": "BUY",
            "trigger_price": 25840.51,
            "latest_price": 25834.88,
            "stop_loss": 25817.18,
            "tp1": 25859.82,
            "tp2": 25872.69,
            "tp3": 25888.78,
            "confidence": 87,
            "published_at": "2026-05-07T11:46:21Z",
            "valid_until": "2026-05-07T12:31:21Z",
            "valid_for_minutes": 45,
            "reasons": [
                "EMA trend bullish",
                "Price above VWAP",
                "Breakout above recent high",
            ],
            "result": "WAITING_TRIGGER",
            "invalidation": "Pending order invalid after expiry or opposite signal.",
        },
        "active": [],
        "pending": [
            {
                "id": "NASDAQ_5m_BUY_DEMO",
                "market": "NASDAQ",
                "timeframe": interval,
                "status": "PENDING",
                "display_decision": "PENDING BUY",
                "order_type": "BUY STOP",
                "bias": "BUY",
                "trigger_price": 25840.51,
                "latest_price": 25834.88,
                "stop_loss": 25817.18,
                "tp1": 25859.82,
                "tp2": 25872.69,
                "tp3": 25888.78,
                "confidence": 87,
                "published_at": "2026-05-07T11:46:21Z",
                "valid_until": "2026-05-07T12:31:21Z",
                "valid_for_minutes": 45,
                "reasons": [
                    "EMA trend bullish",
                    "Price above VWAP",
                    "Breakout above recent high",
                ],
                "result": "WAITING_TRIGGER",
                "invalidation": "Pending order invalid after expiry or opposite signal.",
            },
            {
                "id": "SP500_5m_BUY_DEMO",
                "market": "SP500",
                "timeframe": interval,
                "status": "PENDING",
                "display_decision": "PENDING BUY",
                "order_type": "BUY STOP",
                "bias": "BUY",
                "trigger_price": 7365.02,
                "latest_price": 7363.68,
                "stop_loss": 7359.48,
                "tp1": 7369.60,
                "tp2": 7372.65,
                "tp3": 7376.47,
                "confidence": 77,
                "published_at": "2026-05-07T11:46:20Z",
                "valid_until": "2026-05-07T12:31:20Z",
                "valid_for_minutes": 45,
                "reasons": [
                    "EMA trend bullish",
                    "Price above VWAP",
                    "RSI supportive for buy",
                ],
                "result": "WAITING_TRIGGER",
                "invalidation": "Pending order invalid after expiry or opposite signal.",
            },
            {
                "id": "OIL_5m_SELL_DEMO",
                "market": "OIL",
                "timeframe": interval,
                "status": "PENDING",
                "display_decision": "PENDING SELL",
                "order_type": "SELL STOP",
                "bias": "SELL",
                "trigger_price": 91.62,
                "latest_price": 91.77,
                "stop_loss": 92.23,
                "tp1": 91.12,
                "tp2": 90.78,
                "tp3": 90.37,
                "confidence": 77,
                "published_at": "2026-05-07T11:46:19Z",
                "valid_until": "2026-05-07T12:31:19Z",
                "valid_for_minutes": 45,
                "reasons": [
                    "EMA trend bearish",
                    "Price below VWAP",
                    "RSI supportive for sell",
                ],
                "result": "WAITING_TRIGGER",
                "invalidation": "Pending order invalid after expiry or opposite signal.",
            },
        ],
        "closed": [],
        "summary": {
            "active_count": 0,
            "pending_count": 3,
            "closed_count": 0,
            "updated_at": "2026-05-07T11:46:32Z",
            "min_active_confidence": 80,
            "min_pending_confidence": 70,
            "mode": "BALANCED_PERFORMANCE",
        },
    }

@app.get("/candles")
def candles(
    market: str,
    interval: str = "5m",
    limit: int = Query(default=120, ge=20),
):
    base_map = {
        "NASDAQ": 25800.0,
        "SP500": 7360.0,
        "OIL": 91.0,
        "XAUUSD": 3310.0,
        "EURUSD": 1.17,
        "GBPUSD": 1.36,
        "USDJPY": 156.3,
    }

    base = base_map.get(market, 100.0)
    rows = []

    for i in range(limit):
        drift = i * 0.45 if base > 100 else i * 0.00035
        o = base + drift
        h = o + (4.2 if base > 100 else 0.0012)
        l = o - (3.4 if base > 100 else 0.0010)
        c = o + (1.6 if i % 2 == 0 else -0.7 if base > 100 else 0.0004 if i % 2 == 0 else -0.0002)

        rows.append(
            {
                "time": f"2026-05-07T11:{i % 60:02d}:00Z",
                "open": round(o, 5),
                "high": round(h, 5),
                "low": round(l, 5),
                "close": round(c, 5),
            }
        )

    return {
        "market": market,
        "interval": interval,
        "candles": rows,
    }