#!/usr/bin/env python3
"""Actualización diaria de la cartera de dividendos.

Cada día hábil, después del cierre:
1. Baja precios.
2. Revisa si hay EEFF nuevos en la CMF o dividendos nuevos.
3. Solo para esas empresas reextrae fundamentos y recalcula métricas fundamentales.
4. Para todas recalcula lo que depende del precio y actualiza el veredicto.
"""

from __future__ import annotations

import argparse
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from cmf import fetch_cmf_period, find_xbrl_url  # noqa: E402
from dividends import classify_dividends, fetch_dividends, normalized_dps, normalized_dps_total  # noqa: E402
from cmf_dividendos import fetch_cmf_dividends  # noqa: E402
from decision import build_queue, decide  # noqa: E402
from screen import evaluate, latest_metrics  # noqa: E402
from uf import fetch_uf_history  # noqa: E402
from util import DATA_DIR, ROOT, dump_json, load_config, load_json, santiago_now_label, utc_now_iso  # noqa: E402
from yahoo import (  # noqa: E402
    fetch_fx_history,
    fetch_price_history,
    fetch_yahoo_financials,
    fetch_yahoo_quote_meta,
    fx_on,
)


def log(msg: str) -> None:
    print(msg, flush=True)


def merge_financials(existing: dict | None, fresh_rows: list[dict], source: str) -> dict:
    base = existing or {"annual": [], "quarterly": [], "source": source}
    by_key = {(r.get("period_end"), r.get("kind")): r for r in (base.get("annual") or []) + (base.get("quarterly") or [])}
    for row in fresh_rows:
        by_key[(row.get("period_end"), row.get("kind"))] = row
    annual = sorted([r for r in by_key.values() if r.get("kind") == "annual"], key=lambda r: r.get("period_end") or "")
    quarterly = sorted([r for r in by_key.values() if r.get("kind") != "annual"], key=lambda r: r.get("period_end") or "")
    base["annual"] = annual
    base["quarterly"] = quarterly
    if fresh_rows:
        base["source"] = source
    return base


def last_eeff_date(financials: dict | None) -> str | None:
    if not financials:
        return None
    dates = [r.get("period_end") for r in (financials.get("annual") or []) + (financials.get("quarterly") or []) if r.get("period_end")]
    return max(dates) if dates else None


def last_dividend_date(divs: dict | None) -> str | None:
    if not divs:
        return None
    dates = []
    for row in divs.get("annual") or []:
        for pay in row.get("payments") or []:
            if pay.get("date"):
                dates.append(pay["date"])
    return max(dates) if dates else None


def yahoo_to_rows(payload: dict) -> list[dict]:
    rows = []
    for row in (payload.get("annual") or []) + (payload.get("quarterly") or []):
        item = dict(row)
        if item.get("ebitda") is None and item.get("operating_income") is not None:
            item["ebitda"] = item["operating_income"]
        rows.append(item)
    return rows


def apply_afp_adjustments(ticker: str, financials: dict, adjustments: dict) -> dict:
    """Copia utilidad sin encaje y utilidad de comisiones si el dueño las cargó a mano."""
    block = (adjustments or {}).get(ticker) or {}
    years = block.get("years") or {}
    financials = dict(financials)
    if block.get("ltm"):
        financials["afp_ltm"] = block["ltm"]
    if not years:
        return financials
    annual = []
    for row in financials.get("annual") or []:
        item = dict(row)
        year = str(item.get("period_end") or "")[:4]
        extra = years.get(year) or {}
        if extra.get("earnings_ex_encaje") is not None:
            item["earnings_ex_encaje"] = extra["earnings_ex_encaje"]
        if extra.get("commission_earnings") is not None:
            item["commission_earnings"] = extra["commission_earnings"]
        annual.append(item)
    financials["annual"] = annual
    return financials


def apply_eventual_flags(divs: dict, notes: dict) -> dict:
    for flag in notes.get("eventuales") or []:
        for row in divs.get("annual") or []:
            if row["year"] != flag.get("year"):
                continue
            for pay in row.get("payments") or []:
                if abs(pay["amount"] - float(flag.get("amount") or 0)) < 1.0 and not pay.get("eventual"):
                    pay["eventual"] = True
                    pay.setdefault("reasons", []).append(flag.get("reason") or "marcado como eventual en notas.json")
                    row["dps_ordinary"] = round(row["dps_ordinary"] - pay["amount"], 6)
                    row["dps_eventual"] = round((row.get("dps_eventual") or 0) + pay["amount"], 6)
    return divs


def candidate_periods(start_year: int, full: bool, cached_last: str | None) -> list[tuple[int, int]]:
    now = datetime.now(timezone.utc)
    year, month = now.year, now.month
    latest_q = 3 if month <= 3 else 6 if month <= 6 else 9 if month <= 9 else 12
    periods = []
    first = start_year if full or not cached_last else max(start_year, int(cached_last[:4]) - 1)
    for y in range(first, year + 1):
        months = (12,) if y < year - 1 else (3, 6, 9, 12)
        for m in months:
            if y == year and m > latest_q and m != 12:
                continue
            if y == year and m == 12 and month < 12:
                continue
            period_end = {3: f"{y}-03-31", 6: f"{y}-06-30", 9: f"{y}-09-30", 12: f"{y}-12-31"}[m]
            if not full and cached_last and period_end < cached_last:
                continue
            periods.append((y, m))
    return periods


def detect_new_cmf(stock: dict, financials: dict | None, start_year: int, full: bool) -> list[dict]:
    rut = stock.get("rut")
    if not rut or stock.get("kind") == "bank" or not stock.get("active", True):
        return []
    cached_last = last_eeff_date(financials)
    fresh = []
    for year, month in candidate_periods(start_year, full or not cached_last, cached_last):
        period_end = {3: f"{year}-03-31", 6: f"{year}-06-30", 9: f"{year}-09-30", 12: f"{year}-12-31"}[month]
        already = False
        if financials:
            for row in (financials.get("annual") or []) + (financials.get("quarterly") or []):
                if row.get("period_end") == period_end and row.get("source") == "cmf_xbrl":
                    already = True
                    break
        try:
            url = find_xbrl_url(str(rut), year, month)
        except Exception as exc:  # noqa: BLE001
            log(f"  CMF check {stock['ticker']} {year}-{month:02d}: {exc}")
            url = None
        if not url:
            time.sleep(0.08)
            continue
        if already and not full:
            # El período ya está cacheado: no se reextrae salvo corrida full.
            time.sleep(0.05)
            continue
        try:
            row = fetch_cmf_period(str(rut), year, month)
        except Exception as exc:  # noqa: BLE001
            log(f"  CMF extract {stock['ticker']} {year}-{month:02d}: {exc}")
            row = None
        if row:
            fresh.append(row)
        time.sleep(0.12)
    return fresh


def build_history_table(financials: dict, prices: dict, div_annual: list[dict], fx: dict) -> list[dict]:
    price_by_year = {}
    for day, close in zip(prices.get("dates") or [], prices.get("close") or []):
        price_by_year[int(day[:4])] = close
    div_by_year = {row["year"]: row for row in div_annual}
    out = []
    for row in financials.get("annual") or []:
        year = int(str(row.get("period_end"))[:4])
        fx_y = fx_on(fx, row.get("period_end")) if (row.get("currency") or "").upper() == "USD" else 1.0

        def clp(v):
            if v is None:
                return None
            if (row.get("currency") or "").upper() == "USD":
                return None if not fx_y else v * fx_y
            return v

        shares = row.get("shares")
        ni = clp(row.get("net_income_parent") or row.get("net_income"))
        equity = clp(row.get("equity_parent") or row.get("equity"))
        eps = None if not shares or ni is None else ni / shares
        price = price_by_year.get(year)
        dps = (div_by_year.get(year) or {}).get("dps_ordinary")
        out.append(
            {
                "year": year,
                "revenue": clp(row.get("revenue")),
                "ebitda": clp(row.get("ebitda")),
                "net_income": ni,
                "fcf": clp(row.get("fcf")),
                "net_debt": None if row.get("debt") is None or row.get("cash") is None else clp(row.get("debt") - row.get("cash")),
                "equity": equity,
                "price": price,
                "dps": dps,
                "pe": None if not price or not eps or eps <= 0 else round(price / eps, 4),
                "yield": None if not price or not dps else round(dps / price, 6),
                "source": row.get("source"),
                "currency_original": row.get("currency"),
            }
        )
    return out


def refresh_price_bits(metrics: dict, prices: dict, filters: dict) -> dict:
    """Recalcula solo lo que cambia con el precio, usando fundamentos cacheados."""
    price = prices.get("last_close")
    metrics = dict(metrics)
    metrics["price"] = price
    metrics["price_date"] = prices.get("last_date")
    dps = metrics.get("dps_norm")
    eps = metrics.get("eps")
    bvps = metrics.get("bvps")
    shares = metrics.get("shares")
    ebitda = metrics.get("ebitda")
    net_debt = metrics.get("net_debt")
    metrics["yield_norm"] = None if not dps or not price else round(dps / price, 6)
    metrics["pe"] = None if not price or not eps or eps <= 0 else round(price / eps, 4)
    metrics["pb"] = None if not price or not bvps or bvps <= 0 else round(price / bvps, 4)
    market_cap = None if price is None or not shares else price * shares
    ev = None if market_cap is None or net_debt is None else market_cap + net_debt
    metrics["market_cap"] = market_cap
    metrics["ev_ebitda"] = None if ev is None or not ebitda or ebitda <= 0 else round(ev / ebitda, 4)
    volumes = [v for v in (prices.get("volume") or [])[-20:] if v]
    if volumes:
        vols = sorted(float(v) for v in volumes)
        mid = len(vols) // 2
        metrics["liquidity"] = {
            "median_volume_20d": vols[mid] if len(vols) % 2 else (vols[mid - 1] + vols[mid]) / 2,
            "sessions_with_volume_20d": len(volumes),
            "note": "La liquidez se muestra solo como información; no entra al filtro.",
        }
    return metrics


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["incremental", "full"], default="incremental")
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()

    config = load_config()
    notes = load_json(ROOT / "cartera" / "notas.json", {})
    afp_adjustments = load_json(ROOT / "cartera" / "afp_ajustes.json", {})
    div_overrides = load_json(ROOT / "cartera" / "dividendos_override.json", {})
    stocks = list(config["stocks"])
    if args.limit:
        stocks = stocks[: args.limit]

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    (DATA_DIR / "stocks").mkdir(parents=True, exist_ok=True)
    (DATA_DIR / "prices").mkdir(parents=True, exist_ok=True)

    log("1/4 UF y tipo de cambio")
    uf_path = DATA_DIR / "uf.json"
    uf = load_json(uf_path, {})
    end_year = datetime.now(timezone.utc).year
    start_uf = 2010 if args.mode == "full" or not uf.get("year_end") else end_year - 1
    fresh_uf = fetch_uf_history(start_uf, end_year)
    if uf.get("year_end") and args.mode != "full":
        merged_end = dict(uf.get("year_end") or {})
        merged_end.update(fresh_uf.get("year_end") or {})
        old = {d: v for d, v in zip(uf.get("dates") or [], uf.get("values") or [])}
        for d, v in zip(fresh_uf.get("dates") or [], fresh_uf.get("values") or []):
            old[d] = v
        dates = sorted(old)
        fresh_uf = {
            "source": "mindicador.cl",
            "dates": dates,
            "values": [old[d] for d in dates],
            "year_end": merged_end,
            "last_date": dates[-1] if dates else None,
            "last_value": old[dates[-1]] if dates else None,
        }
    uf = fresh_uf
    dump_json(uf_path, uf)

    fx = fetch_fx_history(config.get("fx_yahoo") or "USDCLP=X", config.get("price_history_years") or 16)
    dump_json(DATA_DIR / "fx.json", fx)
    fx_last = (fx.get("close") or [None])[-1]
    asof_year = end_year

    snapshot_rows = []
    coverage = []
    stats = {"prices": 0, "new_eeff": 0, "new_div": 0, "cached": 0}

    for i, stock in enumerate(stocks, 1):
        ticker = stock["ticker"]
        yahoo = stock["yahoo"]
        log(f"[{i}/{len(stocks)}] {ticker}")
        stock_path = DATA_DIR / "stocks" / f"{ticker}.json"
        existing = load_json(stock_path, {}) or {}

        # (1) precios, siempre
        try:
            prices = fetch_price_history(yahoo, config.get("price_history_years") or 16)
        except Exception as exc:  # noqa: BLE001
            prices = existing.get("prices") or {"yahoo": yahoo, "dates": [], "close": [], "volume": [], "error": str(exc)}
        meta = fetch_yahoo_quote_meta(yahoo)
        prices["shares_outstanding"] = meta.get("shares_outstanding") or (existing.get("metrics") or {}).get("shares")
        dump_json(DATA_DIR / "prices" / f"{ticker}.json", {"dates": prices.get("dates"), "close": prices.get("close")})
        stats["prices"] += 1

        cached_fin = existing.get("financials") or {"annual": [], "quarterly": []}
        cached_div = existing.get("dividends") or {}
        note = notes.get(ticker) or {
            "titulo": stock.get("sector") or "",
            "nota": "Sin nota particular cargada. Revise hechos esenciales, deuda y sostenibilidad del dividendo antes de comprar.",
        }

        # (2) ¿hay dividendos nuevos?
        raw_div = fetch_dividends(yahoo)
        cmf_divs = fetch_cmf_dividends(stock.get("rut"), max(2010, asof_year - 16), asof_year) if stock.get("rut") else []
        fresh_divs = classify_dividends(raw_div, cmf_divs, (div_overrides.get(ticker) or {}), prices.get("last_close"), f"{asof_year}-12-31")
        fresh_divs = apply_eventual_flags(fresh_divs, note)
        fresh_divs["normalized"] = normalized_dps(fresh_divs.get("annual") or [], asof_year)
        fresh_divs["normalized_total"] = normalized_dps_total(fresh_divs.get("annual") or [], asof_year)
        new_div = last_dividend_date(fresh_divs) != last_dividend_date(cached_div) or (
            (fresh_divs.get("n_payments") or 0) != (cached_div.get("n_payments") or 0)
        )

        # (2) ¿hay EEFF nuevos?
        need_full_extract = args.mode == "full" or not cached_fin.get("annual")
        new_rows = detect_new_cmf(stock, cached_fin, config.get("fundamentals_start_year") or 2012, need_full_extract)
        financials = merge_financials(cached_fin, new_rows, "cmf_xbrl") if new_rows else cached_fin
        if stock.get("kind") == "bank" or not financials.get("annual"):
            yf_fin = fetch_yahoo_financials(yahoo)
            y_rows = yahoo_to_rows(yf_fin)
            last_cached = last_eeff_date(cached_fin)
            last_yahoo = max((r.get("period_end") for r in y_rows if r.get("period_end")), default=None)
            if y_rows and (need_full_extract or not financials.get("annual") or (last_yahoo and last_yahoo != last_cached)):
                financials = merge_financials(financials, y_rows, "yahoo")
                financials["shares_outstanding"] = yf_fin.get("shares_outstanding") or meta.get("shares_outstanding")
                financials["currency"] = yf_fin.get("currency")
                new_rows = y_rows
        financials["shares_outstanding"] = financials.get("shares_outstanding") or meta.get("shares_outstanding")
        financials["source"] = financials.get("source") or ("cmf_xbrl" if financials.get("annual") else None)

        fundamentals_changed = bool(new_rows) or new_div or not existing.get("metrics")
        if new_rows:
            stats["new_eeff"] += 1
        if new_div:
            stats["new_div"] += 1

        # (3) fundamentos solo si cambió EEFF o dividendo; si no, cache
        if fundamentals_changed:
            divs = fresh_divs
            log(f"  fundamentos actualizados eeff={bool(new_rows)} div={new_div}")
        else:
            stats["cached"] += 1
            # La clasificación ordinario/extraordinario puede cambiar aunque no haya un pago nuevo.
            divs = fresh_divs
            log("  sin EEFF nuevo: se reusan estados y se reclasifican dividendos")
        # Los ratios se recalculan desde los estados ya guardados. No se vuelve a bajar el XBRL.
        financials = apply_afp_adjustments(ticker, financials, afp_adjustments)
        metrics = latest_metrics(stock, prices, financials, divs, uf, fx_last)

        # (4) veredicto con precio de hoy, para todas
        verdict = evaluate(stock, metrics, config["filters"], notes)
        history = build_history_table(financials, prices, divs.get("annual") or [], fx)
        g = (metrics.get("dividend_cagr") or {}).get("nominal")
        yoc = None
        if metrics.get("dps_norm") and metrics.get("price") and g is not None:
            future_dps = metrics["dps_norm"] * ((1 + g) ** 30)
            yoc = {
                "assumed_nominal_cagr": g,
                "dps_in_30y": round(future_dps, 4),
                "yield_on_cost_30y": round(future_dps / metrics["price"], 6),
                "note": "Ilustración mecánica: supone que el crecimiento nominal histórico se mantiene 30 años. No es una proyección.",
            }

        eeff_date = last_eeff_date(financials) or metrics.get("last_eeff_date")
        payload = {
            "ticker": ticker,
            "name": stock.get("name"),
            "sector": stock.get("sector"),
            "kind": stock.get("kind"),
            "eligible": stock.get("eligible", True),
            "duplicate_group": stock.get("duplicate_group"),
            "last_price_date": prices.get("last_date"),
            "last_eeff_date": eeff_date,
            "prices": {
                "last_close": prices.get("last_close"),
                "last_date": prices.get("last_date"),
                "first_date": prices.get("first_date"),
                "n": prices.get("n"),
                "change_1d": prices.get("change_1d"),
                "dates": prices.get("dates"),
                "close": prices.get("close"),
                "volume": prices.get("volume"),
            },
            "dividends": divs,
            "financials": {
                "source": financials.get("source"),
                "currency": financials.get("currency") or metrics.get("currency_eeff"),
                "annual": financials.get("annual") or [],
                "quarterly": (financials.get("quarterly") or [])[-8:],
            },
            "history": history,
            "metrics": metrics,
            "screen": verdict,
            "note": note,
            "yield_on_cost": yoc,
            "updated_at": utc_now_iso(),
            "cache": {
                "last_eeff_date": eeff_date,
                "last_dividend_date": last_dividend_date(divs),
                "fundamentals_refreshed": fundamentals_changed,
            },
        }
        dump_json(stock_path, payload)

        snapshot_rows.append(
            {
                "ticker": ticker,
                "name": stock.get("name"),
                "sector": stock.get("sector"),
                "kind": stock.get("kind"),
                "eligible": stock.get("eligible", True),
                "duplicate_group": stock.get("duplicate_group"),
                "price": metrics.get("price"),
                "price_date": prices.get("last_date") or metrics.get("price_date"),
                "last_eeff_date": eeff_date,
                "verdict": verdict["verdict"],
                "passes_filters": verdict["passes_filters"],
                "passes_quality": verdict.get("passes_quality"),
                "passes_price": verdict.get("passes_price"),
                "casi": verdict.get("casi"),
                "max_entry_price": verdict["max_entry_price"],
                "price_vs_max": verdict["price_vs_max"],
                "yield_norm": metrics.get("yield_norm"),
                "dps_norm": metrics.get("dps_norm"),
                "pe": metrics.get("pe"),
                "pb": metrics.get("pb"),
                "ev_ebitda": metrics.get("ev_ebitda"),
                "roe": metrics.get("roe"),
                "net_debt_ebitda": metrics.get("net_debt_ebitda"),
                "sentence": verdict["sentence"],
                "liquidity": metrics.get("liquidity"),
            }
        )
        coverage.append(
            {
                "ticker": ticker,
                "price_n": prices.get("n") or 0,
                "price_first": prices.get("first_date"),
                "price_last": prices.get("last_date"),
                "div_years": len(divs.get("annual") or []),
                "eeff_annual": len(financials.get("annual") or []),
                "eeff_last": eeff_date,
                "eeff_source": financials.get("source"),
                "verdict": verdict["verdict"],
            }
        )

    research_by_ticker = {}
    analisis_dir = ROOT / "cartera" / "analisis"
    for path in sorted(analisis_dir.glob("*.json")):
        if path.name == "schema.json":
            continue
        research_by_ticker[path.stem] = load_json(path, {})
    asof = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    for row in snapshot_rows:
        row.update(decide(row, research_by_ticker.get(row["ticker"]), config["filters"], asof))
        stock_path = DATA_DIR / "stocks" / f"{row['ticker']}.json"
        payload = load_json(stock_path, {}) or {}
        for key in ("decision", "calidad", "valorizacion", "valorizacion_fuente", "research_disagrees", "research_action", "research_status", "decision_reasons"):
            payload[key] = row.get(key)
        dump_json(stock_path, payload)
    dump_json(DATA_DIR / "analisis_index.json", research_by_ticker)
    dump_json(DATA_DIR / "research_queue.json", {"asof": asof, "items": build_queue(snapshot_rows, research_by_ticker, asof)})

    order = {"COMPRAR": 0, "En seguimiento": 1, "No calza": 2}
    snapshot_rows.sort(key=lambda r: (0 if str(r.get("decision","")).startswith("COMPRAR") else 1, order.get(r["verdict"], 9), r["ticker"]))
    meta_out = {
        "updated_at": utc_now_iso(),
        "updated_at_santiago": santiago_now_label(),
        "mode": args.mode,
        "n_stocks": len(snapshot_rows),
        "n_comprar": sum(1 for r in snapshot_rows if r.get("decision") == "COMPRAR"),
        "n_comprar_provisional": sum(1 for r in snapshot_rows if str(r.get("decision","")).startswith("COMPRAR provisional")),
        "n_seguimiento": sum(1 for r in snapshot_rows if r["verdict"] == "En seguimiento"),
        "n_no_calza": sum(1 for r in snapshot_rows if r["verdict"] == "No calza"),
        "run_stats": stats,
        "filters": config["filters"],
        "portfolio_limits": config.get("portfolio_limits"),
        "pipeline": [
            "Cada día hábil, después del cierre, se bajan precios.",
            "Se revisa si la CMF publicó EEFF nuevos o si hubo dividendos nuevos.",
            "Solo esas empresas reextraen fundamentos y recalculan ROE, deuda, FCF, cobertura, payout, dividendo normalizado, precio máximo y filtro.",
            "Para todas se recalculan renta, P/U, P/B, EV/EBITDA, precio versus máximo y el veredicto COMPRAR / En seguimiento / No calza.",
            "El repositorio solo se actualiza si algo cambió.",
        ],
        "sources": {
            "prices": "Yahoo Finance, tickers .SN",
            "dividends": "Yahoo Finance, contrastado con la CMF; el override curado manda. El dividendo normalizado usa solo ordinarios.",
            "eeff": "CMF XBRL cuando existe; Yahoo Finance como respaldo, sobre todo bancos",
            "uf": "mindicador.cl",
            "fx": "Yahoo Finance USDCLP=X",
        },
        "coverage": coverage,
        "disclaimer": "Herramienta de análisis, no es consejo de inversión.",
    }
    dump_json(DATA_DIR / "meta.json", meta_out)
    dump_json(DATA_DIR / "snapshot.json", {"meta": meta_out, "stocks": snapshot_rows})
    dump_json(DATA_DIR / "config-public.json", {"filters": config["filters"], "portfolio_limits": config.get("portfolio_limits")})
    log(f"done {meta_out['n_comprar']} COMPRAR {meta_out['n_seguimiento']} seguimiento {meta_out['n_no_calza']} no calza | {stats}")


if __name__ == "__main__":
    main()
