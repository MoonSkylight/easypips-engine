import yfinance as yf
from engine import EasyPipsEngine

SYMBOLS = {
    "XAUUSD": "GC=F",
    "EURUSD": "EURUSD=X",
    "GBPJPY": "GBPJPY=X",
    "AUDUSD": "AUDUSD=X",
    "OIL": "CL=F",
    "SP500": "^GSPC",
    "NASDAQ": "^IXIC",
}

def normalize_data(data):
    if hasattr(data.columns, "nlevels") and data.columns.nlevels > 1:
        data.columns = [c[0] for c in data.columns]

    data = data.reset_index()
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
    return data

for market, symbol in SYMBOLS.items():
    print("=" * 70)
    print(f"Testing {market} ({symbol})")

    try:
        data = yf.download(
            symbol,
            period="30d",
            interval="5m",
            progress=False,
            auto_adjust=False,
        )

        if data.empty:
            print("No data returned")
            continue

        data = normalize_data(data)
        engine = EasyPipsEngine(market, data, "5m")
        signal = engine.analyze()

        print(f"Decision: {signal.decision}")
        print(f"Quality: {signal.signal_quality}")
        print(f"Confidence: {signal.confidence}")
        print(f"Entry: {signal.entry}")
        print(f"SL: {signal.stop_loss}")
        print(f"TP1: {signal.tp1}")
        print(f"TP2: {signal.tp2}")
        print(f"TP3: {signal.tp3}")
        print(f"Risk: {signal.risk}")
        print("Reasons:")
        for reason in signal.reasons:
            print(f"- {reason}")

    except Exception as e:
        print(f"Error testing {market}: {e}")