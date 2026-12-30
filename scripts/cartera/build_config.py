#!/usr/bin/env python3
"""Genera cartera/config.json con el universo editable de acciones chilenas."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "cartera" / "config.json"

# ticker, nombre, rut sin DV, sector, kind, eligible, duplicate_group
# kind: operating | bank | afp | holding | special
ROWS = [
    # Lista inicial del dueño
    ("OXIQUIM", "Oxiquim", "80326500", "Químicos", "operating", True, None),
    ("NAVIERA", "Grupo Empresas Navieras", "95134000", "Transporte", "operating", True, None),
    ("SMSAAM", "Sociedad Matriz SAAM", "76196718", "Transporte", "operating", True, None),
    ("EDELMAG", "Edelmag", "88221200", "Utilities", "operating", True, None),
    ("ENELCHILE", "Enel Chile", "76536353", "Utilities", "operating", True, "enel"),
    ("COLBUN", "Colbún", "96505760", "Utilities", "operating", True, None),
    ("ECL", "Engie Energía Chile", "88006900", "Utilities", "operating", True, None),
    ("AGUAS-A", "Aguas Andinas", "61808000", "Sanitarias", "operating", True, "aguas"),
    ("IAM", "Inversiones Aguas Metropolitanas", "77274820", "Sanitarias", "holding", True, "aguas"),
    ("LIPIGAS", "Empresas Lipigas", "96928510", "Gas", "operating", True, None),
    ("GASCO", "Empresas Gasco", "90310000", "Gas", "operating", True, "gasco"),
    ("ANDINA-B", "Embotelladora Andina", "91144000", "Consumo básico", "operating", True, None),
    ("CONCHATORO", "Viña Concha y Toro", "90227000", "Consumo básico", "operating", True, None),
    ("ENAEX", "Enaex", "90266000", "Químicos", "operating", True, None),
    ("ELECMETAL", "Elecmetal", "90320000", "Industrial", "operating", True, None),
    ("PUCOBRE", "Pucobre", "96561560", "Minería", "operating", True, None),
    ("CHILE", "Banco de Chile", "97004000", "Bancos", "bank", True, "luksic"),
    ("HABITAT", "AFP Habitat", "98000100", "AFP", "afp", True, "ilc"),
    ("ILC", "Inversiones La Construcción", "94139000", "Financiero", "holding", True, "ilc"),
    ("ENTEL", "Entel", "92580000", "Telecomunicaciones", "special", False, "entel"),
    ("ALMENDRAL", "Almendral", "94270000", "Telecomunicaciones", "holding", False, "entel"),
    ("CENCOMALLS", "Cencosud Shopping", "76433310", "Inmobiliario", "operating", True, "cencosud"),
    ("GASCOINV", "Gasco Inversiones", "77303281", "Inmobiliario", "special", False, "gasco"),
    ("ZOFRI", "Zofri", "70285500", "Concesiones", "special", False, None),
    ("QUINENCO", "Quiñenco", "91705000", "Holding", "holding", True, "luksic"),
    ("COPEC", "Empresas Copec", "90690000", "Energía", "operating", True, "copec"),
    ("SONDA", "Sonda", "83628100", "Tecnología", "operating", True, None),
    ("CEMENTOS", "Cementos Bío Bío", "91755000", "Materiales", "special", False, None),
    # Resto de la Bolsa, cuando hay datos
    ("AAISA", "AISA", None, "Holding", "holding", True, None),
    ("AFPCAPITAL", "AFP Capital", "98000000", "AFP", "afp", True, None),
    ("ANDINA-A", "Embotelladora Andina A", "91144000", "Consumo básico", "operating", True, None),
    ("ANTARCHILE", "AntarChile", "96556310", "Energía", "holding", True, "copec"),
    ("AZULAZUL", "Azul Azul", "76838140", "Otros", "special", False, None),
    ("BANVIDA", "Banvida", "96882560", "Financiero", "holding", True, None),
    ("BCI", "Bci", "97006000", "Bancos", "bank", True, None),
    ("BESALCO", "Besalco", "92434000", "Construcción", "operating", True, None),
    ("BICE", "Bicecorp", "85741000", "Bancos", "holding", True, None),
    ("BLUMAR", "Blumar", "80860400", "Alimentos", "operating", True, None),
    ("CAMANCHACA", "Camanchaca", "93711000", "Alimentos", "operating", True, None),
    ("CAP", "CAP", "91297000", "Materiales", "operating", True, None),
    ("CAROZZI", "Carozzi", "96591040", "Alimentos", "operating", True, None),
    ("CCU", "CCU", "90413000", "Consumo básico", "operating", True, None),
    ("CENCOSUD", "Cencosud", "93834000", "Retail", "operating", True, "cencosud"),
    ("CGE", "CGE", "76411321", "Utilities", "operating", True, None),
    ("CMPC", "Empresas CMPC", "90222000", "Forestal", "operating", True, None),
    ("COLOCOLO", "Blanco y Negro", "99589230", "Otros", "special", False, None),
    ("COPEVAL", "Copeval", "81290800", "Agro", "operating", True, None),
    ("CRISTALES", "Cristalerías de Chile", "90331000", "Industrial", "operating", True, None),
    ("CUPRUM", "AFP Cuprum", "76240079", "AFP", "afp", True, None),
    ("DUNCANFOX", "Duncan Fox", "96761990", "Holding", "holding", True, None),
    ("EDELPA", "Edelpa", "89996200", "Industrial", "operating", True, None),
    ("EMBONOR-B", "Coca-Cola Embonor", "93281000", "Consumo básico", "operating", True, None),
    ("EMILIANA", "Viñedos Emiliana", "96512200", "Consumo básico", "operating", True, None),
    ("ENELAM", "Enel Américas", "94271000", "Utilities", "operating", True, "enel"),
    ("ENELGXCH", "Enel Generación Chile", "91081000", "Utilities", "operating", True, "enel"),
    ("ENELDXCH", "Enel Distribución Chile", "96800570", "Utilities", "operating", True, "enel"),
    ("ENJOY", "Enjoy", "96970380", "Otros", "special", False, None),
    ("FALABELLA", "Falabella", "90749000", "Retail", "operating", True, None),
    ("FORUS", "Forus", "86963200", "Retail", "operating", True, None),
    ("FROWARD", "Cabo Froward", "96723320", "Transporte", "operating", True, None),
    ("HITES", "Hites", "96947020", "Retail", "operating", True, None),
    ("IANSA", "Iansa", "91550000", "Alimentos", "operating", True, None),
    ("INDISA", "Indisa", "92051000", "Salud", "operating", True, None),
    ("INGEVEC", "Ingevec", "76016541", "Construcción", "operating", True, None),
    ("INVERCAP", "Invercap", "96708470", "Holding", "holding", True, "cap"),
    ("ITAUCL", "Itaú Chile", "97023000", "Bancos", "bank", True, None),
    ("LASCONDES", "Clínica Las Condes", "93930000", "Salud", "operating", True, None),
    ("LTM", "LATAM Airlines", "89862200", "Transporte", "special", False, None),
    ("MALLPLAZA", "Mallplaza", "76017019", "Inmobiliario", "operating", True, None),
    ("MANQUEHUE", "GTD Manquehue", "93737000", "Telecomunicaciones", "operating", True, None),
    ("MASISA", "Masisa", "96802690", "Forestal", "operating", True, None),
    ("MINERA", "Minera Valparaíso", "90412000", "Holding", "holding", True, None),
    ("MOLYMET", "Molymet", "93628000", "Minería", "operating", True, None),
    ("MULTI X", "Multi X", "76672100", "Alimentos", "operating", True, None),
    ("NUTRAVALOR", "Nutravalor", "91643000", "Holding", "holding", True, None),
    ("PAMPA", "Pampa Investments", "96532830", "Holding", "holding", True, "sqm"),
    ("PARAUCO", "Parque Arauco", "94627000", "Inmobiliario", "operating", True, None),
    ("PAZ", "Paz Corp", "76488180", "Construcción", "operating", True, None),
    ("PEHUENCHE", "Pehuenche", "96504980", "Utilities", "operating", True, "enel"),
    ("PLANVITAL", "AFP PlanVital", "98001200", "AFP", "afp", True, None),
    ("POLPAICO", "Polpaico", "91337000", "Materiales", "operating", True, None),
    ("PROVIDA", "AFP Provida", "76265736", "AFP", "afp", True, None),
    ("RIPLEY", "Ripley", "99579730", "Retail", "operating", True, None),
    ("SALFACORP", "SalfaCorp", "96885880", "Construcción", "operating", True, None),
    ("SALMOCAM", "Salmones Camanchaca", "76065596", "Alimentos", "operating", True, None),
    ("SK", "Sigdo Koppers", "99598300", "Industrial", "operating", True, None),
    ("SMU", "SMU", "76012676", "Retail", "operating", True, None),
    ("SOCOVESA", "Socovesa", "94840000", "Construcción", "operating", True, None),
    ("SOQUICOM", "Soquimich Comercial", "79768170", "Químicos", "operating", True, "sqm"),
    ("SQM-B", "SQM", "93007000", "Minería", "operating", True, "sqm"),
    ("TRICOT", "Tricot", "76266594", "Retail", "operating", True, None),
    ("VAPORES", "Vapores", "90160000", "Transporte", "operating", True, "luksic"),
    ("VSPT", "Viña San Pedro Tarapacá", "91041000", "Consumo básico", "operating", True, "ccu"),
    ("WATTS", "Watts", "92236000", "Alimentos", "operating", True, None),
    ("BSANTANDER", "Santander Chile", "97036000", "Bancos", "bank", True, None),
    ("SECURITY", "Grupo Security", "96604380", "Financiero", "holding", False, None),
    ("ORO BLANCO", "Pampa / Oro Blanco hist.", "96532830", "Holding", "holding", False, "sqm"),
]


def yahoo_of(ticker: str) -> str:
    return ticker.replace(" ", "-") + ".SN"


def rut_body(rut: str | None) -> str | None:
    if not rut:
        return None
    return rut.replace(".", "").replace("-", "")[:-1] if "-" in rut else rut


def main() -> None:
    stocks = []
    seen = set()
    for ticker, name, rut, sector, kind, eligible, group in ROWS:
        if ticker in seen:
            continue
        seen.add(ticker)
        stocks.append(
            {
                "ticker": ticker,
                "yahoo": "MULTIX.SN" if ticker == "MULTI X" else yahoo_of(ticker),
                "name": name,
                "rut": rut,
                "sector": sector,
                "kind": kind,
                "eligible": eligible,
                "duplicate_group": group,
                "illiquid": False,
                "shares": 0,
                "cost_clp": None,
                "active": ticker != "CEMENTOS",
                "priority": ticker in {
                    "OXIQUIM","NAVIERA","SMSAAM","EDELMAG","ENELCHILE","COLBUN","ECL","AGUAS-A","IAM",
                    "LIPIGAS","GASCO","ANDINA-B","CONCHATORO","ENAEX","ELECMETAL","PUCOBRE","CHILE",
                    "HABITAT","ILC","ENTEL","ALMENDRAL","CENCOMALLS","GASCOINV","ZOFRI","QUINENCO",
                    "COPEC","SONDA","CEMENTOS",
                },
            }
        )
    payload = {
        "universe_name": "Bolsa de Santiago",
        "universe_note": "Lista editable. Agregue o quite tickers, cambie eligible a false para sacar una empresa del filtro por defecto, y complete shares/cost_clp si quiere seguir una cartera propia.",
        "price_history_years": 16,
        "fundamentals_start_year": 2012,
        "fx_yahoo": "USDCLP=X",
        "filters": {
            "min_yield": 0.06,
            "max_net_debt_ebitda": 2.0,
            "discard_net_debt_ebitda": 4.0,
            "min_roe": 0.15,
            "max_pe": 12.0,
            "min_fcf_positive_years": 4,
            "fcf_lookback_years": 5,
            "min_fcf_dividend_cover": 1.2,
            "min_payout": 0.40,
            "max_payout": 0.80,
            "min_dividend_years": 5,
            "require_non_negative_real_cagr": True,
            "required_yield": 0.07,
            "extra_margin": 0.15,
        },
        "portfolio_limits": {
            "max_weight_company": 0.10,
            "max_weight_illiquid": 0.05,
            "max_weight_sector": 0.20,
        },
        "stocks": stocks,
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {OUT} with {len(stocks)} stocks")


if __name__ == "__main__":
    main()
