"""One run against Delta Exchange India's DEMO account. Pretend money only.
The address is fixed below and only the demo key names are read."""

import hashlib
import hmac
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BASE = "https://cdn-ind.testnet.deltaex.org"
env = {}
for line in Path(".env").read_text().splitlines():
    name, _, value = line.strip().partition("=")
    if name.strip() in ("Delta_Demo_Key", "Delta_Demo_Secret"):
        env[name.strip()] = value.strip().strip("'\"")
KEY, SECRET = env["Delta_Demo_Key"], env["Delta_Demo_Secret"]
HIDE = {
    "user_id",
    "email",
    "phone_number",
    "first_name",
    "last_name",
    "dob",
    "id_number",
    "referral_code",
    "account_name",
    "nick_name",
    "phishing_code",
    "uid",
    "api_key",
    "deposit_address",
    "address",
    "country",
    "client_ip",
    "ip",
    "phone",
}


def clean(x):
    if isinstance(x, dict):
        return {
            k: ("hidden" if k in HIDE else clean(v))
            for k, v in x.items()
            if k
            not in ("product", "underlying_asset", "quoting_asset", "settling_asset", "spot_index")
        }
    if isinstance(x, list):
        return [clean(v) for v in x[:12]]
    if isinstance(x, str):
        return x.replace(KEY, "KEY").replace(SECRET, "SECRET")
    return x


SEEN: dict = {}


def short(x):
    """Leave out empty fields, and fields that read the same as last time."""
    if isinstance(x, list):
        return [short(v) for v in x]
    if not isinstance(x, dict):
        return x
    who = str(x.get("id") or x.get("product_id") or "")
    old = SEEN.setdefault(who, {}) if who else {}
    out = {
        k: short(v)
        for k, v in x.items()
        if v not in (None, "", [], {})
        and (k in ("id", "state", "size", "unfilled_size") or old.get(k) != v)
    }
    if who:
        old.update(x)
    return out


OUT = []


def call(method, path, body=None, query=None, note=""):
    q = "?" + urllib.parse.urlencode(query) if query else ""
    data = json.dumps(body, separators=(",", ":")) if body is not None else ""
    stamp = str(int(time.time()))
    sign = hmac.new(
        SECRET.encode(), (method + stamp + path + q + data).encode(), hashlib.sha256
    ).hexdigest()
    req = urllib.request.Request(
        BASE + path + q,
        method=method,
        data=data.encode() or None,
        headers={
            "api-key": KEY,
            "timestamp": stamp,
            "signature": sign,
            "User-Agent": "eulerlab",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
    )
    t = time.time()
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            status, text = r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        status, text = e.code, e.read().decode()
    except Exception as e:
        status, text = 0, json.dumps(type(e).__name__ + ": " + str(e))
    try:
        answer = json.loads(text)
    except ValueError:
        answer = text[:300]
    OUT.append(
        {
            "note": note,
            "call": method + " " + path + q,
            "body": body,
            "status": status,
            "ms": int(1000 * (time.time() - t)),
            "answer": clean(answer),
        }
    )
    print(
        json.dumps(
            [note, method + " " + path + q, body, status, short(OUT[-1]["answer"])],
            separators=(",", ":"),
        )
    )
    time.sleep(0.3)
    return answer if isinstance(answer, dict) else {}


P = call("GET", "/v2/products/BTCUSD").get("result") or {}
pid = P.get("id")
T = call("GET", "/v2/tickers/BTCUSD").get("result") or {}
first = call("GET", "/v2/wallet/balances")
call("GET", "/v2/profile")
call("GET", "/v2/orders/client_order_id/nosuchorder1", note="unknown order")
if not first.get("success"):
    raise SystemExit("the key was refused; see the answer")


def px(x):
    return str(round(round(x * 2) / 2, 1))


last = float(T["close"])
run = "p" + str(int(time.time()))
ORDERS = "/v2/orders"


def opened(note):
    return (
        call("GET", ORDERS, query={"product_ids": pid, "states": "open,pending"}, note=note).get(
            "result"
        )
        or []
    )


def positions(note):
    return call("GET", "/v2/positions/margined", query={"product_ids": pid}, note=note)


held = positions("before anything").get("result") or []
if opened("before anything") or any(float(p.get("size") or 0) for p in held):
    raise SystemExit(
        "the demo account already has BTCUSD orders or a position; nothing was touched"
    )
was = (call("GET", f"/v2/products/{pid}/orders/leverage").get("result") or {}).get("leverage")
try:
    call("POST", f"/v2/products/{pid}/orders/leverage", {"leverage": 10})
    call("POST", f"/v2/products/{pid}/orders/leverage", {"leverage": 500}, note="too much leverage")
    a = {
        "product_id": pid,
        "size": 2,
        "side": "buy",
        "order_type": "limit_order",
        "limit_price": px(last * 0.97),
        "time_in_force": "gtc",
        "client_order_id": run + "a",
        "bracket_stop_loss_price": px(last * 0.95),
        "bracket_take_profit_price": px(last * 1.03),
        "bracket_stop_trigger_method": "mark_price",
    }
    r = call("POST", ORDERS, a, note="limit with stop and target").get("result") or {}
    call("POST", ORDERS, a, note="same order number again")
    call("GET", ORDERS + "/client_order_id/" + run + "a")
    opened("one waiting")
    call(
        "PUT",
        ORDERS,
        {"id": r.get("id"), "product_id": pid, "limit_price": px(last * 0.96)},
        note="move price",
    )
    call(
        "PUT",
        ORDERS + "/bracket",
        {
            "id": r.get("id"),
            "product_id": pid,
            "bracket_stop_loss_price": px(last * 0.94),
            "bracket_take_profit_price": px(last * 1.04),
            "bracket_stop_trigger_method": "mark_price",
        },
        note="move its stop and target",
    )
    call(
        "PUT",
        ORDERS + "/bracket",
        {"id": r.get("id"), "product_id": pid, "bracket_take_profit_price": px(last * 1.05)},
        note="only the target given: is the stop kept?",
    )
    call("GET", ORDERS + "/client_order_id/" + run + "a", note="after moves")
    call("DELETE", ORDERS, {"id": r.get("id"), "product_id": pid}, note="cancel")
    call("DELETE", ORDERS, {"id": r.get("id"), "product_id": pid}, note="cancel twice")
    call("GET", ORDERS + "/client_order_id/" + run + "a", note="after cancel")
    call(
        "POST",
        ORDERS,
        {
            "product_id": pid,
            "size": 100000000,
            "side": "buy",
            "order_type": "limit_order",
            "limit_price": px(last * 0.97),
            "client_order_id": run + "big",
        },
        note="far too big",
    )
    call(
        "POST",
        ORDERS,
        {
            "product_id": pid,
            "size": 20000,
            "side": "buy",
            "order_type": "limit_order",
            "limit_price": px(last * 0.97),
            "client_order_id": run + "big2",
        },
        note="big",
    )
    call(
        "POST",
        ORDERS,
        {
            "product_id": pid,
            "size": 1,
            "side": "buy",
            "order_type": "limit_order",
            "limit_price": str(round(last * 0.97, 0) + 0.3),
            "client_order_id": run + "tick",
        },
        note="off the price step",
    )
    s = (
        call(
            "POST",
            ORDERS,
            {
                "product_id": pid,
                "size": 1,
                "side": "buy",
                "order_type": "limit_order",
                "stop_order_type": "stop_loss_order",
                "stop_price": px(last * 1.02),
                "limit_price": px(last * 1.025),
                "stop_trigger_method": "last_traded_price",
                "client_order_id": run + "s",
                "bracket_stop_loss_price": px(last * 1.0),
            },
            note="stop entry",
        ).get("result")
        or {}
    )
    opened("stop entry waiting")
    call(
        "PUT",
        ORDERS,
        {
            "id": s.get("id"),
            "product_id": pid,
            "stop_price": px(last * 1.03),
            "limit_price": px(last * 1.035),
        },
        note="move stop entry",
    )
    call("DELETE", ORDERS, {"id": s.get("id"), "product_id": pid})
    call(
        "POST",
        ORDERS,
        {
            "product_id": pid,
            "size": 3,
            "side": "buy",
            "order_type": "limit_order",
            "limit_price": px(last * 1.01),
            "time_in_force": "ioc",
            "client_order_id": run + "n",
        },
        note="buy now",
    )
    time.sleep(1)
    call("GET", ORDERS + "/client_order_id/" + run + "n", note="after buy now")
    positions("long 3")
    call(
        "POST",
        ORDERS + "/bracket",
        {
            "product_id": pid,
            "stop_loss_order": {"order_type": "market_order", "stop_price": px(last * 0.95)},
            "bracket_stop_trigger_method": "mark_price",
        },
        note="stop on the position",
    )
    kids = opened("stop resting")
    call(
        "POST",
        ORDERS + "/bracket",
        {
            "product_id": pid,
            "take_profit_order": {"order_type": "market_order", "stop_price": px(last * 1.04)},
            "bracket_stop_trigger_method": "mark_price",
        },
        note="then a target",
    )
    kids = opened("both resting")
    for k in kids:
        call(
            "PUT",
            ORDERS,
            {"id": k["id"], "product_id": pid, "stop_price": px(float(k["stop_price"]) + 20)},
            note="move " + str(k.get("stop_order_type")),
        )
    call(
        "POST",
        f"/v2/products/{pid}/orders/leverage",
        {"leverage": 20},
        note="leverage with a position open",
    )
    positions("after leverage change")
    if kids:
        call("DELETE", ORDERS, {"id": kids[0]["id"], "product_id": pid}, note="remove one")
        opened("one left")
    call(
        "POST",
        ORDERS,
        {
            "product_id": pid,
            "size": 1,
            "side": "sell",
            "order_type": "market_order",
            "reduce_only": True,
            "client_order_id": run + "c1",
        },
        note="close one",
    )
    time.sleep(1)
    positions("long 2")
    opened("sizes follow?")
    call(
        "POST",
        ORDERS,
        {
            "product_id": pid,
            "size": 5,
            "side": "sell",
            "order_type": "market_order",
            "reduce_only": True,
            "client_order_id": run + "c2",
        },
        note="close more than held",
    )
    time.sleep(1)
    positions("flat")
    opened("leftover?")
    call("GET", ORDERS + "/client_order_id/" + run + "c2")
    call(
        "POST",
        ORDERS,
        {
            "product_id": pid,
            "size": 1,
            "side": "sell",
            "order_type": "market_order",
            "reduce_only": True,
            "client_order_id": run + "c3",
        },
        note="reduce with nothing held",
    )
    call("GET", "/v2/fills", query={"page_size": 6})
    call("GET", "/v2/wallet/transactions", query={"page_size": 12})
    call("GET", ORDERS + "/history", query={"page_size": 5})
    call("GET", "/v2/wallet/balances", note="end")
finally:
    # Only what this run made: BTCUSD was empty when it began.
    for k in opened("clean up"):
        call("DELETE", ORDERS, {"id": k["id"], "product_id": pid}, note="clean up")
    for p in positions("clean up").get("result") or []:
        n = int(float(p.get("size") or 0))
        if n and p.get("product_id") == pid:
            call(
                "POST",
                ORDERS,
                {
                    "product_id": pid,
                    "size": abs(n),
                    "side": "sell" if n > 0 else "buy",
                    "order_type": "market_order",
                    "reduce_only": True,
                    "client_order_id": run + "z",
                },
                note="clean up",
            )
    if was:
        call(
            "POST",
            f"/v2/products/{pid}/orders/leverage",
            {"leverage": was},
            note="leverage put back",
        )
    time.sleep(1)
    positions("clean")
    opened("clean")
print("done")
