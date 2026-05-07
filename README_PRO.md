\# EasyPips Pro AI Engine v2



Professional FastAPI backend for live multi-market signal scanning, active trades, pending setups, and dashboard-ready JSON output.



\## Features



\- Multi-market signal scanning

\- EMA, VWAP, breakout, RSI, and candle confirmation

\- Active trade and pending order management

\- ATR-based stop loss and TP1/TP2/TP3

\- Signal confidence scoring

\- Signal book with active, pending, and closed states

\- Frontend-ready endpoints for the Next.js dashboard

\- Gold mapped through `GC=F` and oil through `CL=F`

\- Free yfinance data for testing and development



\## Main files



\- `api\_pro.py` — main FastAPI backend

\- `engine.py` — reusable signal engine

\- `test\_engine.py` — local engine tester

\- `signal\_history.json` — stored signal history



\## Install



```bash

pip install -r requirements.txt

```



\## Run backend



```bash

python api\_pro.py

```



Open:



```text

http://127.0.0.1:8000

http://127.0.0.1:8000/health

http://127.0.0.1:8000/signal-book

http://127.0.0.1:8000/pro-signals?interval=5m

```



\## Test engine only



```bash

python test\_engine.py

```



\## Frontend connection



Create `.env.local` in the Next.js frontend:



```env

NEXT\_PUBLIC\_API\_URL=http://127.0.0.1:8000

```



Then run the frontend:



```bash

npm run dev

```



\## Notes



\- This is analysis software, not financial advice.

\- Free market data can be delayed or different from broker data.

\- For production use, replace yfinance with a lower-latency market data source.

\- If signal history becomes noisy, clear `signal\_history.json` and restart the backend.

