"""app/compensation.py — Motor de Compensación Canónica Sinergix a 4 Años.
Fuente Única de Verdad (SSOT) alineada con sinergix_compensation.js.
Frontera de dominio: Estrictamente comercial y financiero (Cero variables clínicas / NOM-004).
Versión 2.1 · Reserva de Rango, Beneficio Automotriz y Horizontes 2030 con Safe-Bridge.
"""

from typing import Any, Dict, List

SINERGIX_COMPENSATION_SSOT: Dict[str, Any] = {
    "sponsorRatePerCycle": 500,        # $500.00 MXN por ciclo de 28 días
    "networkCycleRate": 50,            # $50.00 MXN por ciclo en red (28 días)
    "matchingRate7Gen": 0.10,          # 10.0% sobre ingreso por ciclos hasta 7.ª generación
    "organizationBonusY1": 50000,      # $50,000.00 MXN Bono de Organización (Año 1)
    "defaultBlockClients": 50,         # Base consolidada de clientes constantes
    "minQualificationClients": 50,     # Umbral mínimo por bloque para liberar Reserva de Rango
    "cyclesPerYear": 13,               # 52 semanas / 4 semanas (ciclos de 28 días)
    "y1RampPersonalCycles": 377,       # Rampa Año 1 (1 nuevo Ascendens por semana)
    "y1RampNetworkCycles": 1103,       # Rampa inicial Año 1 de los 4 Sherpas (A1-A4)
    "y1WeightedMatchingCycles": 1813,  # Ciclos ponderados para Seguimiento 10% en Año 1
    "maxAcceleratorReferrals30d": 4,   # Tope de escasez controlada cada 30 días
    "rankReserveLadder": {
        1: {
            "rankId": "BASE_SHERPA",
            "rankName": "Hito Base Personal · 4 Sherpas en Rampa",
            "symmetryReq": "50 Clientes Directos + 2 Reg. / 2 Eq. en rampa",
            "reserveWithdrawal": 0.0,
            "carFinancingCap": 0.0,
        },
        2: {
            "rankId": "DIR_CIUDAD",
            "rankName": "1. Director de Ciudad",
            "symmetryReq": "2 Calificados Registro / 2 Equilibrio",
            "reserveWithdrawal": 18000.0,
            "carFinancingCap": 0.0,
        },
        3: {
            "rankId": "DIR_ESTATAL",
            "rankName": "2. Director Estatal",
            "symmetryReq": "2 Dir. de Ciudad Registro / 2 Equilibrio",
            "reserveWithdrawal": 75000.0,
            "carFinancingCap": 0.0,
        },
        4: {
            "rankId": "DIR_REGIONAL",
            "rankName": "3. Director Regional",
            "symmetryReq": "2 Dir. Estatal Registro / 2 Equilibrio",
            "reserveWithdrawal": 150000.0,
            "carFinancingCap": 800000.0,
        },
    },
    "upperHorizons2030": [
        "4. Director Nacional (2 Dir. Regional Reg. / 2 Eq.)",
        "5. Director Internacional (2 Dir. Nacional Reg. / 2 Eq.)",
        "6. Director Mundial (2 Dir. Internacional Reg. / 2 Eq.)",
        "7. Socio Accionista (2 Dir. Mundial Reg. / 2 Eq.)",
    ],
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
    qualifies_rank_reserve = block_clients >= c["minQualificationClients"]
    steady_personal_cycles = block_clients * cycles_per_year

    # Año 1: Rampa fija de tracción (52 semanas · 1 Ascendens/sem) + ignición de 4 Sherpas
    r1 = c["rankReserveLadder"][1]
    pat_y1 = c["y1RampPersonalCycles"] * c["sponsorRatePerCycle"]
    cic_y1 = c["y1RampNetworkCycles"] * c["networkCycleRate"]
    seg_y1 = c["y1WeightedMatchingCycles"] * c["networkCycleRate"] * c["matchingRate7Gen"]
    bono_y1 = c["organizationBonusY1"]
    subtotal_y1 = float(pat_y1 + cic_y1 + seg_y1 + bono_y1)

    year1 = {
        "year": 1,
        "stageLabel": "Año 1 · Tracción + 4 Sherpas",
        "rankName": r1["rankName"],
        "symmetryReq": r1["symmetryReq"],
        "consolidatedSherpas": 4,
        "activeNetworkClients": 85,
        "personalCycles": c["y1RampPersonalCycles"],
        "networkCycles": c["y1RampNetworkCycles"],
        "patrocinio": float(pat_y1),
        "ciclosRed": float(cic_y1),
        "seguimiento7Gen": float(seg_y1),
        "bonoOrganizacion": float(bono_y1),
        "subtotalOperativo": subtotal_y1,
        "promedioMensualOperativo": float(subtotal_y1 / 12.0),
        "retiroReserva": 0.0,
        "totalLiquidoAnual": subtotal_y1,
        "promedioMensualLiquido": float(subtotal_y1 / 12.0),
        "carFinancingCapInfo": 0.0,
        "clpInformativeOnly": float(c["y1RampPersonalCycles"] * c["networkCycleRate"]),
        # Alias Safe-Bridge: Preserva paridad con suite de tests y contratos API
        "totalAnual": subtotal_y1,
        "promedioMensual": float(subtotal_y1 / 12.0),
    }

    cohorts = [
        {"year": 2, "stageLabel": "Año 2 · 50 Clientes + Gen 1", "gens": [4, 0, 0, 0, 0, 0, 0]},
        {"year": 3, "stageLabel": "Año 3 · 50 Clientes + Gen 1–2", "gens": [4, 16, 0, 0, 0, 0, 0]},
        {"year": 4, "stageLabel": "Año 4 · 50 Clientes + Gen 1–3", "gens": [4, 16, 64, 0, 0, 0, 0]},
    ]

    timeline: List[Dict[str, Any]] = [year1]
    for ch in cohorts:
        year_num = ch["year"]
        ladder = c["rankReserveLadder"][year_num]
        gens = ch["gens"]
        consolidated = sum(gens)
        active_net = consolidated * block_clients
        net_cycles = active_net * cycles_per_year
        weighted_units = sum(count * (idx + 1) for idx, count in enumerate(gens))

        pat = float(steady_personal_cycles * c["sponsorRatePerCycle"])
        cic = float(net_cycles * c["networkCycleRate"])
        seg = float(weighted_units * block_clients * cycles_per_year * c["networkCycleRate"] * c["matchingRate7Gen"])
        subtot = pat + cic + seg

        retiro = float(ladder["reserveWithdrawal"]) if qualifies_rank_reserve else 0.0
        tot_liquido = subtot + retiro
        car_cap = float(ladder["carFinancingCap"]) if qualifies_rank_reserve else 0.0

        timeline.append({
            "year": year_num,
            "stageLabel": ch["stageLabel"],
            "rankName": ladder["rankName"],
            "symmetryReq": ladder["symmetryReq"],
            "consolidatedSherpas": consolidated,
            "activeNetworkClients": active_net,
            "personalCycles": steady_personal_cycles,
            "networkCycles": net_cycles,
            "patrocinio": pat,
            "ciclosRed": cic,
            "seguimiento7Gen": seg,
            "bonoOrganizacion": 0.0,
            "subtotalOperativo": subtot,
            "promedioMensualOperativo": float(subtot / 12.0),
            "retiroReserva": retiro,
            "totalLiquidoAnual": tot_liquido,
            "promedioMensualLiquido": float(tot_liquido / 12.0),
            "carFinancingCapInfo": car_cap,
            "clpInformativeOnly": float(steady_personal_cycles * c["networkCycleRate"]),
            # Alias Safe-Bridge: Preserva paridad con suite de tests y contratos API
            "totalAnual": subtot,
            "promedioMensual": float(subtot / 12.0),
        })

    acumulado_operativo = sum(r["subtotalOperativo"] for r in timeline)
    acumulado_reserva = sum(r["retiroReserva"] for r in timeline)
    gran_total_liquido = acumulado_operativo + acumulado_reserva

    ladder4 = c["rankReserveLadder"][4]
    car_cap_reg = float(ladder4["carFinancingCap"]) if qualifies_rank_reserve else 0.0
    car_down_payment = float(ladder4["reserveWithdrawal"]) if qualifies_rank_reserve else 0.0
    pct_enganche = round((car_down_payment / car_cap_reg) * 100.0, 2) if car_cap_reg > 0 else 0.0

    return {
        "blockClients": block_clients,
        "cyclesPerYear": cycles_per_year,
        "qualifiesRankReserve": qualifies_rank_reserve,
        "timeline": timeline,
        "totalPersonalCycles4Yr": sum(r["personalCycles"] for r in timeline),
        "totalNetworkCycles4Yr": sum(r["networkCycles"] for r in timeline),
        "acumuladoOperativo4Anios": float(acumulado_operativo),
        "promedioMensualOperativo48m": float(acumulado_operativo / 48.0),
        "acumuladoReserva4Anios": float(acumulado_reserva),
        "granTotalLiquido4Anios": float(gran_total_liquido),
        "promedioMensualLiquido48m": float(gran_total_liquido / 48.0),
        "beneficioAutomotrizInfo": {
            "topeFinanciamiento": car_cap_reg,
            "engancheReserva": car_down_payment,
            "porcentajeEnganche": pct_enganche,
            "saldoMaximoFinanciar": car_cap_reg - car_down_payment,
        },
        "totalClpInformative4Yr": float(sum(r["clpInformativeOnly"] for r in timeline)),
        "upperHorizons2030": c["upperHorizons2030"],
        # Alias Safe-Bridge: Preserva paridad estricta con tests existentes
        "acumulado4Anios": float(acumulado_operativo),
        "promedioMensualGlobal48m": float(acumulado_operativo / 48.0),
    }
