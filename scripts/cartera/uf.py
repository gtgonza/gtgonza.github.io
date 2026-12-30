"""Serie de UF desde mindicador.cl, con reintentos por año."""

from __future__ import annotations

import time
from typing import Any

import requests

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; cartera-ggm/1.0)"}


def fetch_uf_year(year: int) -> list[dict[str, Any]]:
    url = f"https://mindicador.cl/api/uf/{year}"
    last_error = None
    for attempt in range(4):
        try:
            response = requests.get(url, headers=HEADERS, timeout=90)
            if response.status_code == 200:
                payload = response.json()
                rows = []
                for item in payload.get("serie") or []:
                    fecha = str(item.get("fecha") or "")[:10]
                    valor = item.get("valor")
                    if fecha and valor:
                        rows.append({"date": fecha, "value": float(valor)})
                rows.sort(key=lambda r: r["date"])
                return rows
            last_error = RuntimeError(f"HTTP {response.status_code}")
        except Exception as exc:  # noqa: BLE001
            last_error = exc
        time.sleep(1.5 * (attempt + 1))
    print(f"UF {year}: {last_error}")
    return []


def fetch_uf_history(start_year: int, end_year: int) -> dict[str, Any]:
    by_date = {}
    for year in range(start_year, end_year + 1):
        for row in fetch_uf_year(year):
            by_date[row["date"]] = row["value"]
        time.sleep(0.25)
    dates = sorted(by_date)
    year_end = {}
    for day in dates:
        year_end[int(day[:4])] = by_date[day]
    return {
        "source": "mindicador.cl",
        "dates": dates,
        "values": [by_date[d] for d in dates],
        "year_end": {str(k): v for k, v in sorted(year_end.items())},
        "last_date": dates[-1] if dates else None,
        "last_value": by_date[dates[-1]] if dates else None,
    }


def uf_on_year_end(uf: dict[str, Any], year: int) -> float | None:
    table = uf.get("year_end") or {}
    if str(year) in table:
        return float(table[str(year)])
    years = sorted(int(y) for y in table)
    prior = [y for y in years if y <= year]
    if not prior:
        return None
    return float(table[str(prior[-1])])
