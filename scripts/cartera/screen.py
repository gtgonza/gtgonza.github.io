"""Filtros de dividendo-crecimiento y precio máximo de compra."""

from __future__ import annotations

from typing import Any

from util import cagr, median, safe_div, to_float
from uf import uf_on_year_end


def _annual_map(rows: list[dict[str, Any]]) -> dict[int, dict[str, Any]]:
    out = {}
    for row in rows:
        if row.get("kind") != "annual":
            continue
        year = int(str(row.get("period_end") or "0")[:4])
        if year:
            out[year] = row
    return out


def _to_clp(value: float | None, currency: str | None, fx: float | None) -> float | None:
    if value is None:
        return None
    if (currency or "CLP").upper() == "USD":
        if not fx:
            return None
        return value * fx
    return value


def dividend_cagr(annual_div: list[dict[str, Any]], uf: dict[str, Any], years: int = 10) -> dict[str, Any]:
    series = [(row["year"], row["dps_ordinary"]) for row in annual_div if row.get("dps_ordinary")]
    series = [(y, v) for y, v in series if v and v > 0]
    if len(series) < 2:
        return {"nominal": None, "real": None, "from": None, "to": None, "n": len(series)}
    end_year, end_dps = series[-1]
    target = end_year - min(years, end_year - series[0][0])
    start_candidates = [pair for pair in series if pair[0] <= target]
    start_year, start_dps = start_candidates[-1] if start_candidates else series[0]
    span = end_year - start_year
    nominal = cagr(start_dps, end_dps, span)
    uf_start = uf_on_year_end(uf, start_year)
    uf_end = uf_on_year_end(uf, end_year)
    real = None
    if uf_start and uf_end and start_dps and end_dps:
        real = cagr(start_dps / uf_start, end_dps / uf_end, span)
    return {
        "nominal": None if nominal is None else round(nominal, 6),
        "real": None if real is None else round(real, 6),
        "from": start_year,
        "to": end_year,
        "n": len(series),
        "span": span,
    }


def latest_metrics(stock: dict[str, Any], prices: dict[str, Any], financials: dict[str, Any], divs: dict[str, Any], uf: dict[str, Any], fx_last: float | None) -> dict[str, Any]:
    annual = _annual_map(financials.get("annual") or [])
    years = sorted(annual)
    last_fin = annual[years[-1]] if years else None
    price = to_float(prices.get("last_close"))
    shares = None
    if last_fin:
        shares = to_float(last_fin.get("shares"))
    shares = shares or to_float(financials.get("shares_outstanding")) or to_float(prices.get("shares_outstanding"))
    currency = (last_fin or {}).get("currency") or financials.get("currency") or "CLP"
    fx = fx_last if (currency or "").upper() == "USD" else 1.0

    ni = _to_clp(to_float((last_fin or {}).get("net_income_parent") or (last_fin or {}).get("net_income")), currency, fx)
    equity = _to_clp(to_float((last_fin or {}).get("equity_parent") or (last_fin or {}).get("equity")), currency, fx)
    ebitda = _to_clp(to_float((last_fin or {}).get("ebitda")), currency, fx)
    debt = _to_clp(to_float((last_fin or {}).get("debt")), currency, fx)
    cash = _to_clp(to_float((last_fin or {}).get("cash")), currency, fx)
    fcf = _to_clp(to_float((last_fin or {}).get("fcf")), currency, fx)
    revenue = _to_clp(to_float((last_fin or {}).get("revenue")), currency, fx)

    eps = safe_div(ni, shares)
    reported_eps = _to_clp(to_float((last_fin or {}).get("eps_reported")), currency, fx)
    if reported_eps and reported_eps > 0 and (eps is None or abs(eps - reported_eps) / reported_eps > 0.25):
        eps = reported_eps
    bvps = safe_div(equity, shares)
    pe = safe_div(price, eps) if eps and eps > 0 else None
    pb = safe_div(price, bvps) if bvps and bvps > 0 else None
    roe = safe_div(ni, equity)
    net_debt = None if debt is None or cash is None else debt - cash
    nd_ebitda = safe_div(net_debt, ebitda) if ebitda and ebitda > 0 else None
    market_cap = None if price is None or not shares else price * shares
    ev = None if market_cap is None or net_debt is None else market_cap + net_debt
    ev_ebitda = safe_div(ev, ebitda) if ebitda and ebitda > 0 else None

    fcf_years = []
    for year in years[-5:]:
        row = annual[year]
        fx_y = fx
        fcf_y = _to_clp(to_float(row.get("fcf")), row.get("currency") or currency, fx_y)
        fcf_years.append({"year": year, "fcf": fcf_y, "positive": None if fcf_y is None else fcf_y > 0})
    fcf_obs = [r for r in fcf_years if r["positive"] is not None]
    fcf_pos = sum(1 for r in fcf_obs if r["positive"])

    norm = divs.get("normalized") or {}
    dps = to_float(norm.get("dps"))
    yield_now = safe_div(dps, price)
    payout = None
    # El dividendo de un año suele pagarse contra la utilidad del ejercicio anterior.
    eeff_year = years[-1] if years else None
    if eeff_year:
        ni_div = _to_clp(
            to_float(annual[eeff_year].get("net_income_parent") or annual[eeff_year].get("net_income")),
            annual[eeff_year].get("currency") or currency,
            fx,
        )
        shares_y = to_float(annual[eeff_year].get("shares")) or shares
        eps_div = safe_div(ni_div, shares_y)
        reported_div = _to_clp(to_float(annual[eeff_year].get("eps_reported")), annual[eeff_year].get("currency") or currency, fx)
        if reported_div and reported_div > 0 and (eps_div is None or abs(eps_div - reported_div) / reported_div > 0.25):
            eps_div = reported_div
        dps_for_payout = None
        for row in divs.get("annual") or []:
            if row["year"] == eeff_year:
                dps_for_payout = row.get("dps_ordinary")
        if dps_for_payout is None:
            dps_for_payout = dps
        payout = safe_div(dps_for_payout, eps_div) if eps_div and eps_div > 0 else None

    cover = None
    if fcf is not None and dps and shares:
        cover = safe_div(fcf, dps * shares)

    growth = dividend_cagr(divs.get("annual") or [], uf)
    volumes = [v for v in (prices.get("volume") or [])[-20:] if v]
    liquidity = {
        "median_volume_20d": median([float(v) for v in volumes]) if volumes else None,
        "sessions_with_volume_20d": len(volumes),
        "note": "La liquidez se muestra solo como información; no entra al filtro.",
    }
    return {
        "price": price,
        "price_date": prices.get("last_date"),
        "shares": shares,
        "currency_eeff": currency,
        "fx_used": fx_last if (currency or "").upper() == "USD" else None,
        "revenue": revenue,
        "ebitda": ebitda,
        "net_income": ni,
        "equity": equity,
        "fcf": fcf,
        "debt": debt,
        "cash": cash,
        "net_debt": net_debt,
        "net_debt_ebitda": None if nd_ebitda is None else round(nd_ebitda, 4),
        "eps": eps,
        "bvps": bvps,
        "pe": None if pe is None else round(pe, 4),
        "pb": None if pb is None else round(pb, 4),
        "ev_ebitda": None if ev_ebitda is None else round(ev_ebitda, 4),
        "market_cap": market_cap,
        "roe": None if roe is None else round(roe, 6),
        "last_eeff_date": max(
            [r.get("period_end") for r in (financials.get("annual") or []) + (financials.get("quarterly") or []) if r.get("period_end")]
            or [None]
        ),
        "dps_norm": dps,
        "yield_norm": None if yield_now is None else round(yield_now, 6),
        "payout": None if payout is None else round(payout, 6),
        "fcf_cover": None if cover is None else round(cover, 4),
        "fcf_positive_years": fcf_pos,
        "fcf_observed_years": len(fcf_obs),
        "fcf_years": fcf_years,
        "dividend_cagr": growth,
        "liquidity": liquidity,
        "last_eeff_year": years[-1] if years else None,
        "eeff_source": (last_fin or {}).get("source") or financials.get("source"),
    }


def evaluate(stock: dict[str, Any], metrics: dict[str, Any], filters: dict[str, Any], notes: dict[str, Any]) -> dict[str, Any]:
    kind = stock.get("kind") or "operating"
    reasons_fail = []
    reasons_pass = []
    missing = []

    if not stock.get("active", True):
        reasons_fail.append("La acción ya no cotiza; se conserva solo como antecedente.")
    if not stock.get("eligible", True) or kind == "special":
        note = (notes.get(stock["ticker"]) or {}).get("nota")
        reasons_fail.append(note or "Queda fuera del filtro por defecto: situación especial, concesión o tesis que no calza con comprar y mantener 30 años.")

    def need(value, label):
        if value is None:
            missing.append(label)
            return False
        return True

    # Deuda
    if kind == "operating":
        nd = metrics.get("net_debt_ebitda")
        if not need(nd, "deuda neta / EBITDA"):
            reasons_fail.append("Falta deuda neta / EBITDA; no se imputa un valor.")
        else:
            if nd > filters["discard_net_debt_ebitda"]:
                reasons_fail.append(f"Deuda neta / EBITDA de {nd:.2f}x: sobre 4x se descarta.")
            elif nd > filters["max_net_debt_ebitda"]:
                reasons_fail.append(f"Deuda neta / EBITDA de {nd:.2f}x: el máximo del filtro es {filters['max_net_debt_ebitda']:.1f}x.")
            else:
                reasons_pass.append(
                    "Caja neta: la empresa tiene más caja que deuda." if nd < 0 else f"Deuda neta / EBITDA de {nd:.2f}x, dentro del máximo de {filters['max_net_debt_ebitda']:.1f}x."
                )
        fcf_obs = metrics.get("fcf_observed_years") or 0
        fcf_pos = metrics.get("fcf_positive_years") or 0
        if fcf_obs < filters["fcf_lookback_years"]:
            missing.append("flujo libre de 5 años")
            reasons_fail.append("No hay cinco años de flujo libre observados.")
        elif fcf_pos < filters["min_fcf_positive_years"]:
            reasons_fail.append(f"Flujo libre positivo en {fcf_pos} de {fcf_obs} años; se piden al menos {filters['min_fcf_positive_years']}.")
        else:
            reasons_pass.append(f"Flujo libre positivo en {fcf_pos} de los últimos {fcf_obs} años.")
        cover = metrics.get("fcf_cover")
        if not need(cover, "cobertura del dividendo con flujo libre"):
            reasons_fail.append("No se puede medir si el flujo libre cubre el dividendo.")
        elif cover < filters["min_fcf_dividend_cover"]:
            reasons_fail.append(f"El flujo libre cubre {cover:.2f} veces el dividendo; se pide al menos {filters['min_fcf_dividend_cover']:.1f}x.")
        else:
            reasons_pass.append(f"El flujo libre cubre {cover:.2f} veces el dividendo.")
    else:
        reasons_pass.append("Banco, AFP o holding: no se usa deuda neta / EBITDA; se miran rentabilidad, payout y dividendo.")

    # Comunes
    roe = metrics.get("roe")
    if not need(roe, "ROE"):
        reasons_fail.append("Falta ROE.")
    elif roe < filters["min_roe"]:
        reasons_fail.append(f"ROE de {roe*100:.1f}%: el mínimo es {filters['min_roe']*100:.0f}%.")
    else:
        reasons_pass.append(f"ROE de {roe*100:.1f}%.")

    pe = metrics.get("pe")
    if not need(pe, "P/U"):
        reasons_fail.append("Falta P/U o la utilidad no es positiva.")
    elif pe > filters["max_pe"]:
        reasons_fail.append(f"P/U de {pe:.1f}x: el máximo de referencia es {filters['max_pe']:.0f}x.")
    else:
        reasons_pass.append(f"P/U de {pe:.1f}x.")

    yld = metrics.get("yield_norm")
    if not need(yld, "dividendo normalizado"):
        reasons_fail.append("No hay dividendo normalizado suficiente.")
    elif yld < filters["min_yield"]:
        reasons_fail.append(f"Rentabilidad normalizada de {yld*100:.1f}%: el mínimo es {filters['min_yield']*100:.0f}%.")
    else:
        reasons_pass.append(f"Rentabilidad normalizada de {yld*100:.1f}% sobre el dividendo prudente.")

    payout = metrics.get("payout")
    if not need(payout, "payout"):
        reasons_fail.append("Falta payout.")
    elif payout < filters["min_payout"] or payout > filters["max_payout"]:
        reasons_fail.append(f"Payout de {payout*100:.0f}%: se busca un rango {filters['min_payout']*100:.0f}–{filters['max_payout']*100:.0f}%.")
    else:
        reasons_pass.append(f"Payout de {payout*100:.0f}%, dentro de 40–80%.")

    growth = metrics.get("dividend_cagr") or {}
    if (growth.get("n") or 0) < filters["min_dividend_years"]:
        missing.append("historia de dividendos")
        reasons_fail.append("Historia de dividendos demasiado corta para un horizonte de 30 años.")
    elif filters.get("require_non_negative_real_cagr") and growth.get("real") is not None and growth["real"] < 0:
        reasons_fail.append(f"El dividendo real (ajustado por UF) cayó {growth['real']*100:.1f}% anual entre {growth.get('from')} y {growth.get('to')}.")
    elif growth.get("real") is None:
        missing.append("crecimiento real del dividendo")
        reasons_fail.append("No se pudo calcular el crecimiento real del dividendo.")
    else:
        reasons_pass.append(
            f"Dividendo real {growth['real']*100:.1f}% anual y nominal {((growth.get('nominal') or 0)*100):.1f}% entre {growth.get('from')} y {growth.get('to')}."
        )

    passes = len(reasons_fail) == 0
    dps = metrics.get("dps_norm")
    price = metrics.get("price")
    max_entry = None
    yield_price = None
    if passes and dps and filters["required_yield"] > 0:
        yield_price = dps / filters["required_yield"]
        max_entry = yield_price * (1.0 - filters["extra_margin"])

    if not passes:
        verdict = "No calza"
    elif price is not None and max_entry is not None and price <= max_entry:
        verdict = "COMPRAR"
    else:
        verdict = "En seguimiento"

    sentence = _sentence(stock, verdict, metrics, max_entry, reasons_fail, reasons_pass)
    return {
        "passes_filters": passes,
        "verdict": verdict,
        "max_entry_price": None if max_entry is None else round(max_entry, 4),
        "yield_price": None if yield_price is None else round(yield_price, 4),
        "price_vs_max": None if price is None or not max_entry else round(price / max_entry - 1.0, 6),
        "reasons_fail": reasons_fail,
        "reasons_pass": reasons_pass,
        "missing": missing,
        "sentence": sentence,
    }


def _sentence(stock, verdict, metrics, max_entry, reasons_fail, reasons_pass) -> str:
    name = stock.get("name") or stock["ticker"]
    price = metrics.get("price")
    if verdict == "COMPRAR":
        return (
            f"{name} pasa los filtros y el precio actual"
            + (f" (${price:,.2f})" if price is not None else "")
            + f" está en o bajo el máximo de compra"
            + (f" (${max_entry:,.2f})." if max_entry is not None else ".")
        )
    if verdict == "En seguimiento":
        return (
            f"{name} pasa los filtros, pero el precio actual"
            + (f" (${price:,.2f})" if price is not None else "")
            + " está sobre el máximo de compra"
            + (f" (${max_entry:,.2f})." if max_entry is not None else ".")
            + " Se espera un mejor precio; no hay señal de venta."
        )
    why = reasons_fail[0] if reasons_fail else "No cumple el filtro por defecto."
    return f"{name} no calza hoy: {why}"
