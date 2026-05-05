# EasyPips AI Engine

Starter Python backend for BUY / SELL / WAIT trading analysis.

Markets included:

- XAUUSD
- EURUSD
- GBPJPY
- AUDUSD
- OIL

> This is an analysis/testing engine only. It is not financial advice.

## 1. Install

```bash
pip install -r requirements.txt
```

## 2. Run API

```bash
uvicorn api:app --reload
```

Open:

```text
http://127.0.0.1:8000
http://127.0.0.1:8000/signal/EURUSD
http://127.0.0.1:8000/signals
```

## 3. Run test

```bash
python test_engine.py
```

## 4. Connect Next.js

```js
const res = await fetch("http://127.0.0.1:8000/signal/EURUSD");
const signal = await res.json();
console.log(signal);
```

## Notes

- Free market data uses yfinance for testing.
- Gold and Oil use futures proxies: GC=F and CL=F.
- For production, replace yfinance with a more stable broker/data API.

## Scalping strategy module

The project now includes `scalping.py`, a separate rule-based scalping module for 1m, 5m, and 15m analysis.

It checks:

- Fast EMA alignment: 9 EMA, 21 EMA, 50 EMA
- Rolling VWAP bias
- Liquidity sweep and rejection
- Rejection candle confirmation
- Short impulse confirmation
- ATR-based stop loss, TP1, and TP2

Run the normal swing/intraday signal:

```bash
curl http://127.0.0.1:8000/signal/EURUSD
```

Run the scalping signal:

```bash
curl "http://127.0.0.1:8000/scalp/EURUSD?interval=5m"
```

Run all 5 scalping markets:

```bash
curl "http://127.0.0.1:8000/scalps?interval=5m"
```

Supported scalping intervals:

- 1m
- 5m
- 15m

Important: this is an educational analysis engine, not financial advice. Always backtest before using any strategy with real money.

## Added strategy modules

This version includes extra strategy modules inspired by the YouTube links provided. I could verify one video title directly and found third-party public notes for the earlier Fabio/ICT-style scalping video, but YouTube did not expose full transcripts through the search/open tools. So these are implemented as transparent, editable rule-based modules rather than copied secret/proprietary rules.

Strategy endpoints:

```bash
# One specific strategy
http://127.0.0.1:8000/strategy/ict/EURUSD?interval=5m
http://127.0.0.1:8000/strategy/price_action/EURUSD?interval=5m
http://127.0.0.1:8000/strategy/orb/EURUSD?interval=5m
http://127.0.0.1:8000/strategy/algo/EURUSD?interval=5m

# Combined AI vote across all strategies
http://127.0.0.1:8000/ai-combo/EURUSD?interval=5m
```

Included strategies:

- `ict`: liquidity sweep, order-block style zone, rejection candle, trend confluence.
- `price_action`: EMA 20/50, VWAP, volume expansion, breakout/breakdown pressure.
- `orb`: opening-range-breakout approximation.
- `algo`: confluence filter combining trend, non-choppy market, SMC trigger, support/resistance.

Important: use these for demo/backtesting first. Do not use live money until the engine has been tested on your selected symbols and timeframes.
