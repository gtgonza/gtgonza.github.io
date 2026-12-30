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
    assets = _to_clp(to_float((last_fin or {}).get("assets")), currency, fx)
    operating_income = _to_clp(to_float((last_fin or {}).get("operating_income")), currency, fx)
    earnings_ex_encaje = _to_clp(to_float((last_fin or {}).get("earnings_ex_encaje")), currency, fx)
    commission_earnings = _to_clp(to_float((last_fin or {}).get("commission_earnings")), currency, fx)
    ltm = financials.get("afp_ltm") or {}
    if ltm.get("earnings_ex_encaje") is not None:
        earnings_ex_encaje = to_float(ltm.get("earnings_ex_encaje"))
        commission_earnings = to_float(ltm.get("commission_earnings") or ltm.get("earnings_ex_encaje"))
        if ltm.get("equity"):
            equity = to_float(ltm.get("equity"))
        if ltm.get("net_income"):
            ni = to_float(ltm.get("net_income"))
            last_fin = dict(last_fin or {})
            last_fin["eps_reported"] = None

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
    income_years = []
    for year in years[-5:]:
        row = annual[year]
        ni_y = _to_clp(to_float(row.get("net_income_parent") or row.get("net_income")), row.get("currency") or currency, fx)
        income_years.append({"year": year, "net_income": ni_y, "positive": None if ni_y is None else ni_y > 0})
    income_obs = [r for r in income_years if r["positive"] is not None]
    income_pos = sum(1 for r in income_obs if r["positive"])
    dividends_paid = _to_clp(to_float((last_fin or {}).get("dividends_paid")), currency, fx)
    if dividends_paid is not None:
        dividends_paid = abs(dividends_paid)
    earnings_cover = safe_div(ni, dividends_paid) if ni is not None and dividends_paid else None
    commission_cover = safe_div(commission_earnings, dividends_paid) if commission_earnings is not None and dividends_paid else None
    debt_equity = safe_div(debt, equity) if debt is not None and equity else None
    equity_assets = safe_div(equity, assets) if equity is not None and assets else None
    net_debt_equity = safe_div(net_debt, equity) if net_debt is not None and equity else None
    roe_ex_encaje = safe_div(earnings_ex_encaje, equity)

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
        "assets": assets,
        "operating_income": operating_income,
        "earnings_ex_encaje": earnings_ex_encaje,
        "commission_earnings": commission_earnings,
        "dividends_paid": dividends_paid,
        "earnings_cover": None if earnings_cover is None else round(earnings_cover, 4),
        "commission_cover": None if commission_cover is None else round(commission_cover, 4),
        "debt_equity": None if debt_equity is None else round(debt_equity, 4),
        "equity_assets": None if equity_assets is None else round(equity_assets, 4),
        "net_debt_equity": None if net_debt_equity is None else round(net_debt_equity, 4),
        "roe_ex_encaje": None if roe_ex_encaje is None else round(roe_ex_encaje, 6),
        "income_positive_years": income_pos,
        "income_observed_years": len(income_obs),
        "income_years": income_years,
        "dividend_cagr": growth,
        "liquidity": liquidity,
        "last_eeff_year": years[-1] if years else None,
        "eeff_source": (last_fin or {}).get("source") or financials.get("source"),
    }


def _band(filters: dict[str, Any]) -> float:
    return float(filters.get("near_miss_pct") or 0.10)


def _check(name: str, group: str, status: str, detail: str, **extra: Any) -> dict[str, Any]:
    row = {"name": name, "group": group, "status": status, "detail": detail}
    row.update(extra)
    return row


def evaluate(stock: dict[str, Any], metrics: dict[str, Any], filters: dict[str, Any], notes: dict[str, Any]) -> dict[str, Any]:
    kind = stock.get("kind") or "operating"
    band = _band(filters)
    checks: list[dict[str, Any]] = []
    missing: list[str] = []

    if not stock.get("active", True):
        checks.append(_check("Cotización", "quality", "fail", "La acción ya no cotiza; se conserva solo como antecedente."))
    if not stock.get("eligible", True) or kind == "special":
        note = (notes.get(stock["ticker"]) or {}).get("nota")
        checks.append(_check(
            "Tesis a 30 años",
            "quality",
            "fail",
            note or "Queda fuera del filtro por defecto: situación especial, concesión o tesis que no calza con comprar y mantener 30 años.",
        ))

    def missing_check(name: str, label: str, exempted: str | None = None, substitute: str | None = None) -> None:
        missing.append(label)
        checks.append(_check(name, "quality", "fail", f"Falta {label}; no se imputa un valor.", exempted=exempted, substitute=substitute))

    # Deuda o sustituto sectorial
    if kind == "operating":
        nd = metrics.get("net_debt_ebitda")
        limit = filters["max_net_debt_ebitda"]
        if nd is None:
            missing_check("Deuda neta / EBITDA", "deuda neta / EBITDA")
        elif nd > filters["discard_net_debt_ebitda"]:
            checks.append(_check("Deuda neta / EBITDA", "quality", "fail", f"Deuda neta / EBITDA de {nd:.2f}x: sobre 4x se descarta."))
        elif nd > limit * (1 + band):
            checks.append(_check("Deuda neta / EBITDA", "quality", "fail", f"Deuda neta / EBITDA de {nd:.2f}x: el máximo es {limit:.1f}x."))
        elif nd > limit:
            checks.append(_check("Deuda neta / EBITDA", "quality", "casi", f"Casi: deuda neta / EBITDA de {nd:.2f}x, apenas sobre el máximo de {limit:.1f}x."))
        else:
            text = "Caja neta: la empresa tiene más caja que deuda." if nd < 0 else f"Deuda neta / EBITDA de {nd:.2f}x, dentro del máximo de {limit:.1f}x."
            checks.append(_check("Deuda neta / EBITDA", "quality", "pass", text))
    elif kind == "bank":
        ratio = metrics.get("equity_assets")
        floor = filters["bank_min_equity_assets"]
        exempted = "Deuda neta / EBITDA"
        substitute = "Patrimonio / activos, porque en un banco los depósitos son financiamiento del negocio y el EBITDA no se lee igual."
        if ratio is None:
            missing_check("Patrimonio / activos", "patrimonio / activos", exempted, substitute)
        elif ratio < floor * (1 - band):
            checks.append(_check("Patrimonio / activos", "quality", "fail", f"Patrimonio / activos de {ratio*100:.1f}%: el mínimo bancario es {floor*100:.0f}%.", exempted=exempted, substitute=substitute))
        elif ratio < floor:
            checks.append(_check("Patrimonio / activos", "quality", "casi", f"Casi: patrimonio / activos de {ratio*100:.1f}%, apenas bajo el mínimo de {floor*100:.0f}%.", exempted=exempted, substitute=substitute))
        else:
            checks.append(_check("Patrimonio / activos", "quality", "pass", f"Patrimonio / activos de {ratio*100:.1f}%, sobre el mínimo de {floor*100:.0f}%.", exempted=exempted, substitute=substitute))
    elif kind == "afp":
        ratio = metrics.get("debt_equity")
        limit = filters["afp_max_debt_equity"]
        exempted = "Deuda neta / EBITDA"
        substitute = "Deuda financiera / patrimonio. Una AFP debe operar casi sin apalancamiento."
        if ratio is None:
            missing_check("Deuda / patrimonio", "deuda financiera / patrimonio", exempted, substitute)
        elif ratio > limit * (1 + band):
            checks.append(_check("Deuda / patrimonio", "quality", "fail", f"Deuda / patrimonio de {ratio*100:.1f}%: el máximo de una AFP es {limit*100:.0f}%.", exempted=exempted, substitute=substitute))
        elif ratio > limit:
            checks.append(_check("Deuda / patrimonio", "quality", "casi", f"Casi: deuda / patrimonio de {ratio*100:.1f}%, apenas sobre el máximo de {limit*100:.0f}%.", exempted=exempted, substitute=substitute))
        else:
            checks.append(_check("Deuda / patrimonio", "quality", "pass", f"Deuda / patrimonio de {ratio*100:.1f}%, dentro del máximo de {limit*100:.0f}%.", exempted=exempted, substitute=substitute))
    elif kind == "holding":
        ratio = metrics.get("net_debt_equity")
        limit = filters["holding_max_net_debt_equity"]
        exempted = "Deuda neta / EBITDA consolidada"
        substitute = "Deuda neta / patrimonio. El EBITDA consolidado mezcla filiales y no mide la holgura de la matriz."
        if ratio is None:
            missing_check("Deuda neta / patrimonio", "deuda neta / patrimonio", exempted, substitute)
        elif ratio > limit * (1 + band):
            checks.append(_check("Deuda neta / patrimonio", "quality", "fail", f"Deuda neta / patrimonio de {ratio:.2f}x: el máximo del holding es {limit:.2f}x.", exempted=exempted, substitute=substitute))
        elif ratio > limit:
            checks.append(_check("Deuda neta / patrimonio", "quality", "casi", f"Casi: deuda neta / patrimonio de {ratio:.2f}x, apenas sobre el máximo de {limit:.2f}x.", exempted=exempted, substitute=substitute))
        else:
            text = "Caja neta en el consolidado." if ratio < 0 else f"Deuda neta / patrimonio de {ratio:.2f}x, dentro del máximo de {limit:.2f}x."
            checks.append(_check("Deuda neta / patrimonio", "quality", "pass", text, exempted=exempted, substitute=substitute))

    # Flujo libre o sustituto
    if kind == "operating" or (kind == "holding" and (metrics.get("fcf_observed_years") or 0) >= filters["fcf_lookback_years"]):
        fcf_obs = metrics.get("fcf_observed_years") or 0
        fcf_pos = metrics.get("fcf_positive_years") or 0
        if fcf_obs < filters["fcf_lookback_years"]:
            missing_check("Flujo libre positivo", "flujo libre de 5 años")
        elif fcf_pos < filters["min_fcf_positive_years"]:
            checks.append(_check("Flujo libre positivo", "quality", "fail", f"Flujo libre positivo en {fcf_pos} de {fcf_obs} años; se piden al menos {filters['min_fcf_positive_years']}."))
        else:
            checks.append(_check("Flujo libre positivo", "quality", "pass", f"Flujo libre positivo en {fcf_pos} de los últimos {fcf_obs} años."))
        cover = metrics.get("fcf_cover")
        floor = filters["min_fcf_dividend_cover"]
        if cover is None:
            missing_check("Cobertura con flujo libre", "cobertura del dividendo con flujo libre")
        elif cover < floor * (1 - band):
            checks.append(_check("Cobertura con flujo libre", "quality", "fail", f"El flujo libre cubre {cover:.2f} veces el dividendo; se pide al menos {floor:.1f}x."))
        elif cover < floor:
            checks.append(_check("Cobertura con flujo libre", "quality", "casi", f"Casi: el flujo libre cubre {cover:.2f} veces el dividendo, apenas bajo {floor:.1f}x."))
        else:
            checks.append(_check("Cobertura con flujo libre", "quality", "pass", f"El flujo libre cubre {cover:.2f} veces el dividendo."))
    elif kind in {"bank", "holding"}:
        obs = metrics.get("income_observed_years") or 0
        pos = metrics.get("income_positive_years") or 0
        exempted = "Flujo libre positivo y cobertura con flujo libre"
        substitute = "Utilidad positiva en 4 de 5 años y dividendo cubierto al menos 1,2 veces por la utilidad. El flujo libre bancario o de holding no se lee como el de una empresa industrial."
        if obs < filters["fcf_lookback_years"]:
            missing_check("Utilidad positiva", "utilidad de 5 años", exempted, substitute)
        elif pos < filters["min_fcf_positive_years"]:
            checks.append(_check("Utilidad positiva", "quality", "fail", f"Utilidad positiva en {pos} de {obs} años; se piden al menos {filters['min_fcf_positive_years']}.", exempted=exempted, substitute=substitute))
        else:
            checks.append(_check("Utilidad positiva", "quality", "pass", f"Utilidad positiva en {pos} de los últimos {obs} años.", exempted=exempted, substitute=substitute))
        cover = metrics.get("earnings_cover")
        if cover is None and metrics.get("net_income") and metrics.get("dps_norm") and metrics.get("shares"):
            paid = metrics["dps_norm"] * metrics["shares"]
            cover = metrics["net_income"] / paid if paid else None
        floor = filters["min_earnings_dividend_cover"]
        if cover is None:
            missing_check("Cobertura con utilidad", "cobertura del dividendo con utilidad", exempted, substitute)
        elif cover < floor * (1 - band):
            checks.append(_check("Cobertura con utilidad", "quality", "fail", f"La utilidad cubre {cover:.2f} veces el dividendo; se pide al menos {floor:.1f}x.", exempted=exempted, substitute=substitute))
        elif cover < floor:
            checks.append(_check("Cobertura con utilidad", "quality", "casi", f"Casi: la utilidad cubre {cover:.2f} veces el dividendo, apenas bajo {floor:.1f}x.", exempted=exempted, substitute=substitute))
        else:
            checks.append(_check("Cobertura con utilidad", "quality", "pass", f"La utilidad cubre {cover:.2f} veces el dividendo.", exempted=exempted, substitute=substitute))
    elif kind == "afp":
        exempted = "ROE contable, flujo libre y cobertura con flujo libre"
        substitute = "Utilidad sin resultado del encaje, y dividendo cubierto por la utilidad de comisiones. El EEFF disponible no separa el encaje; hay que cargarlo en cartera/afp_ajustes.json."
        roe_x = metrics.get("roe_ex_encaje")
        if roe_x is None:
            missing_check("Utilidad sin encaje", "utilidad sin resultado del encaje", exempted, substitute)
        elif roe_x < filters["min_roe"] * (1 - band):
            checks.append(_check("Utilidad sin encaje", "quality", "fail", f"ROE sin encaje de {roe_x*100:.1f}%: el mínimo es {filters['min_roe']*100:.0f}%.", exempted=exempted, substitute=substitute))
        elif roe_x < filters["min_roe"]:
            checks.append(_check("Utilidad sin encaje", "quality", "casi", f"Casi: ROE sin encaje de {roe_x*100:.1f}%, apenas bajo {filters['min_roe']*100:.0f}%.", exempted=exempted, substitute=substitute))
        else:
            checks.append(_check("Utilidad sin encaje", "quality", "pass", f"ROE sin encaje de {roe_x*100:.1f}%.", exempted=exempted, substitute=substitute))
        cover = metrics.get("commission_cover")
        if metrics.get("commission_earnings") and metrics.get("dps_norm") and metrics.get("shares"):
            paid = metrics["dps_norm"] * metrics["shares"]
            cover = metrics["commission_earnings"] / paid if paid else None
        floor = filters["min_earnings_dividend_cover"]
        if cover is None:
            missing_check("Cobertura con comisiones", "dividendo cubierto por utilidad de comisiones", exempted, substitute)
        elif cover < floor * (1 - band):
            checks.append(_check("Cobertura con comisiones", "quality", "fail", f"La utilidad de comisiones cubre {cover:.2f} veces el dividendo; se pide al menos {floor:.1f}x.", exempted=exempted, substitute=substitute))
        elif cover < floor:
            checks.append(_check("Cobertura con comisiones", "quality", "casi", f"Casi: la utilidad de comisiones cubre {cover:.2f} veces el dividendo, apenas bajo {floor:.1f}x.", exempted=exempted, substitute=substitute))
        else:
            checks.append(_check("Cobertura con comisiones", "quality", "pass", f"La utilidad de comisiones cubre {cover:.2f} veces el dividendo.", exempted=exempted, substitute=substitute))

    roe = metrics.get("roe")
    if kind != "afp":
        if roe is None:
            missing_check("ROE", "ROE")
        elif roe < filters["min_roe"] * (1 - band):
            checks.append(_check("ROE", "quality", "fail", f"ROE de {roe*100:.1f}%: el mínimo es {filters['min_roe']*100:.0f}%."))
        elif roe < filters["min_roe"]:
            checks.append(_check("ROE", "quality", "casi", f"Casi: ROE de {roe*100:.1f}%, apenas bajo el mínimo de {filters['min_roe']*100:.0f}%."))
        else:
            checks.append(_check("ROE", "quality", "pass", f"ROE de {roe*100:.1f}%."))

    payout = metrics.get("payout")
    if kind == "afp" and metrics.get("commission_earnings") and metrics.get("dps_norm") and metrics.get("shares"):
        payout = safe_div(metrics["dps_norm"] * metrics["shares"], metrics["commission_earnings"])
    if payout is None:
        missing_check("Payout", "payout")
    elif payout < filters["min_payout"] * (1 - band) or payout > filters["max_payout"] * (1 + band):
        checks.append(_check("Payout", "quality", "fail", f"Payout de {payout*100:.0f}%: se busca un rango {filters['min_payout']*100:.0f}–{filters['max_payout']*100:.0f}%."))
    elif payout < filters["min_payout"] or payout > filters["max_payout"]:
        checks.append(_check("Payout", "quality", "casi", f"Casi: payout de {payout*100:.0f}%, apenas fuera del rango {filters['min_payout']*100:.0f}–{filters['max_payout']*100:.0f}%."))
    else:
        checks.append(_check("Payout", "quality", "pass", f"Payout de {payout*100:.0f}%, dentro de 40–80%."))

    growth = metrics.get("dividend_cagr") or {}
    floor_cagr = float(filters.get("near_miss_real_cagr_floor") or -0.01)
    if (growth.get("n") or 0) < filters["min_dividend_years"]:
        missing.append("historia de dividendos")
        checks.append(_check("Crecimiento del dividendo", "quality", "fail", "Historia de dividendos demasiado corta para un horizonte de 30 años."))
    elif growth.get("real") is None:
        missing.append("crecimiento real del dividendo")
        checks.append(_check("Crecimiento del dividendo", "quality", "fail", "No se pudo calcular el crecimiento real del dividendo."))
    elif filters.get("require_non_negative_real_cagr") and growth["real"] < floor_cagr:
        checks.append(_check("Crecimiento del dividendo", "quality", "fail", f"El dividendo real (ajustado por UF) cayó {growth['real']*100:.1f}% anual entre {growth.get('from')} y {growth.get('to')}."))
    elif filters.get("require_non_negative_real_cagr") and growth["real"] < 0:
        checks.append(_check("Crecimiento del dividendo", "quality", "casi", f"Casi: el dividendo real cayó {growth['real']*100:.1f}% anual entre {growth.get('from')} y {growth.get('to')}. El mínimo es no perder poder de compra."))
    else:
        checks.append(_check("Crecimiento del dividendo", "quality", "pass", f"Dividendo real {growth['real']*100:.1f}% anual y nominal {((growth.get('nominal') or 0)*100):.1f}% entre {growth.get('from')} y {growth.get('to')}."))

    quality_fails = [c for c in checks if c["group"] == "quality" and c["status"] == "fail"]
    quality_casi = [c for c in checks if c["group"] == "quality" and c["status"] == "casi"]
    # Un solo casi, dentro de 10% del umbral, no tumba la calidad. Dos o más sí.
    passes_quality = len(quality_fails) == 0 and len(quality_casi) <= 1
    casi = passes_quality and len(quality_casi) == 1

    dps = metrics.get("dps_norm")
    price = metrics.get("price")
    max_entry = None
    yield_price = None
    if passes_quality and dps and filters["required_yield"] > 0:
        yield_price = dps / filters["required_yield"]
        max_entry = yield_price * (1.0 - filters["extra_margin"])

    yld = metrics.get("yield_norm")
    if yld is None:
        checks.append(_check("Rentabilidad", "price", "fail", "No hay dividendo normalizado para medir la renta de hoy."))
    elif yld < filters["min_yield"]:
        checks.append(_check("Rentabilidad", "price", "fail", f"Rentabilidad normalizada de {yld*100:.1f}%: el mínimo de precio es {filters['min_yield']*100:.0f}%."))
    else:
        checks.append(_check("Rentabilidad", "price", "pass", f"Rentabilidad normalizada de {yld*100:.1f}%."))

    pe = metrics.get("pe")
    if pe is None:
        checks.append(_check("P/U", "price", "fail", "Falta P/U o la utilidad no es positiva."))
    elif pe > filters["max_pe"]:
        checks.append(_check("P/U", "price", "fail", f"P/U de {pe:.1f}x: el máximo de referencia es {filters['max_pe']:.0f}x."))
    else:
        checks.append(_check("P/U", "price", "pass", f"P/U de {pe:.1f}x."))

    if price is None or max_entry is None:
        checks.append(_check("Precio máximo", "price", "fail", "No hay precio máximo de compra porque la calidad no alcanza o falta el dividendo."))
    elif price <= max_entry:
        checks.append(_check("Precio máximo", "price", "pass", f"El precio actual está en o bajo el máximo de compra."))
    else:
        gap = price / max_entry - 1.0
        checks.append(_check("Precio máximo", "price", "fail", f"El precio actual está {gap*100:.1f}% sobre el máximo de compra."))

    price_fails = [c for c in checks if c["group"] == "price" and c["status"] != "pass"]
    passes_price = passes_quality and len(price_fails) == 0

    if not passes_quality:
        verdict = "No calza"
    elif passes_price:
        verdict = "COMPRAR"
    else:
        verdict = "En seguimiento"

    reasons_fail = [c["detail"] for c in checks if c["status"] == "fail"]
    reasons_pass = [c["detail"] for c in checks if c["status"] == "pass"]
    reasons_casi = [c["detail"] for c in quality_casi]
    sentence = _sentence(stock, verdict, metrics, max_entry, reasons_fail, reasons_casi, casi)
    return {
        "passes_filters": passes_quality,
        "passes_quality": passes_quality,
        "passes_price": passes_price,
        "casi": casi,
        "verdict": verdict,
        "max_entry_price": None if max_entry is None else round(max_entry, 4),
        "yield_price": None if yield_price is None else round(yield_price, 4),
        "price_vs_max": None if price is None or not max_entry else round(price / max_entry - 1.0, 6),
        "checks": checks,
        "reasons_fail": reasons_fail,
        "reasons_pass": reasons_pass,
        "reasons_casi": reasons_casi,
        "missing": missing,
        "sentence": sentence,
    }


def _sentence(stock, verdict, metrics, max_entry, reasons_fail, reasons_casi, casi) -> str:
    name = stock.get("name") or stock["ticker"]
    price = metrics.get("price")
    casi_txt = " Pasa calidad con un casi: " + reasons_casi[0] if casi and reasons_casi else ""
    if verdict == "COMPRAR":
        return (
            f"{name} pasa los filtros de calidad y el precio actual"
            + (f" (${price:,.2f})" if price is not None else "")
            + " está en o bajo el máximo de compra"
            + (f" (${max_entry:,.2f})." if max_entry is not None else ".")
            + casi_txt
        )
    if verdict == "En seguimiento":
        gap = ""
        if price is not None and max_entry:
            gap = f" Está {((price / max_entry) - 1) * 100:.1f}% sobre ese máximo."
        return (
            f"{name} pasa los filtros de calidad, pero el precio de hoy no alcanza la entrada."
            + (f" Precio máximo de compra: ${max_entry:,.2f}." if max_entry is not None else "")
            + (f" Precio actual: ${price:,.2f}." if price is not None else "")
            + gap
            + " Se espera; no hay señal de venta."
            + casi_txt
        )
    why = reasons_fail[0] if reasons_fail else "No cumple los filtros de calidad."
    return f"{name} no calza hoy: {why}"
