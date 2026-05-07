# EasyPips Pro Engine

EasyPips Pro Engine is a FastAPI-based trading signal backend built for a Next.js dashboard. It scans multiple markets, scores trade setups, manages active and pending signals, and returns frontend-ready JSON responses.

## Features

- Multi-market signal scanning
- BUY, SELL, and WAIT decisions
- EMA, VWAP, RSI, breakout, and candle confirmation logic
- ATR-based stop loss and TP1, TP2, TP3
- Active trades, pending setups, and closed history tracking
- Signal confidence scoring
- JSON endpoints for dashboard integration
- Local development with free yfinance market data

## Project files

- `api_pro.py` — main professional backend API
- `engine.py` — reusable signal engine
- `test_engine.py` — local engine test script
- `signal_history.json` — saved signal history
- `requirements.txt` — backend dependencies

## Supported markets

- XAUUSD
- OIL
- SP500
- NASDAQ
- EURUSD
- GBPUSD
- USDJPY
- USDCHF
- USDCAD
- AUDUSD
- NZDUSD
- EURJPY
- GBPJPY
- EURGBP
- AUDJPY
- EURAUD

## Install

```bash
pip install -r requirements.txt
```

## Run backend

```bash
python api_pro.py
```

## API endpoints

Open these in your browser:

```text
http://127.0.0.1:8000
http://127.0.0.1:8000/health
http://127.0.0.1:8000/signal-book
http://127.0.0.1:8000/pro-signals?interval=5m
```

## Run engine test

```bash
python test_engine.py
```

## Connect frontend

In the Next.js frontend project, create `.env.local`:

```env
NEXT_PUBLIC_API_URL=http://127.0.0.1:8000
```

Then run the frontend:

```bash
npm run dev
```

## Notes

- This is analysis software only, not financial advice.
- yfinance is acceptable for testing and development, but it is not ideal for production-grade trade execution.
- Gold uses `GC=F` and oil uses `CL=F` as market proxies.
- If the dashboard becomes cluttered with old signals, clear `signal_history.json` and restart the backend.
- For production, replace free market data with a stable low-latency provider.