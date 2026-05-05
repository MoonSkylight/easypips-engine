# EasyPips Pro AI Engine v2

This version adds a stronger pro-level engine:

- Multi-strategy voting
- EMA + VWAP scalping logic
- Liquidity sweep detection
- Rejection candle confirmation
- Breakout impulse detection
- Market structure filter
- ATR-based stop loss and TP1/TP2/TP3
- Risk/reward calculation
- Free yfinance data source for testing
- FastAPI endpoints for Next.js

## Run locally

```bash
pip install -r requirements.txt
uvicorn api_pro:app --reload
```

Open:

```text
http://127.0.0.1:8000/pro-signal/EURUSD?interval=5m
http://127.0.0.1:8000/pro-signals?interval=5m
```

## Markets

- XAUUSD
- EURUSD
- GBPJPY
- OIL
- AUDUSD

## Important

This is analysis software, not guaranteed prediction and not financial advice. Free market data can be delayed, incomplete, or different from broker prices.
