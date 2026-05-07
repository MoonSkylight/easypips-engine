from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(
    title="EasyPips Engine",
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
        "name": "EasyPips Engine",
        "status": "ok",
        "cors": "enabled",
    }

@app.get("/health")
def health():
    return {
        "status": "healthy"
    }

@app.get("/pro-signals")
def pro_signals(interval: str = "5m"):
    return {
        "top_trade": None,
        "top_pending": {
            "market": "NASDAQ",
            "display_decision": "PENDING BUY",
            "trigger_price": 25840.51,
            "stop_loss": 25817.18,
            "tp1": 25859.82,
            "tp2": 25872.69,
            "tp3": 25888.78,
            "confidence": 87,
            "timeframe": interval,
        },
        "active": [],
        "pending": [
            {
                "market": "NASDAQ",
                "display_decision": "PENDING BUY",
                "trigger_price": 25840.51,
                "stop_loss": 25817.18,
                "tp1": 25859.82,
                "tp2": 25872.69,
                "tp3": 25888.78,
                "confidence": 87,
                "timeframe": interval,
            }
        ],
        "closed": [],
        "summary": {
            "active_count": 0,
            "pending_count": 1,
            "closed_count": 0,
            "mode": "BALANCED_PERFORMANCE",
        },
    }

@app.get("/candles")
def candles(market: str, interval: str = "5m", limit: int = 120):
    if limit < 20:
        limit = 20

    base = 25800.0 if market == "NASDAQ" else 100.0
    rows = []
    for i in range(limit):
        o = base + i * 0.8
        h = o + 4
        l = o - 3
        c = o + 1.5
        rows.append(
            {
                "time": f"2026-05-07T11:{i:02d}:00Z",
                "open": o,
                "high": h,
                "low": l,
                "close": c,
            }
        )

    return {
        "market": market,
        "interval": interval,
        "candles": rows,
    }