import json
import os
from datetime import datetime

HISTORY_FILE = "signal_history.json"


def load_history():
    if not os.path.exists(HISTORY_FILE):
        return []

    with open(HISTORY_FILE, "r") as f:
        return json.load(f)


def save_history(history):
    with open(HISTORY_FILE, "w") as f:
        json.dump(history, f, indent=2)


def add_signal(signal):
    if signal.get("decision") not in ["BUY", "SELL"]:
        return

    history = load_history()

    signal_key = f'{signal["market"]}_{signal["timeframe"]}_{signal["decision"]}_{signal["entry"]}'

    for item in history:
        if item.get("signal_key") == signal_key and item.get("status") == "PENDING":
            return

    record = {
        "id": f'{signal["market"]}_{signal["timeframe"]}_{datetime.utcnow().timestamp()}',
        "signal_key": signal_key,
        "market": signal["market"],
        "timeframe": signal["timeframe"],
        "decision": signal["decision"],
        "entry": signal["entry"],
        "stop_loss": signal["stop_loss"],
        "tp1": signal["tp1"],
        "tp2": signal["tp2"],
        "tp3": signal["tp3"],
        "confidence": signal["confidence"],
        "risk": signal["risk"],
        "reasons": signal["reasons"],
        "status": "PENDING",
        "result": None,
        "created_at": datetime.utcnow().isoformat(),
        "closed_at": None,
    }

    history.append(record)
    save_history(history)


def check_signal_result(signal, latest_price):
    if signal["status"] != "PENDING":
        return signal

    decision = signal["decision"]
    tp1 = float(signal["tp1"])
    sl = float(signal["stop_loss"])

    if decision == "BUY":
        if latest_price >= tp1:
            signal["status"] = "CLOSED"
            signal["result"] = "TP1_HIT"
            signal["closed_at"] = datetime.utcnow().isoformat()

        elif latest_price <= sl:
            signal["status"] = "CLOSED"
            signal["result"] = "SL_HIT"
            signal["closed_at"] = datetime.utcnow().isoformat()

    if decision == "SELL":
        if latest_price <= tp1:
            signal["status"] = "CLOSED"
            signal["result"] = "TP1_HIT"
            signal["closed_at"] = datetime.utcnow().isoformat()

        elif latest_price >= sl:
            signal["status"] = "CLOSED"
            signal["result"] = "SL_HIT"
            signal["closed_at"] = datetime.utcnow().isoformat()

    return signal


def update_results(price_map):
    history = load_history()

    for item in history:
        market = item["market"]

        if market in price_map:
            latest_price = float(price_map[market])
            check_signal_result(item, latest_price)

    save_history(history)


def stats():
    history = load_history()

    total = len(history)
    wins = len([x for x in history if x["result"] == "TP1_HIT"])
    losses = len([x for x in history if x["result"] == "SL_HIT"])
    pending = len([x for x in history if x["status"] == "PENDING"])

    win_rate = round((wins / (wins + losses)) * 100, 2) if wins + losses > 0 else 0

    return {
        "total_signals": total,
        "tp_hits": wins,
        "stop_losses": losses,
        "pending": pending,
        "win_rate": win_rate,
        "history": history,
    }