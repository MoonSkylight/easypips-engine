import yfinance as yf

from engine import EasyPipsEngine

SYMBOLS = {
    "XAUUSD": "GC=F",
    "EURUSD": "EURUSD=X",
    "GBPJPY": "GBPJPY=X",
    "AUDUSD": "AUDUSD=X",
    "OIL": "CL=F",
}

for market, symbol in SYMBOLS.items():
    data = yf.download(symbol, period="60d", interval="1h", progress=False, auto_adjust=False)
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
    print(engine.analyze())
