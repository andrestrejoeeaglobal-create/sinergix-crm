"""app/compensation.py — Motor de Compensación Canónica Sinergix a 4 Años.
Fuente Única de Verdad (SSOT) alineada con sinergix_compensation.js.
Frontera de dominio: Estrictamente comercial y financiero (Cero variables clínicas / NOM-004).
"""

from typing import Any, Dict

SINERGIX_COMPENSATION_SSOT: Dict[str, Any] = {
    "sponsorRatePerCycle": 500,        # $500.00 MXN por ciclo de 28 días
    "networkCycleRate": 50,            # $50.00 MXN por ciclo en red (28 días)
    "matchingRate7Gen": 0.10,          # 10.0% sobre ingreso por ciclos hasta 7ª generación
    "organizationBonusY1": 50000,      # $50,000.00 MXN Bono de Organización (Año 1)
    "defaultBlockClients": 50,         # Base consolidada de clientes constantes
    "cyclesPerYear": 13,               # 52 semanas / 4 semanas (ciclos de 28 días)
    "y1RampPersonalCycles": 377,       # Rampa Año 1 (1 nuevo Ascendens por semana)
    "y1RampNetworkCycles": 1103,       # Rampa inicial Año 1 de los 4 Sherpas (A1-A4)
    "y1WeightedMatchingCycles": 1813,  # Ciclos ponderados para Seguimiento 10% en Año 1
    "maxAcceleratorReferrals30d": 4,   # Tope de escasez controlada cada 30 días
}


def calculate_sinergix_four_year_plan(block_clients: int = 50) -> Dict[str, Any]:
    """Calcula la proyección canónica a 4 años con paridad exacta de centavo con sinergix_compensation.js."""
    c = SINERGIX_COMPENSATION_SSOT
    # Asegurar rango estricto de negocio [35, 100]
    if block_clients < 35:
        block_clients = 35
    elif block_clients > 100:
        block_clients = 100

    cycles_per_year = c["cyclesPerYear"]  # Inmutable: 13 ciclos/año
    steady_personal_cycles = block_clients * cycles_per_year

    # Año 1: Rampa fija de tracción (52 semanas · 1 Ascendens/sem) + ignición de 4 Sherpas
    pat_y1 = c["y1RampPersonalCycles"] * c["sponsorRatePerCycle"]
    cic_y1 = c["y1RampNetworkCycles"] * c["networkCycleRate"]
    seg_y1 = c["y1WeightedMatchingCycles"] * c["networkCycleRate"] * c["matchingRate7Gen"]
    bono_y1 = c["organizationBonusY1"]
    tot_y1 = pat_y1 + cic_y1 + seg_y1 + bono_y1

    year1 = {
        "year": 1,
        "stageLabel": "Año 1 · Tracción + 4 Sherpas",
        "consolidatedSherpas": 4,
        "activeNetworkClients": 85,
        "personalCycles": c["y1RampPersonalCycles"],
        "networkCycles": c["y1RampNetworkCycles"],
        "patrocinio": float(pat_y1),
        "ciclosRed": float(cic_y1),
        "seguimiento7Gen": float(seg_y1),
        "bonoOrganizacion": float(bono_y1),
        "clpInformativeOnly": float(c["y1RampPersonalCycles"] * c["networkCycleRate"]),
        "totalAnual": float(tot_y1),
        "promedioMensual": float(tot_y1 / 12),
    }

    cohorts = [
        {"year": 2, "stageLabel": "Año 2 · Clientes Estables + Gen 1", "gens": [4, 0, 0, 0, 0, 0, 0]},
        {"year": 3, "stageLabel": "Año 3 · Clientes Estables + Gen 1–2", "gens": [4, 16, 0, 0, 0, 0, 0]},
        {"year": 4, "stageLabel": "Año 4 · Clientes Estables + Gen 1–3", "gens": [4, 16, 64, 0, 0, 0, 0]},
    ]

    timeline = [year1]
    for ch in cohorts:
        gens = ch["gens"]
        consolidated = sum(gens)
        active_net = consolidated * block_clients
        net_cycles = active_net * cycles_per_year
        weighted_units = sum(count * (idx + 1) for idx, count in enumerate(gens))

        pat = steady_personal_cycles * c["sponsorRatePerCycle"]
        cic = net_cycles * c["networkCycleRate"]
        seg = weighted_units * block_clients * cycles_per_year * c["networkCycleRate"] * c["matchingRate7Gen"]
        tot = pat + cic + seg

        timeline.append({
            "year": ch["year"],
            "stageLabel": ch["stageLabel"],
            "consolidatedSherpas": consolidated,
            "activeNetworkClients": active_net,
            "personalCycles": steady_personal_cycles,
            "networkCycles": net_cycles,
            "patrocinio": float(pat),
            "ciclosRed": float(cic),
            "seguimiento7Gen": float(seg),
            "bonoOrganizacion": 0.0,
            "clpInformativeOnly": float(steady_personal_cycles * c["networkCycleRate"]),
            "totalAnual": float(tot),
            "promedioMensual": float(tot / 12),
        })

    acumulado_4_anios = sum(r["totalAnual"] for r in timeline)

    return {
        "timeline": timeline,
        "totalPersonalCycles4Yr": sum(r["personalCycles"] for r in timeline),
        "totalNetworkCycles4Yr": sum(r["networkCycles"] for r in timeline),
        "acumulado4Anios": float(acumulado_4_anios),
        "promedioMensualGlobal48m": float(acumulado_4_anios / 48),
        "totalClpInformative4Yr": float(sum(r["clpInformativeOnly"] for r in timeline)),
    }
