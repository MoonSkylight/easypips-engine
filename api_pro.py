from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from datetime import datetime, timedelta, timezone
import yfinance as yf

from engine import EasyPipsEngine

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

SYMBOLS = {
    "XAUUSD": "XAUUSD=X",
    "OIL": "CL=F",
    "SP500": "^GSPC",
    "NASDAQ": "^IXIC",

    "EURUSD": "EURUSD=X",
    "GBPUSD": "GBPUSD=X",
    "USDJPY": "JPY=X",
    "USDCHF": "CHF=X",
    "USDCAD": "CAD=X",
    "AUDUSD": "AUDUSD=X",
    "NZDUSD": "NZDUSD=X",

    "EURJPY": "EURJPY=X",
    "GBPJPY": "GBPJPY=X",
    "EURGBP": "EURGBP=X",
    "AUDJPY": "AUDJPY=X",
    "EURAUD": "EURAUD=X",
}

ACTIVE_SIGNALS = {}
PENDING_ORDERS = {}
CLOSED_SIGNALS = []

ACTIVE_VALID_MINUTES = 30
PENDING_VALID_MINUTES = 45

MIN_ACTIVE_CONFIDENCE = 78
MIN_PENDING_CONFIDENCE = 60
MAX_ACTIVE_SIGNALS = 3
MAX_PENDING_ORDERS = 6


def now_utc():
    return datetime.now(timezone.utc)


def normalize_data(data):
    if data.empty:
        return data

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


def get_market_data(market: str, interval: str):
    symbol = SYMBOLS.get(market.upper())

    if not symbol:
        return None

    data = yf.download(
        symbol,
        period="30d",
        interval=interval,
        progress=False,
        auto_adjust=False,
    )

    if data.empty:
        return None

    return normalize_data(data)


def latest_price(data):
    try:
        return float(data.iloc[-1]["close"])
    except Exception:
        return None


def atr(data, period=14):
    df = data.copy()
    df["prev_close"] = df["close"].shift(1)

    df["tr"] = df.apply(
        lambda x: max(
            x["high"] - x["low"],
            abs(x["high"] - x["prev_close"]) if x["prev_close"] == x["prev_close"] else 0,
            abs(x["low"] - x["prev_close"]) if x["prev_close"] == x["prev_close"] else 0,
        ),
        axis=1,
    )

    value = df["tr"].rolling(period).mean().iloc[-1]

    if value != value or value == 0:
        value = float(df["high"].iloc[-1] - df["low"].iloc[-1])

    if value == 0:
        value = float(df["close"].iloc[-1]) * 0.001

    return float(value)


def signal_id(market, timeframe, direction, published_at):
    return f"{market}_{timeframe}_{direction}_{published_at}"


def parse_time(value):
    try:
        return datetime.fromisoformat(value)
    except Exception:
        return now_utc()


def score_bias(strategy_votes):
    buy_score = 0
    sell_score = 0
    buy_reasons = []
    sell_reasons = []

    for vote in strategy_votes.values():
        direction = vote.get("direction")
        score = vote.get("score", 0)
        reasons = vote.get("reasons", [])

        if direction == "BUY":
            buy_score += score
            buy_reasons.extend(reasons)

        if direction == "SELL":
            sell_score += score
            sell_reasons.extend(reasons)

    if buy_score > sell_score:
        return "BUY", buy_score, sell_score, buy_reasons

    if sell_score > buy_score:
        return "SELL", sell_score, buy_score, sell_reasons

    return "WAIT", buy_score, sell_score, []


def quality_rank(item):
    confidence = item.get("confidence", 0)
    market = item.get("market", "")

    priority = 0
    if market in ["XAUUSD", "EURUSD", "GBPUSD", "GBPJPY", "NASDAQ", "SP500"]:
        priority += 5

    return confidence + priority


def close_signal(signal, result, price=None):
    signal["status"] = "CLOSED"
    signal["result"] = result
    signal["closed_at"] = now_utc().isoformat()
    signal["closed_price"] = price

    CLOSED_SIGNALS.insert(0, signal)

    while len(CLOSED_SIGNALS) > 100:
        CLOSED_SIGNALS.pop()


def cleanup_books():
    global ACTIVE_SIGNALS, PENDING_ORDERS

    now = now_utc()

    clean_active = []

    for signal in ACTIVE_SIGNALS.values():
        confidence = signal.get("confidence", 0)
        valid_until = parse_time(signal.get("valid_until"))

        if confidence < MIN_ACTIVE_CONFIDENCE:
            close_signal(signal, "REMOVED_LOW_CONFIDENCE", signal.get("latest_price"))
            continue

        if now > valid_until:
            close_signal(signal, "EXPIRED", signal.get("latest_price"))
            continue

        clean_active.append(signal)

    best_active_by_market = {}

    for signal in clean_active:
        market = signal.get("market")
        current = best_active_by_market.get(market)

        if current is None:
            best_active_by_market[market] = signal
        elif quality_rank(signal) > quality_rank(current):
            close_signal(current, "REPLACED_BY_BETTER_SIGNAL", current.get("latest_price"))
            best_active_by_market[market] = signal
        else:
            close_signal(signal, "REMOVED_DUPLICATE", signal.get("latest_price"))

    clean_active = sorted(
        best_active_by_market.values(),
        key=quality_rank,
        reverse=True,
    )[:MAX_ACTIVE_SIGNALS]

    ACTIVE_SIGNALS = {signal["id"]: signal for signal in clean_active}

    clean_pending = []

    for order in PENDING_ORDERS.values():
        confidence = order.get("confidence", 0)
        valid_until = parse_time(order.get("valid_until"))

        if confidence < MIN_PENDING_CONFIDENCE:
            close_signal(order, "PENDING_REMOVED_LOW_CONFIDENCE", order.get("latest_price"))
            continue

        if now > valid_until:
            close_signal(order, "PENDING_EXPIRED", order.get("latest_price"))
            continue

        clean_pending.append(order)

    best_pending_by_market = {}

    for order in clean_pending:
        market = order.get("market")
        current = best_pending_by_market.get(market)

        if current is None:
            best_pending_by_market[market] = order
        elif quality_rank(order) > quality_rank(current):
            close_signal(current, "PENDING_REPLACED_BY_BETTER_ORDER", current.get("latest_price"))
            best_pending_by_market[market] = order
        else:
            close_signal(order, "PENDING_REMOVED_DUPLICATE", order.get("latest_price"))

    clean_pending = sorted(
        best_pending_by_market.values(),
        key=quality_rank,
        reverse=True,
    )[:MAX_PENDING_ORDERS]

    PENDING_ORDERS = {order["id"]: order for order in clean_pending}


def decorate_active(signal_data, data, interval):
    published_at = now_utc()
    valid_until = published_at + timedelta(minutes=ACTIVE_VALID_MINUTES)
    price = latest_price(data)

    signal_data["id"] = signal_id(
        signal_data["market"],
        interval,
        signal_data["decision"],
        published_at.isoformat(),
    )
    signal_data["status"] = "ACTIVE"
    signal_data["published_at"] = published_at.isoformat()
    signal_data["valid_until"] = valid_until.isoformat()
    signal_data["valid_for_minutes"] = ACTIVE_VALID_MINUTES
    signal_data["latest_price"] = price
    signal_data["result"] = "OPEN"
    signal_data["display_decision"] = (
        "STRONG BUY" if signal_data["decision"] == "BUY" else "STRONG SELL"
    )
    signal_data["order_type"] = (
        "MARKET BUY" if signal_data["decision"] == "BUY" else "MARKET SELL"
    )

    return signal_data


def create_pending(signal_data, data, interval):
    votes = signal_data.get("strategy_votes", {})
    bias, score, opposite_score, reasons = score_bias(votes)

    if bias == "WAIT" or score < 36 or score <= opposite_score + 8:
        return None

    price = latest_price(data)

    if price is None:
        return None

    a = atr(data)
    published_at = now_utc()
    valid_until = published_at + timedelta(minutes=PENDING_VALID_MINUTES)

    confidence = min(88, score + 22)

    if confidence < MIN_PENDING_CONFIDENCE:
        return None

    if bias == "BUY":
        trigger = price + a * 0.45
        sl = price - a * 1.15
        tp1 = trigger + a * 1.6
        tp2 = trigger + a * 2.5
        tp3 = trigger + a * 3.4
        display = "PENDING BUY"
        order_type = "BUY STOP"
    else:
        trigger = price - a * 0.45
        sl = price + a * 1.15
        tp1 = trigger - a * 1.6
        tp2 = trigger - a * 2.5
        tp3 = trigger - a * 3.4
        display = "PENDING SELL"
        order_type = "SELL STOP"

    return {
        "id": signal_id(signal_data["market"], interval, bias, published_at.isoformat()),
        "market": signal_data["market"],
        "timeframe": interval,
        "status": "PENDING",
        "display_decision": display,
        "order_type": order_type,
        "bias": bias,
        "trigger_price": trigger,
        "latest_price": price,
        "stop_loss": sl,
        "tp1": tp1,
        "tp2": tp2,
        "tp3": tp3,
        "confidence": confidence,
        "published_at": published_at.isoformat(),
        "valid_until": valid_until.isoformat(),
        "valid_for_minutes": PENDING_VALID_MINUTES,
        "reasons": reasons if reasons else ["possible setup forming"],
        "result": "WAITING_TRIGGER",
        "invalidation": "Pending order invalid after expiry or opposite signal.",
    }


def upsert_active_signal(active):
    same_market = [
        key for key, signal in ACTIVE_SIGNALS.items()
        if signal.get("market") == active.get("market")
    ]

    for key in same_market:
        old = ACTIVE_SIGNALS[key]

        if quality_rank(active) > quality_rank(old):
            close_signal(old, "REPLACED_BY_BETTER_SIGNAL", old.get("latest_price"))
            del ACTIVE_SIGNALS[key]
        else:
            return

    ACTIVE_SIGNALS[active["id"]] = active


def upsert_pending_order(order):
    same_market = [
        key for key, old in PENDING_ORDERS.items()
        if old.get("market") == order.get("market")
    ]

    for key in same_market:
        old = PENDING_ORDERS[key]

        if quality_rank(order) > quality_rank(old):
            close_signal(old, "PENDING_REPLACED_BY_BETTER_ORDER", old.get("latest_price"))
            del PENDING_ORDERS[key]
        else:
            return

    PENDING_ORDERS[order["id"]] = order


def update_signal_results(price_map):
    now = now_utc()

    for key in list(ACTIVE_SIGNALS.keys()):
        signal = ACTIVE_SIGNALS[key]
        market = signal["market"]
        price = price_map.get(market)

        if price is None:
            continue

        signal["latest_price"] = price
        valid_until = parse_time(signal.get("valid_until"))

        if now > valid_until:
            close_signal(signal, "EXPIRED", price)
            del ACTIVE_SIGNALS[key]
            continue

        decision = signal["decision"]
        sl = signal["stop_loss"]
        tp1 = signal["tp1"]

        if decision == "BUY":
            if price <= sl:
                close_signal(signal, "STOP_LOSS_HIT", price)
                del ACTIVE_SIGNALS[key]
            elif price >= tp1:
                close_signal(signal, "TP1_HIT", price)
                del ACTIVE_SIGNALS[key]

        if decision == "SELL":
            if price >= sl:
                close_signal(signal, "STOP_LOSS_HIT", price)
                del ACTIVE_SIGNALS[key]
            elif price <= tp1:
                close_signal(signal, "TP1_HIT", price)
                del ACTIVE_SIGNALS[key]

    for key in list(PENDING_ORDERS.keys()):
        order = PENDING_ORDERS[key]
        market = order["market"]
        price = price_map.get(market)

        if price is None:
            continue

        order["latest_price"] = price
        valid_until = parse_time(order.get("valid_until"))

        if now > valid_until:
            close_signal(order, "PENDING_EXPIRED", price)
            del PENDING_ORDERS[key]
            continue

        if order["bias"] == "BUY" and price >= order["trigger_price"]:
            active = {
                "id": order["id"],
                "market": order["market"],
                "timeframe": order["timeframe"],
                "decision": "BUY",
                "display_decision": "STRONG BUY",
                "signal_quality": "STRONG BUY",
                "entry": order["trigger_price"],
                "stop_loss": order["stop_loss"],
                "tp1": order["tp1"],
                "tp2": order["tp2"],
                "tp3": order["tp3"],
                "confidence": order["confidence"],
                "risk": "LOW",
                "rr_to_tp1": None,
                "reasons": order["reasons"],
                "strategy_votes": {},
                "invalidation": "Invalid if price hits stop loss.",
                "status": "ACTIVE",
                "published_at": now.isoformat(),
                "valid_until": (now + timedelta(minutes=ACTIVE_VALID_MINUTES)).isoformat(),
                "valid_for_minutes": ACTIVE_VALID_MINUTES,
                "latest_price": price,
                "result": "OPEN",
                "order_type": "TRIGGERED BUY",
            }
            upsert_active_signal(active)
            del PENDING_ORDERS[key]

        elif order["bias"] == "SELL" and price <= order["trigger_price"]:
            active = {
                "id": order["id"],
                "market": order["market"],
                "timeframe": order["timeframe"],
                "decision": "SELL",
                "display_decision": "STRONG SELL",
                "signal_quality": "STRONG SELL",
                "entry": order["trigger_price"],
                "stop_loss": order["stop_loss"],
                "tp1": order["tp1"],
                "tp2": order["tp2"],
                "tp3": order["tp3"],
                "confidence": order["confidence"],
                "risk": "LOW",
                "rr_to_tp1": None,
                "reasons": order["reasons"],
                "strategy_votes": {},
                "invalidation": "Invalid if price hits stop loss.",
                "status": "ACTIVE",
                "published_at": now.isoformat(),
                "valid_until": (now + timedelta(minutes=ACTIVE_VALID_MINUTES)).isoformat(),
                "valid_for_minutes": ACTIVE_VALID_MINUTES,
                "latest_price": price,
                "result": "OPEN",
                "order_type": "TRIGGERED SELL",
            }
            upsert_active_signal(active)
            del PENDING_ORDERS[key]


@app.get("/")
def home():
    return {
        "status": "online",
        "message": "EasyPips balanced high-accuracy live engine running",
        "markets": list(SYMBOLS.keys()),
    }


@app.get("/health")
def health():
    return {"status": "online"}


@app.get("/signal-book")
def signal_book():
    cleanup_books()

    active = sorted(ACTIVE_SIGNALS.values(), key=quality_rank, reverse=True)
    pending = sorted(PENDING_ORDERS.values(), key=quality_rank, reverse=True)

    return {
        "top_trade": active[0] if active else None,
        "top_pending": pending[0] if pending else None,
        "active": active,
        "pending": pending,
        "closed": CLOSED_SIGNALS[:50],
        "summary": {
            "active_count": len(active),
            "pending_count": len(pending),
            "closed_count": len(CLOSED_SIGNALS),
            "updated_at": now_utc().isoformat(),
            "min_active_confidence": MIN_ACTIVE_CONFIDENCE,
            "min_pending_confidence": MIN_PENDING_CONFIDENCE,
            "max_active_signals": MAX_ACTIVE_SIGNALS,
            "max_pending_orders": MAX_PENDING_ORDERS,
            "accuracy_mode": "BALANCED_HIGH",
            "duplicate_cleanup": "ON",
        },
    }


@app.get("/pro-signals")
def pro_signals(interval: str = "5m"):
    latest_scan = {}
    price_map = {}

    cleanup_books()

    for market in SYMBOLS.keys():
        try:
            data = get_market_data(market, interval)

            if data is None:
                continue

            price = latest_price(data)
            price_map[market] = price

            engine = EasyPipsEngine(market, data, interval)
            signal = engine.analyze()
            signal_data = signal.__dict__
            signal_data["latest_price"] = price

            latest_scan[market] = signal_data

            if signal_data["decision"] in ["BUY", "SELL"]:
                if signal_data.get("confidence", 0) >= MIN_ACTIVE_CONFIDENCE:
                    active = decorate_active(signal_data, data, interval)
                    upsert_active_signal(active)
            else:
                order = create_pending(signal_data, data, interval)
                if order:
                    upsert_pending_order(order)

        except Exception as e:
            latest_scan[market] = {
                "market": market,
                "decision": "WAIT",
                "display_decision": "NO SIGNAL",
                "reasons": [str(e)],
            }

    update_signal_results(price_map)
    cleanup_books()

    active = sorted(ACTIVE_SIGNALS.values(), key=quality_rank, reverse=True)
    pending = sorted(PENDING_ORDERS.values(), key=quality_rank, reverse=True)

    return {
        "latest_scan": latest_scan,
        "top_trade": active[0] if active else None,
        "top_pending": pending[0] if pending else None,
        "active": active,
        "pending": pending,
        "closed": CLOSED_SIGNALS[:50],
        "summary": {
            "active_count": len(active),
            "pending_count": len(pending),
            "closed_count": len(CLOSED_SIGNALS),
            "updated_at": now_utc().isoformat(),
            "min_active_confidence": MIN_ACTIVE_CONFIDENCE,
            "min_pending_confidence": MIN_PENDING_CONFIDENCE,
            "max_active_signals": MAX_ACTIVE_SIGNALS,
            "max_pending_orders": MAX_PENDING_ORDERS,
            "accuracy_mode": "BALANCED_HIGH",
            "duplicate_cleanup": "ON",
        },
    }