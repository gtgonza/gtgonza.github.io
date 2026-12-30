"""Dividendos por acción desde Yahoo, con marcas de pagos eventuales o sospechosos."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

import yfinance as yf

from cmf_dividendos import kind_from_cmf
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


ORDINARY_KINDS = {"definitivo", "provisorio", "ordinario"}
EXTRA_KINDS = {"eventual", "extraordinario", "adicional", "adicional_o_eventual"}


def _close(a: float, b: float) -> bool:
    return abs(a - b) <= max(0.02, abs(b) * 0.01)


def _days(a: str, b: str) -> int:
    from datetime import datetime
    return abs((datetime.strptime(a, "%Y-%m-%d") - datetime.strptime(b, "%Y-%m-%d")).days)


def _recompute_annual(payments: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_year: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for pay in payments:
        by_year[int(pay["date"][:4])].append(pay)
    annual = []
    for year in sorted(by_year):
        ordinary = 0.0
        eventual = 0.0
        details = []
        for pay in sorted(by_year[year], key=lambda row: row["date"]):
            extra = pay.get("kind") in EXTRA_KINDS or bool(pay.get("eventual"))
            rec = dict(pay)
            rec["eventual"] = extra
            details.append(rec)
            if extra:
                eventual += float(pay["amount"])
            else:
                ordinary += float(pay["amount"])
        annual.append(
            {
                "year": year,
                "dps_total": round(ordinary + eventual, 6),
                "dps_ordinary": round(ordinary, 6),
                "dps_eventual": round(eventual, 6),
                "payments": details,
            }
        )
    return annual


def classify_dividends(
    yahoo_rows: list[dict[str, Any]],
    cmf_rows: list[dict[str, Any]],
    override: dict[str, Any] | None,
    last_price: float | None,
    asof: str,
) -> dict[str, Any]:
    """Arma la serie de pagos. CMF clasifica y completa; el override manda."""
    base = annualize(yahoo_rows, last_price)
    payments = []
    for row in base.get("annual") or []:
        for pay in row.get("payments") or []:
            payments.append(
                {
                    "date": pay["date"],
                    "amount": pay["amount"],
                    "kind": "extraordinario" if pay.get("eventual") else "ordinario",
                    "eventual": bool(pay.get("eventual")),
                    "reasons": list(pay.get("reasons") or []),
                    "source": "yahoo",
                }
            )

    used = set()
    for cmf in cmf_rows:
        if cmf.get("date") and cmf["date"] > asof:
            continue
        if (cmf.get("currency") or "PESOS") not in {"PESOS", "CLP", "$"}:
            continue
        match_i = None
        for i, pay in enumerate(payments):
            if i in used or not _close(float(pay["amount"]), float(cmf["amount"])):
                continue
            if _days(pay["date"], cmf["date"]) <= 25:
                match_i = i
                break
        kind = kind_from_cmf(cmf.get("cmf_type"))
        nearby = any(_days(pay["date"], cmf["date"]) <= 25 for pay in payments)
        yahoo_same_year = [float(pay["amount"]) for pay in payments if pay.get("source", "").startswith("yahoo") and pay["date"][:4] == cmf["date"][:4]]
        foreign_like = bool(yahoo_same_year) and float(cmf["amount"]) < 1 and max(yahoo_same_year) > float(cmf["amount"]) * 10
        if match_i is None and (nearby or foreign_like or float(cmf["amount"]) < 0.01):
            continue
        if match_i is None:
            payments.append(
                {
                    "date": cmf["date"],
                    "amount": cmf["amount"],
                    "kind": kind or "ordinario",
                    "eventual": kind in EXTRA_KINDS,
                    "reasons": ["pago registrado por la CMF y ausente en Yahoo"],
                    "source": "cmf",
                    "cmf_type": cmf.get("cmf_type"),
                    "number": cmf.get("number"),
                }
            )
        else:
            used.add(match_i)
            pay = payments[match_i]
            if kind:
                pay["kind"] = kind
                pay["eventual"] = kind in EXTRA_KINDS
                pay["reasons"] = [f"CMF tipo {cmf.get('cmf_type')}: {kind}"]
            pay["cmf_date"] = cmf["date"]
            pay["cmf_type"] = cmf.get("cmf_type")
            pay["number"] = cmf.get("number")
            pay["source"] = "yahoo+cmf"

    for item in (override or {}).get("payments") or []:
        amount = float(item["amount"])
        year = int(str(item.get("year") or item.get("date") or "0")[:4])
        matched = None
        for pay in payments:
            if int(pay["date"][:4]) != year:
                continue
            if item.get("date") and pay["date"] == item["date"]:
                matched = pay
                break
            if _close(float(pay["amount"]), amount):
                matched = pay
                break
        kind = item.get("kind") or "ordinario"
        if matched is None:
            payments.append(
                {
                    "date": item.get("date") or f"{year}-12-31",
                    "amount": amount,
                    "kind": kind,
                    "eventual": kind in EXTRA_KINDS,
                    "reasons": [item.get("note") or "override curado"],
                    "source": "override",
                    "number": item.get("number"),
                }
            )
        else:
            matched["kind"] = kind
            matched["eventual"] = kind in EXTRA_KINDS
            matched["amount"] = amount
            matched["reasons"] = [item.get("note") or "override curado"]
            matched["source"] = "override"
            if item.get("number"):
                matched["number"] = item["number"]

    annual = _recompute_annual(payments)
    flagged = [pay for row in annual for pay in row["payments"] if pay.get("eventual")]
    return {"annual": annual, "flagged": flagged, "n_payments": len(payments)}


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


def normalized_dps_total(annual: list[dict[str, Any]], asof_year: int) -> dict[str, Any]:
    totals = {row["year"]: row["dps_total"] for row in annual if row.get("dps_total")}
    fake = [{"year": year, "dps_ordinary": value} for year, value in totals.items()]
    return normalized_dps(fake, asof_year)
