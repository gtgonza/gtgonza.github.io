"""Dividendos pagados según la consulta pública de la CMF."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

import requests

GRID_URL = "https://www.cmfchile.cl/institucional/estadisticas/acc_dividendos1grid.php?lang=es"
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "Mozilla/5.0", "Accept-Language": "es-CL,es;q=0.9"})

# CMF: 1 provisorio, 2 definitivo mínimo obligatorio, 3 adicional o eventual.
ORDINARY_TYPES = {"1", "2"}
EXTRA_TYPES = {"3"}


def _col(html: str, label: str) -> list[str]:
    match = re.search(r"\{c:\[\{v:'" + re.escape(label) + r"'\}(.*?)\]\}", html)
    if not match:
        return []
    values = re.findall(r"\{v:('(?:\\'|[^'])*'|[^,}]+)", match.group(0))
    out = []
    for raw in values[1:]:
        raw = raw.strip()
        if raw.startswith("'"):
            raw = raw.strip("'").strip()
        out.append(raw)
    return out


def _iso(day: str) -> str | None:
    try:
        return datetime.strptime(day.strip(), "%d/%m/%Y").strftime("%Y-%m-%d")
    except ValueError:
        return None


def fetch_cmf_dividends(rut: str, start_year: int, end_year: int) -> list[dict[str, Any]]:
    if not rut:
        return []
    data = {
        "sociedad[]": str(rut),
        "mes": "1",
        "anno": str(start_year),
        "mes2": "12",
        "anno2": str(end_year),
        "tipodiv": "0",
    }
    try:
        response = SESSION.post(GRID_URL, data=data, timeout=40)
        response.raise_for_status()
    except Exception:
        return []
    html = response.text
    dates = _col(html, "Fecha de pago dividendos")
    amounts = _col(html, "Dividendo por acción")
    types = _col(html, "Tipo de dividendo (1)")
    currencies = _col(html, "Moneda")
    numbers = _col(html, "Número de dividendo")
    rows = []
    for i, day in enumerate(dates):
        iso = _iso(day)
        try:
            amount = float(amounts[i])
        except (IndexError, ValueError):
            continue
        if not iso or amount <= 0:
            continue
        kind_code = types[i] if i < len(types) else ""
        currency = (currencies[i] if i < len(currencies) else "PESOS").upper()
        rows.append(
            {
                "date": iso,
                "amount": round(amount, 6),
                "year": int(iso[:4]),
                "cmf_type": kind_code,
                "currency": currency,
                "number": numbers[i] if i < len(numbers) else "",
                "source": "cmf",
            }
        )
    return rows


def kind_from_cmf(cmf_type: str | None) -> str | None:
    if cmf_type in ORDINARY_TYPES:
        return "provisorio" if cmf_type == "1" else "definitivo"
    if cmf_type in EXTRA_TYPES:
        return "adicional_o_eventual"
    return None
