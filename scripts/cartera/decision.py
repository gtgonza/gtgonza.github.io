"""Combina el filtro cuantitativo con la investigación fundamental."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any


VALUATION_CLASSES = [
    "Excepcionalmente barata",
    "Atractiva",
    "Razonable",
    "Exigente",
    "Sobrevalorada",
    "No valorizable",
]


def _parse_date(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d")
    except ValueError:
        return None


def research_is_recent(research: dict[str, Any] | None, asof: str, max_days: int = 365) -> bool:
    if not research or research.get("analysis_status") != "completed":
        return False
    day = _parse_date(research.get("analysis_date"))
    now = _parse_date(asof)
    if not day or not now:
        return False
    return now - day <= timedelta(days=max_days)


def provisional_valuation(price: float | None, max_entry: float | None) -> str:
    if price is None or not max_entry:
        return "No valorizable"
    ratio = price / max_entry
    if ratio <= 0.85:
        return "Excepcionalmente barata"
    if ratio <= 1.0:
        return "Atractiva"
    if ratio <= 1.15:
        return "Razonable"
    if ratio <= 1.40:
        return "Exigente"
    return "Sobrevalorada"


def open_high_risk(research: dict[str, Any]) -> bool:
    for event in research.get("risk_events") or []:
        severity = str(event.get("severity") or "").lower()
        if severity in {"alta", "high", "critica", "crítica"} and not event.get("resolved"):
            return True
    return False


def decide(row: dict[str, Any], research: dict[str, Any] | None, filters: dict[str, Any], asof: str) -> dict[str, Any]:
    price = row.get("price")
    quant_verdict = row.get("verdict")
    quant_max = row.get("max_entry_price")
    threshold = float(filters.get("min_business_quality_score") or 70)
    recent = research_is_recent(research, asof, int(filters.get("research_max_age_days") or 365))
    score = None if not research else research.get("business_quality_score")
    research_max = None if not research else research.get("maximum_entry_price")
    valuation = None if not research else research.get("valuation_class")
    valuation_source = "investigación" if valuation else "provisional"
    if not valuation:
        valuation = provisional_valuation(price, research_max or quant_max)

    if score is not None:
        quality_label = f"{score:.0f}/100"
    elif research and research.get("analysis_status") == "completed":
        quality_label = "Sin puntaje"
    else:
        quality_label = "Sin analizar"
    disagreement = False
    reasons = []

    if not research or research.get("analysis_status") in {None, "pending"}:
        decision = "COMPRAR provisional — falta análisis fundamental" if quant_verdict == "COMPRAR" else "Investigar"
        reasons.append("No hay investigación fundamental completa.")
    elif research.get("analysis_status") != "completed" or not recent:
        decision = "Investigar"
        reasons.append("La investigación no está completa o tiene más de 12 meses.")
    elif research.get("investment_veto"):
        decision = "Descartar"
        reasons.append("La investigación marca un veto de inversión.")
    elif open_high_risk(research):
        decision = "Esperar resolución de riesgo material"
        reasons.append("Hay un riesgo alto abierto.")
    elif score is None or score < threshold:
        decision = "Descartar" if score is not None else "Investigar"
        reasons.append("El puntaje de calidad no alcanza el mínimo." if score is not None else "La investigación no trae puntaje de calidad.")
    elif not row.get("passes_quality"):
        decision = "Descartar"
        reasons.append("No pasa los filtros cuantitativos de calidad.")
    else:
        entry = research_max if research_max is not None else quant_max
        action = research.get("investment_action") or ""
        if price is not None and entry is not None and price <= entry and action in {"COMPRAR CON MARGEN DE SEGURIDAD", "ACUMULAR GRADUALMENTE", ""}:
            decision = "COMPRAR" if action != "ACUMULAR GRADUALMENTE" else "Acumular"
            reasons.append("Calidad cuantitativa, investigación reciente, puntaje suficiente y precio bajo el máximo.")
        elif action == "ACUMULAR GRADUALMENTE":
            decision = "Acumular"
        elif action == "DESCARTAR":
            decision = "Descartar"
        elif action == "ESPERAR RESOLUCIÓN DE RIESGO MATERIAL":
            decision = "Esperar resolución de riesgo material"
        else:
            decision = "Esperar"
            reasons.append("El negocio puede calzar, pero el precio de hoy no es la entrada.")

    research_action = None if not research else research.get("investment_action")
    if research_action:
        buy_research = research_action in {"COMPRAR CON MARGEN DE SEGURIDAD", "ACUMULAR GRADUALMENTE"}
        buy_quant = quant_verdict == "COMPRAR"
        disagreement = buy_research != buy_quant or (
            research_action == "DESCARTAR" and quant_verdict != "No calza"
        )

    return {
        "calidad": quality_label,
        "calidad_score": score,
        "valorizacion": valuation,
        "valorizacion_fuente": valuation_source,
        "decision": decision,
        "decision_reasons": reasons,
        "research_action": research_action,
        "research_status": None if not research else research.get("analysis_status"),
        "research_disagrees": disagreement,
        "research_max_entry_price": research_max,
    }


def build_queue(rows: list[dict[str, Any]], research_by_ticker: dict[str, dict[str, Any]], asof: str) -> list[dict[str, Any]]:
    queued = []
    for row in rows:
        research = research_by_ticker.get(row["ticker"])
        recent = research_is_recent(research, asof)
        stale = bool(research) and (research.get("analysis_status") == "review_required" or not recent)
        no_research = not research or research.get("analysis_status") in {None, "pending", "incomplete"}
        comprar_sin = row.get("verdict") == "COMPRAR" and no_research
        distance = row.get("price_vs_max")
        if distance is None and row.get("price") and row.get("max_entry_price"):
            distance = row["price"] / row["max_entry_price"] - 1
        queued.append(
            {
                "ticker": row["ticker"],
                "name": row.get("name"),
                "quantitative_verdict": row.get("verdict"),
                "decision": row.get("decision"),
                "price": row.get("price"),
                "max_entry_price": row.get("max_entry_price"),
                "price_vs_max": distance,
                "analysis_status": None if not research else research.get("analysis_status"),
                "analysis_date": None if not research else research.get("analysis_date"),
                "priority_group": 0 if comprar_sin else 1 if stale else 2,
                "reason": (
                    "COMPRAR cuantitativo sin investigación"
                    if comprar_sin
                    else "Investigación vencida o marcada para revisión"
                    if stale
                    else "Cercanía al precio máximo de entrada"
                ),
            }
        )
    queued.sort(
        key=lambda item: (
            item["priority_group"],
            9 if item["price_vs_max"] is None else abs(item["price_vs_max"]),
            item["ticker"],
        )
    )
    for i, item in enumerate(queued, start=1):
        item["priority"] = i
    return queued
