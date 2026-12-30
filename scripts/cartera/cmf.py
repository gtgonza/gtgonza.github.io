"""Descarga y parseo de estados financieros IFRS/XBRL publicados por la CMF."""

from __future__ import annotations

import io
import time
import zipfile
from typing import Any
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup
from lxml import etree

from util import to_float

# Misma ficha pública que usa descargador-cmf: POST de "Consultar" y enlace firmado.
ENTIDAD_URL = "https://www.cmfchile.cl/institucional/mercados/entidad.php"
CMF_PAGE = (
    ENTIDAD_URL
    + "?mercado=V&rut={rut}&grupo=&tipoentidad=RVEMI&row=&vig=VI"
    "&control=svs&pestania=3&forma=C&mm={mm}&aa={aa}&tipo=C&tipo_norma=IFRS"
)
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Accept-Language": "es-CL,es;q=0.9",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}
XBRLI = "http://www.xbrl.org/2003/instance"
XBRLDI = "http://xbrl.org/2006/xbrldi"

CONCEPTS = {
    "revenue": ["Revenue", "RevenueFromContractsWithCustomers", "RevenueFromSaleOfGoods"],
    "gross_profit": ["GrossProfit"],
    "operating_income": ["ProfitLossFromOperatingActivities"],
    "net_income": ["ProfitLoss"],
    "net_income_parent": ["ProfitLossAttributableToOwnersOfParent"],
    "interest_expense": ["InterestExpense", "FinanceCosts", "BorrowingCostsRecognisedAsExpense"],
    "tax": ["IncomeTaxExpenseContinuingOperations"],
    "da": ["DepreciationAndAmortisationExpense", "DepreciationAmortisationAndImpairmentLossReversalOfImpairmentLossRecognisedInProfitOrLoss"],
    "assets": ["Assets"],
    "liabilities": ["Liabilities"],
    "equity": ["Equity"],
    "equity_parent": ["EquityAttributableToOwnersOfParent"],
    "cash": ["CashAndCashEquivalents"],
    "shares": ["NumberOfSharesOutstanding", "NumberOfSharesIssuedAndFullyPaid", "NumberOfSharesIssued"],
    "cfo": ["CashFlowsFromUsedInOperatingActivities"],
    "capex": [
        "PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities",
        "PurchaseOfPropertyPlantAndEquipmentIntangibleAssetsOtherThanGoodwillInvestmentPropertyAndOtherNoncurrentAssets",
        "PurchaseOfInvestmentProperty",
    ],
    "dividends_paid": ["DividendsPaidClassifiedAsFinancingActivities", "DividendsPaid"],
    "financial_liabilities": ["FinancialLiabilities"],
    "other_financial_liabilities": ["OtherFinancialLiabilities"],
    "lease_liabilities": ["LeaseLiabilities"],
    "borrowings": ["Borrowings"],
    "current_borrowings": ["CurrentBorrowingsAndCurrentPortionOfNoncurrentBorrowings", "ShorttermBorrowings", "CurrentBorrowings"],
    "noncurrent_borrowings": ["NoncurrentBorrowings", "LongtermBorrowings", "NoncurrentPortionOfNoncurrentBorrowings"],
    "current_financial_liabilities": ["CurrentFinancialLiabilities"],
    "noncurrent_financial_liabilities": ["NoncurrentFinancialLiabilities"],
}

SESSION = requests.Session()
SESSION.headers.update(HEADERS)


def _get(url: str, timeout: int = 60) -> requests.Response:
    last_error = None
    for attempt in range(4):
        try:
            response = SESSION.get(url, timeout=timeout)
            if response.status_code == 200:
                return response
            last_error = RuntimeError(f"HTTP {response.status_code} for {url}")
        except Exception as exc:  # noqa: BLE001
            last_error = exc
        time.sleep(1.2 * (attempt + 1))
    raise RuntimeError(str(last_error))


def _consult_period(rut: str, year: int, month: int, norma: str) -> tuple[str, BeautifulSoup]:
    """Reproduce el POST de Consultar del descargador CMF del dueño."""
    params = {
        "mercado": "V",
        "rut": rut,
        "grupo": "",
        "tipoentidad": "RVEMI",
        "row": "",
        "vig": "VI",
        "control": "svs",
        "pestania": "3",
    }
    data = {
        "forma": "P",
        "mm": f"{month:02d}",
        "aa": str(year),
        "tipo": "C",
        "tipo_norma": norma,
    }
    last_error = None
    for attempt in range(4):
        try:
            response = SESSION.post(ENTIDAD_URL, params=params, data=data, timeout=60)
            if response.status_code == 200:
                page = response.url or ENTIDAD_URL
                return page, BeautifulSoup(response.text, "lxml")
            last_error = RuntimeError(f"HTTP {response.status_code}")
        except Exception as exc:  # noqa: BLE001
            last_error = exc
        time.sleep(1.2 * (attempt + 1))
    raise RuntimeError(str(last_error))


def find_xbrl_url(rut: str, year: int, month: int) -> str | None:
    # IFRS primero; si el emisor aún no tenía IFRS, el descargador reintenta NCH.
    for norma in ("IFRS", "NCH"):
        try:
            page, soup = _consult_period(rut, year, month, norma)
        except Exception:
            continue
        for anchor in soup.find_all("a", href=True):
            href = anchor["href"]
            text = " ".join(anchor.get_text(" ", strip=True).split())
            if text == "Estados financieros (XBRL)" or (
                "verarchivo.php" in href and "XBRL" in text and "Estados financieros" in text
            ):
                return urljoin(page, href)
    return None


def download_xbrl_instance(url: str) -> bytes | None:
    response = _get(url, timeout=90)
    content = response.content
    if content[:2] != b"PK":
        return None
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        names = archive.namelist()
        preferred = [n for n in names if n.lower().endswith(".xbrl")]
        if not preferred:
            preferred = [n for n in names if n.lower().endswith(".xml") and "dim_" not in n.lower()]
        if not preferred:
            return None
        preferred.sort(key=lambda n: archive.getinfo(n).file_size, reverse=True)
        return archive.read(preferred[0])


def _plain_contexts(root: etree._Element) -> dict[str, dict[str, Any]]:
    contexts = {}
    for ctx in root.findall(f".//{{{XBRLI}}}context"):
        dims = ctx.findall(f".//{{{XBRLDI}}}explicitMember") + ctx.findall(f".//{{{XBRLDI}}}typedMember")
        if dims:
            continue
        start = ctx.find(f".//{{{XBRLI}}}startDate")
        end = ctx.find(f".//{{{XBRLI}}}endDate")
        instant = ctx.find(f".//{{{XBRLI}}}instant")
        contexts[ctx.get("id")] = {
            "start": None if start is None else start.text,
            "end": instant.text if instant is not None else (None if end is None else end.text),
            "instant": instant is not None,
        }
    return contexts


def _units(root: etree._Element) -> dict[str, str]:
    units = {}
    for unit in root.findall(f".//{{{XBRLI}}}unit"):
        measures = [m.text or "" for m in unit.findall(f".//{{{XBRLI}}}measure")]
        units[unit.get("id")] = measures[0] if measures else ""
    return units


def _currency_from_unit(unit: str | None) -> str | None:
    if not unit:
        return None
    if ":" in unit:
        return unit.split(":")[-1]
    if unit in {"CLP", "USD", "EUR"}:
        return unit
    return None


def parse_xbrl(instance: bytes, period_end: str, months: int) -> dict[str, Any]:
    root = etree.fromstring(instance)
    contexts = _plain_contexts(root)
    units = _units(root)
    year = int(period_end[:4])
    ytd_start = f"{year}-01-01"
    prev_ytd_end = f"{year - 1}{period_end[4:]}"
    prev_ytd_start = f"{year - 1}-01-01"

    wanted = {name for names in CONCEPTS.values() for name in names}
    facts: dict[tuple[str, str, str | None], tuple[float, str | None]] = {}
    currency = None
    for element in root:
        if not isinstance(element.tag, str):
            continue
        local = etree.QName(element).localname
        if local not in wanted:
            continue
        ctx = contexts.get(element.get("contextRef") or "")
        if not ctx:
            continue
        value = to_float(element.text)
        if value is None:
            continue
        unit = units.get(element.get("unitRef") or "", element.get("unitRef"))
        if currency is None:
            currency = _currency_from_unit(unit)
        key_end = ctx["end"]
        key_start = None if ctx["instant"] else ctx["start"]
        facts[(local, key_end or "", key_start)] = (value, unit)

    def instant(names: list[str], day: str) -> float | None:
        for name in names:
            hit = facts.get((name, day, None))
            if hit:
                return hit[0]
        return None

    def duration(names: list[str], start: str, end: str) -> float | None:
        for name in names:
            hit = facts.get((name, end, start))
            if hit:
                return hit[0]
        return None

    current = {field: duration(names, ytd_start, period_end) for field, names in CONCEPTS.items() if field not in {
        "assets", "liabilities", "equity", "equity_parent", "cash", "shares",
        "financial_liabilities", "other_financial_liabilities", "lease_liabilities",
        "borrowings", "current_borrowings", "noncurrent_borrowings",
        "current_financial_liabilities", "noncurrent_financial_liabilities",
    }}
    stocks = {field: instant(names, period_end) for field, names in CONCEPTS.items() if field in {
        "assets", "liabilities", "equity", "equity_parent", "cash", "shares",
        "financial_liabilities", "other_financial_liabilities", "lease_liabilities",
        "borrowings", "current_borrowings", "noncurrent_borrowings",
        "current_financial_liabilities", "noncurrent_financial_liabilities",
    }}
    previous = {field: duration(names, prev_ytd_start, prev_ytd_end) for field, names in CONCEPTS.items() if field in current}

    debt = _debt_from_parts(stocks)
    capex = current.get("capex")
    cfo = current.get("cfo")
    fcf = None
    if cfo is not None and capex is not None:
        fcf = cfo - abs(capex)
    ebitda = None
    if current.get("operating_income") is not None and current.get("da") is not None:
        ebitda = current["operating_income"] + abs(current["da"])

    kind = "annual" if months == 12 else {3: "Q1", 6: "Q2", 9: "Q3"}.get(months, "other")
    row = {
        "period_end": period_end,
        "kind": kind,
        "months": months,
        "currency": currency,
        "source": "cmf_xbrl",
        "revenue": current.get("revenue"),
        "gross_profit": current.get("gross_profit"),
        "operating_income": current.get("operating_income"),
        "ebitda": ebitda,
        "da": None if current.get("da") is None else abs(current["da"]),
        "net_income": current.get("net_income"),
        "net_income_parent": current.get("net_income_parent") or current.get("net_income"),
        "interest_expense": None if current.get("interest_expense") is None else abs(current["interest_expense"]),
        "tax": current.get("tax"),
        "assets": stocks.get("assets"),
        "liabilities": stocks.get("liabilities"),
        "equity": stocks.get("equity"),
        "equity_parent": stocks.get("equity_parent") or stocks.get("equity"),
        "cash": stocks.get("cash"),
        "debt": debt,
        "shares": stocks.get("shares"),
        "cfo": cfo,
        "capex": None if capex is None else abs(capex),
        "fcf": fcf,
        "dividends_paid": None if current.get("dividends_paid") is None else abs(current["dividends_paid"]),
        "prev_ytd": {
            "period_end": prev_ytd_end,
            "revenue": previous.get("revenue"),
            "operating_income": previous.get("operating_income"),
            "ebitda": None if previous.get("operating_income") is None or previous.get("da") is None else previous["operating_income"] + abs(previous["da"]),
            "net_income": previous.get("net_income"),
            "net_income_parent": previous.get("net_income_parent") or previous.get("net_income"),
            "cfo": previous.get("cfo"),
            "capex": None if previous.get("capex") is None else abs(previous["capex"]),
            "fcf": None if previous.get("cfo") is None or previous.get("capex") is None else previous["cfo"] - abs(previous["capex"]),
            "interest_expense": None if previous.get("interest_expense") is None else abs(previous["interest_expense"]),
        },
    }
    return row


def _debt_from_parts(stocks: dict[str, float | None]) -> float | None:
    if stocks.get("financial_liabilities") is not None:
        return stocks["financial_liabilities"]
    current = stocks.get("current_borrowings")
    noncurrent = stocks.get("noncurrent_borrowings")
    if current is not None or noncurrent is not None:
        return (current or 0.0) + (noncurrent or 0.0)
    other = stocks.get("other_financial_liabilities")
    leases = stocks.get("lease_liabilities")
    if other is not None or leases is not None:
        return (other or 0.0) + (leases or 0.0)
    current_fl = stocks.get("current_financial_liabilities")
    noncurrent_fl = stocks.get("noncurrent_financial_liabilities")
    if current_fl is not None or noncurrent_fl is not None:
        return (current_fl or 0.0) + (noncurrent_fl or 0.0)
    if stocks.get("borrowings") is not None:
        return stocks["borrowings"]
    return None


def fetch_cmf_period(rut: str, year: int, month: int) -> dict[str, Any] | None:
    url = find_xbrl_url(rut, year, month)
    if not url:
        return None
    instance = download_xbrl_instance(url)
    if not instance:
        return None
    period_end = {3: f"{year}-03-31", 6: f"{year}-06-30", 9: f"{year}-09-30", 12: f"{year}-12-31"}[month]
    months = month if month != 12 else 12
    row = parse_xbrl(instance, period_end, months)
    row["cmf_url"] = CMF_PAGE.format(rut=rut, mm=f"{month:02d}", aa=year)
    row["xbrl_url"] = url
    return row
