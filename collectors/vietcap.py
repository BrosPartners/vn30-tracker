"""Gọi thẳng API công khai của Vietcap, thay cho vnstock (bị PyPI cách ly 24/09/2026).

Giữ đúng giao diện mà market_data.py đang dùng: Listing, Quote, Trading, Finance.
"""
from datetime import datetime, timedelta, timezone

import pandas as pd
import requests

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9,vi-VN;q=0.8,vi;q=0.7",
    "Content-Type": "application/json",
    "Referer": "https://trading.vietcap.com.vn/",
    "Origin": "https://trading.vietcap.com.vn/",
}
TRADING = "https://trading.vietcap.com.vn/api/"
COMPANY = "https://iq.vietcap.com.vn/api/iq-insight-service/v1/company/"


def _goi(url, **kwargs):
    r = requests.request("POST" if "json" in kwargs else "GET", url,
                         headers=HEADERS, timeout=30, **kwargs)
    r.raise_for_status()
    return r.json()


class Listing:
    def symbols_by_exchange(self) -> pd.DataFrame:
        rows = _goi(TRADING + "price/symbols/getAll")
        return pd.DataFrame({"symbol": [x["symbol"] for x in rows],
                             "exchange": [x["board"] for x in rows],
                             "type": [x["type"] for x in rows]})


class Quote:
    def __init__(self, symbol: str, **_):
        self.symbol = symbol

    def history(self, start: str, end: str, **_) -> pd.DataFrame:
        """Giá ngày, đơn vị nghìn đồng như vnstock."""
        sau_end = datetime.fromisoformat(end).replace(tzinfo=timezone.utc) + timedelta(days=1)
        data = _goi(TRADING + "chart/OHLCChart/gap-chart", json={
            "timeFrame": "ONE_DAY", "symbols": [self.symbol],
            "to": int(sau_end.timestamp()),
            "countBack": len(pd.bdate_range(start, end)) + 1,
        })
        if not data:
            return pd.DataFrame(columns=["time", "close", "volume"])
        d = data[0]
        df = pd.DataFrame({
            "time": pd.to_datetime([int(t) for t in d["t"]], unit="s"),
            "close": [c / 1000 for c in d["c"]],
            "volume": d["v"],
        })
        return df[(df["time"] >= start) & (df["time"] < sau_end.strftime("%Y-%m-%d"))]


class Trading:
    def __init__(self, **_):
        pass

    def price_board(self, symbols_list: list[str]) -> pd.DataFrame:
        rows = _goi(TRADING + "price/symbols/getList", json={"symbols": symbols_list})
        return pd.DataFrame([{
            "listing_symbol": x["listingInfo"]["symbol"],
            "listing_listed_share": x["listingInfo"].get("listedShare"),
            "listing_ref_price": x["listingInfo"].get("refPrice"),
            "match_match_price": (x.get("matchPrice") or {}).get("matchPrice"),
        } for x in rows])


class Finance:
    def __init__(self, symbol: str, **_):
        self.symbol = symbol

    def income_statement(self, period: str, **_) -> pd.DataFrame:
        """Chỉ dòng LNST cổ đông công ty mẹ (isa22). Cột kỳ mới nhất đứng đầu."""
        data = _goi(COMPANY + self.symbol + "/financial-statement",
                    params={"section": "INCOME_STATEMENT"})["data"]
        quy = period == "quarter"
        rows = sorted(data["quarters" if quy else "years"],
                      key=lambda r: (r["yearReport"], r["lengthReport"]), reverse=True)
        cot = {"item_id": "attributable_to_parent_company"}
        for r in rows:
            if r.get("isa22") is not None:
                ky = f"{r['yearReport']}-Q{r['lengthReport']}" if quy else str(r["yearReport"])
                cot[ky] = r["isa22"]
        return pd.DataFrame([cot]) if len(cot) > 1 else pd.DataFrame()
