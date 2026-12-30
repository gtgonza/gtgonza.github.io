"""Precios, tipo de cambio y estados financieros de respaldo desde Yahoo Finance."""

from __future__ import annotations

import time
from datetime import datetime, timedelta
from typing import Any

import pandas as pd
import yfinance as yf

from util import clean_number, to_float

YF_INCOME = {
    "revenue": ["Total Revenue", "Operating Revenue", "Net Interest Income"],
    "gross_profit": ["Gross Profit"],
    "operating_income": ["Operating Income", "EBIT"],
    "ebitda": ["EBITDA", "Normalized EBITDA"],
    "net_income": ["Net Income", "Net Income Common Stockholders", "Net Income Continuous Operations"],
    "interest_expense": ["Interest Expense", "Interest Expense Non Operating"],
    "tax": ["Tax Provision"],
    "eps": ["Basic EPS", "Diluted EPS"],
}

YF_BALANCE = {
    "assets": ["Total Assets"],
    "liabilities": ["Total Liabilities Net Minority Interest", "Total Liabilities"],
    "equity": ["Stockholders Equity", "Common Stock Equity", "Total Equity Gross Minority Interest"],
    "equity_parent": ["Common Stock Equity", "Stockholders Equity"],
    "cash": ["Cash And Cash Equivalents", "Cash Cash Equivalents And Short Term Investments"],
    "debt": ["Total Debt", "Long Term Debt And Capital Lease Obligation"],
    "shares": ["Ordinary Shares Number", "Share Issued"],
}

YF_CASHFLOW = {
    "cfo": ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities"],
    "capex": ["Capital Expenditure"],
    "fcf": ["Free Cash Flow"],
    "dividends_paid": ["Common Stock Dividend Paid", "Cash Dividends Paid"],
}


def _history_frame(ticker: str, start: str) -> pd.DataFrame:
    last_error = None
    for attempt in range(4):
        try:
            frame = yf.Ticker(ticker).history(start=start, auto_adjust=False, actions=False)
            if frame is not None and not frame.empty:
                return frame
        except Exception as exc:  # noqa: BLE001
            last_error = exc
        time.sleep(1.5 * (attempt + 1))
    if last_error:
        raise last_error
    return pd.DataFrame()


def fetch_price_history(yahoo: str, years: int) -> dict[str, Any]:
    start = (datetime.utcnow() - timedelta(days=int(years * 365.25) + 14)).strftime("%Y-%m-%d")
    frame = _history_frame(yahoo, start)
    if frame.empty:
        return {"yahoo": yahoo, "currency": "CLP", "dates": [], "close": [], "volume": [], "error": "sin historia de precios"}
    frame = frame.dropna(subset=["Close"])
    dates = [idx.strftime("%Y-%m-%d") for idx in frame.index]
    close = [round(float(v), 4) for v in frame["Close"].tolist()]
    volume = [int(v) if pd.notna(v) else None for v in frame.get("Volume", pd.Series(index=frame.index)).tolist()]
    last_date = dates[-1] if dates else None
    last_close = close[-1] if close else None
    prev_close = close[-2] if len(close) > 1 else None
    change = None if last_close is None or prev_close in (None, 0) else last_close / prev_close - 1.0
    return {
        "yahoo": yahoo,
        "currency": "CLP",
        "dates": dates,
        "close": close,
        "volume": volume,
        "first_date": dates[0] if dates else None,
        "last_date": last_date,
        "last_close": last_close,
        "prev_close": prev_close,
        "change_1d": None if change is None else round(change, 6),
        "n": len(dates),
    }


def fetch_fx_history(symbol: str, years: int) -> dict[str, Any]:
    start = (datetime.utcnow() - timedelta(days=int(years * 365.25) + 14)).strftime("%Y-%m-%d")
    frame = _history_frame(symbol, start)
    if frame.empty:
        return {"symbol": symbol, "dates": [], "close": []}
    frame = frame.dropna(subset=["Close"])
    return {
        "symbol": symbol,
        "dates": [idx.strftime("%Y-%m-%d") for idx in frame.index],
        "close": [round(float(v), 6) for v in frame["Close"].tolist()],
    }


def fx_on(fx: dict[str, Any], day: str | None) -> float | None:
    if not day or not fx.get("dates"):
        return None
    dates = fx["dates"]
    closes = fx["close"]
    chosen = None
    for d, c in zip(dates, closes):
        if d <= day:
            chosen = c
        else:
            break
    if chosen is None:
        chosen = closes[0]
    return to_float(chosen)


def price_on(prices: dict[str, Any], day: str | None) -> float | None:
    if not day or not prices.get("dates"):
        return None
    chosen = None
    for d, c in zip(prices["dates"], prices["close"]):
        if d <= day:
            chosen = c
        else:
            break
    return to_float(chosen)


def _pick(frame: pd.DataFrame | None, names: list[str], col) -> float | None:
    if frame is None or frame.empty or col not in frame.columns:
        return None
    for name in names:
        if name in frame.index:
            return to_float(frame.at[name, col])
    return None


def _period_label(ts) -> tuple[str, str, int]:
    stamp = pd.Timestamp(ts)
    month = int(stamp.month)
    year = int(stamp.year)
    if month == 12:
        return f"{year}-12-31", "annual", 12
    if month == 3:
        return f"{year}-03-31", "Q1", 3
    if month == 6:
        return f"{year}-06-30", "Q2", 6
    if month == 9:
        return f"{year}-09-30", "Q3", 9
    return stamp.strftime("%Y-%m-%d"), "other", month


def _yahoo_statement_block(ticker: yf.Ticker, quarterly: bool) -> list[dict[str, Any]]:
    income = ticker.quarterly_financials if quarterly else ticker.financials
    balance = ticker.quarterly_balance_sheet if quarterly else ticker.balance_sheet
    cash = ticker.quarterly_cashflow if quarterly else ticker.cashflow
    columns = []
    for frame in (income, balance, cash):
        if frame is not None and not frame.empty:
            columns.extend(list(frame.columns))
    uniq = []
    seen = set()
    for col in columns:
        key = str(pd.Timestamp(col).date())
        if key not in seen:
            seen.add(key)
            uniq.append(col)
    rows = []
    for col in sorted(uniq, reverse=True):
        period_end, kind, months = _period_label(col)
        if quarterly:
            kind = "Q4" if kind == "annual" else kind
            months = 3 if kind.startswith("Q") else months
        capex = _pick(cash, YF_CASHFLOW["capex"], col)
        cfo = _pick(cash, YF_CASHFLOW["cfo"], col)
        fcf = _pick(cash, YF_CASHFLOW["fcf"], col)
        if fcf is None and cfo is not None and capex is not None:
            fcf = cfo + capex if capex < 0 else cfo - capex
        item = {
            "period_end": period_end,
            "kind": kind,
            "months": months,
            "currency": None,
            "source": "yahoo",
            "revenue": _pick(income, YF_INCOME["revenue"], col),
            "gross_profit": _pick(income, YF_INCOME["gross_profit"], col),
            "operating_income": _pick(income, YF_INCOME["operating_income"], col),
            "ebitda": _pick(income, YF_INCOME["ebitda"], col),
            "net_income": _pick(income, YF_INCOME["net_income"], col),
            "net_income_parent": _pick(income, YF_INCOME["net_income"], col),
            "interest_expense": _pick(income, YF_INCOME["interest_expense"], col),
            "tax": _pick(income, YF_INCOME["tax"], col),
            "eps_reported": _pick(income, YF_INCOME["eps"], col),
            "assets": _pick(balance, YF_BALANCE["assets"], col),
            "liabilities": _pick(balance, YF_BALANCE["liabilities"], col),
            "equity": _pick(balance, YF_BALANCE["equity"], col),
            "equity_parent": _pick(balance, YF_BALANCE["equity_parent"], col),
            "cash": _pick(balance, YF_BALANCE["cash"], col),
            "debt": _pick(balance, YF_BALANCE["debt"], col),
            "shares": _pick(balance, YF_BALANCE["shares"], col),
            "cfo": cfo,
            "capex": None if capex is None else abs(capex),
            "fcf": fcf,
            "dividends_paid": _pick(cash, YF_CASHFLOW["dividends_paid"], col),
        }
        rows.append(item)
    return rows


def fetch_yahoo_financials(yahoo: str) -> dict[str, Any]:
    last_error = None
    ticker = yf.Ticker(yahoo)
    info: dict[str, Any] = {}
    for attempt in range(3):
        try:
            info = ticker.info or {}
            break
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            time.sleep(1.2 * (attempt + 1))
    annual = []
    quarterly = []
    trailing_eps = clean_number(info.get("trailingEps"))
    for attempt in range(3):
        try:
            annual = _yahoo_statement_block(ticker, quarterly=False)
            quarterly = _yahoo_statement_block(ticker, quarterly=True)
            last_eps = None
            if annual:
                last_eps = annual[0].get("eps_reported")
            if trailing_eps and last_eps and abs(last_eps - trailing_eps) / max(abs(trailing_eps), 1e-9) > 0.35:
                last_error = f"EPS anual {last_eps} no calza con EPS trailing {trailing_eps}"
                time.sleep(1.5 * (attempt + 1))
                ticker = yf.Ticker(yahoo)
                continue
            break
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            time.sleep(1.2 * (attempt + 1))
    currency = info.get("financialCurrency") or info.get("currency")
    for row in annual + quarterly:
        row["currency"] = currency
    return {
        "source": "yahoo",
        "yahoo": yahoo,
        "currency": currency,
        "shares_outstanding": clean_number(info.get("sharesOutstanding")),
        "market_cap": clean_number(info.get("marketCap")),
        "trailing_pe_yahoo": clean_number(info.get("trailingPE")),
        "dividend_yield_yahoo": clean_number(info.get("dividendYield")),
        "annual": annual,
        "quarterly": quarterly,
        "error": None if annual or quarterly else (str(last_error) if last_error else "Yahoo no entregó estados financieros"),
    }


def fetch_yahoo_quote_meta(yahoo: str) -> dict[str, Any]:
    try:
        info = yf.Ticker(yahoo).info or {}
    except Exception as exc:  # noqa: BLE001
        return {"error": str(exc)}
    dy = to_float(info.get("dividendYield"))
    # yfinance a veces entrega 4.5 y a veces 0.045
    if dy is not None and dy > 1:
        dy = dy / 100.0
    return {
        "shares_outstanding": clean_number(info.get("sharesOutstanding")),
        "market_cap": clean_number(info.get("marketCap")),
        "dividend_yield": dy,
        "currency": info.get("currency") or "CLP",
        "financial_currency": info.get("financialCurrency"),
        "short_name": info.get("shortName"),
    }
