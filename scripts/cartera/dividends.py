"""Dividendos por acción desde Yahoo, con marcas de pagos eventuales o sospechosos."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

import yfinance as yf

from util import median, to_float


def fetch_dividends(yahoo: str) -> list[dict[str, Any]]:
    try:
        series = yf.Ticker(yahoo).dividends
    except Exception:
        return []
    if series is None or len(series) == 0:
        return []
    rows = []
    for idx, value in series.items():
        amount = to_float(value)
        if amount is None or amount <= 0:
            continue
        rows.append({"date": idx.strftime("%Y-%m-%d"), "amount": round(amount, 6), "year": int(idx.year)})
    return rows


def annualize(dividends: list[dict[str, Any]], last_price: float | None) -> dict[str, Any]:
    by_year: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for row in dividends:
        by_year[row["year"]].append(row)

    payments = [row["amount"] for row in dividends]
    typical = median(payments) or 0.0
    flagged = []
    annual = []
    for year in sorted(by_year):
        items = by_year[year]
        ordinary = 0.0
        eventual = 0.0
        details = []
        for item in items:
            suspect = False
            reasons = []
            if last_price and item["amount"] > last_price:
                suspect = True
                reasons.append("el pago supera el precio de la acción; dato probablemente erróneo")
            elif typical and item["amount"] > max(typical * 3.5, typical + 1e-9) and item["amount"] > (last_price or 0) * 0.08:
                suspect = True
                reasons.append("pago muy superior a la mediana histórica; posible eventual o extraordinario")
            rec = {
                "date": item["date"],
                "amount": item["amount"],
                "eventual": suspect,
                "reasons": reasons,
            }
            details.append(rec)
            if suspect:
                eventual += item["amount"]
                flagged.append(rec)
            else:
                ordinary += item["amount"]
        annual.append(
            {
                "year": year,
                "dps_total": round(ordinary + eventual, 6),
                "dps_ordinary": round(ordinary, 6),
                "dps_eventual": round(eventual, 6) if eventual else 0.0,
                "payments": details,
            }
        )
    return {"annual": annual, "flagged": flagged, "n_payments": len(dividends)}


def normalized_dps(annual: list[dict[str, Any]], asof_year: int) -> dict[str, Any]:
    ordinary = {row["year"]: row["dps_ordinary"] for row in annual if row.get("dps_ordinary")}
    last_year = asof_year if asof_year in ordinary else (max(ordinary) if ordinary else None)
    if last_year is None:
        return {"dps": None, "last_year": None, "median_3y": None, "years_used": []}
    window_years = [y for y in (last_year - 2, last_year - 1, last_year) if y in ordinary]
    med = median([ordinary[y] for y in window_years])
    last = ordinary.get(last_year)
    if last is None or med is None:
        dps = last if last is not None else med
    else:
        dps = min(last, med)
    return {
        "dps": None if dps is None else round(dps, 6),
        "last_year": last_year,
        "last_ordinary": last,
        "median_3y": None if med is None else round(med, 6),
        "years_used": window_years,
    }
