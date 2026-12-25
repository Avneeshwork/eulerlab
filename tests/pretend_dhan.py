"""A pretend Dhan for the option tests: a chain priced by Black-76, an account, and
orders that fill only when the test says so."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from eulerlab.live.options import Contract
from eulerlab.master.derivatives import Right
from eulerlab.options.iv import black76_price
from eulerlab.structures.value import years_left

EXPIRY = "2026-12-29"
STRIKES = [25_000.0 + 50 * i for i in range(41)]


def contracts() -> dict[str, Contract]:
    out = {
        "IDX:NIFTY": Contract(13, "IDX_I", "INDEX", 1),
        "NSE:TCS": Contract(11_536, "NSE_EQ", "ES", 1, 0.1),
    }
    number = 40_000
    for name, kind, expiry in (
        ("NIFTY", "OPTIDX", EXPIRY),
        ("NIFTY", "OPTIDX", "2027-01-25"),
        ("TCS", "OPTSTK", EXPIRY),
    ):
        for strike in STRIKES:
            for right in ("CE", "PE"):
                number += 1
                key = f"OPT:{name}:{expiry}:{strike:g}:{right}"
                out[key] = Contract(number, "NSE_FNO", kind, 65, 0.05, 1756)
    return out


def key(strike: float, right: str, name: str = "NIFTY", expiry: str = EXPIRY) -> str:
    return f"OPT:{name}:{expiry}:{strike:g}:{right}"


class PretendDhan:
    """Answers `DhanClient` in the shapes of Dhan's own documents (research 311)."""

    def __init__(self, at: datetime, level: float = 26_000.0, vol: float = 0.12) -> None:
        self.at, self.level, self.vol = at, level, vol
        self.gap = 0.5
        self.no_offers: set[str] = set()
        """Contracts nobody will buy or sell just now."""
        self.contracts = contracts()
        self.orders: list[dict[str, Any]] = []
        self.netted: dict[int, int] = {}
        self.fill = True
        self.refuse: set[str] = set()
        """Contracts whose orders Dhan refuses."""
        self.silent = False
        """The order arrives, and the answer does not."""
        self.late = False
        """The position list has not caught up."""
        self.margin = 90_000.0
        self.free = 500_000.0
        self.address = "203.0.113.7"
        self.asked: list[tuple[str, str, Any]] = []

    def price(self, name: str) -> float:
        _, _, expiry, strike, right = name.split(":")
        years = years_left(datetime.fromisoformat(expiry).date(), self.at)
        return black76_price(
            forward=self.level,
            strike=float(strike),
            years=years,
            vol=self.vol,
            discount=1.0,
            right=Right(right),
        )

    def _side(self, name: str) -> dict[str, Any]:
        middle = max(0.05, round(self.price(name) / 0.05) * 0.05)
        dead = name in self.no_offers
        return {
            "last_price": round(middle, 2),
            "top_bid_price": 0 if dead else round(max(0.05, middle - self.gap / 2), 2),
            "top_bid_quantity": 0 if dead else 6500,
            "top_ask_price": 0 if dead else round(middle + self.gap / 2, 2),
            "top_ask_quantity": 0 if dead else 6500,
            "oi": 65_000 + int(float(name.split(":")[3])) % 7 * 6_500,
            "previous_oi": 60_000,
            "volume": 130_000,
            "previous_close_price": round(middle * 1.1, 2),
            "security_id": self.contracts[name].security_id,
        }

    def chain(self, body: dict[str, Any]) -> dict[str, Any]:
        on = "NIFTY" if body["UnderlyingScrip"] == 13 else "TCS"
        rows = {
            f"{s:.6f}": {
                r.lower(): self._side(f"OPT:{on}:{body['Expiry']}:{s:g}:{r}") for r in ("CE", "PE")
            }
            for s in STRIKES
        }
        return {"data": {"last_price": self.level, "oc": rows}, "status": "success"}

    def send(
        self, method: str, address: str, _headers: dict[str, str], raw: bytes | None
    ) -> tuple[int, str]:
        path = address.partition("/v2")[2]
        body = json.loads(raw) if raw else None
        self.asked.append((method, path, body))
        status, answer = self._answer(method, path, body)
        return status, json.dumps(answer)

    def _answer(self, method: str, path: str, body: Any) -> tuple[int, Any]:
        if path == "/optionchain":
            return 200, self.chain(body)
        if path == "/margincalculator/multi":
            return 200, {"total_margin": str(self.margin), "hedge_benefit": ""}
        if path == "/fundlimit":
            return 200, {"availabelBalance": self.free}
        if path == "/ip/getIP":
            return 200, {"primaryIP": self.address}
        if path == "/positions":
            return 200, [
                {"securityId": str(n), "exchangeSegment": "NSE_FNO", "netQty": q}
                for n, q in self.netted.items()
                if not self.late
            ]
        if path == "/orders" and method == "GET":
            return 200, self.orders
        if path == "/orders":
            return self._take(body)
        if method == "DELETE":
            row = next(o for o in self.orders if o["orderId"] == path.rpartition("/")[2])
            row["orderStatus"] = "CANCELLED"
            return 200, {"orderId": row["orderId"], "orderStatus": "CANCELLED"}
        raise AssertionError(path)

    def _take(self, body: dict[str, Any]) -> tuple[int, Any]:
        number = int(body["securityId"])
        name = next(k for k, c in self.contracts.items() if c.security_id == number)
        if name in self.refuse:
            return 400, {"errorCode": "DH-906", "errorMessage": "margin shortfall"}
        row = {
            **body,
            "orderId": str(1000 + len(self.orders)),
            "orderStatus": "TRADED" if self.fill else "PENDING",
            "filledQty": body["quantity"] if self.fill else 0,
            "averageTradedPrice": body["price"] if self.fill else 0,
        }
        self.orders.append(row)
        if self.fill:
            way = 1 if body["transactionType"] == "BUY" else -1
            self.netted[number] = self.netted.get(number, 0) + way * body["quantity"]
        if self.silent:
            raise TimeoutError
        return 200, {"orderId": row["orderId"], "orderStatus": row["orderStatus"]}
