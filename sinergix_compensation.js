/**
 * sinergix_compensation.js — Fuente Única de Verdad (SSOT) del Plan de Compensación Sinergix a 4 Años
 * Equipo en Acción® · Sinergix Negocio
 * Gobernanza: RULE-2026-CROSS-DEVICE-MIRROR-001
 * Versión 2.1 · Reserva de Rango, Beneficio Automotriz y Horizontes 2030 con Safe-Bridge
 */

(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory();
  } else {
    const exportsObj = factory();
    root.SINERGIX_COMPENSATION_SSOT = exportsObj.SINERGIX_COMPENSATION_SSOT;
    root.calculateSinergixFourYearPlan = exportsObj.calculateSinergixFourYearPlan;
    root.SNX = Object.assign(root.SNX || {}, exportsObj);
  }
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  const SINERGIX_COMPENSATION_SSOT = Object.freeze({
    sponsorRatePerCycle: 500,        // $500.00 MXN por ciclo de 28 días
    networkCycleRate: 50,            // $50.00 MXN por ciclo en red
    matchingRate7Gen: 0.10,          // 10.0% Seguimiento hasta 7.ª generación
    organizationBonusY1: 50000,      // $50,000.00 MXN Bono Organización (Año 1)
    defaultBlockClients: 50,         // Meta oficial por bloque consolidado
    minQualificationClients: 50,     // Umbral mínimo por bloque para liberar Reserva de Rango
    cyclesPerYear: 13,               // Constante inmutable (52 sem / 4 sem)
    y1RampPersonalCycles: 377,
    y1RampNetworkCycles: 1103,
    y1WeightedMatchingCycles: 1813,
    maxAcceleratorReferrals30d: 4,   // Escasez controlada MultiSinergix® / AminoSinergix®
    rankReserveLadder: Object.freeze({
      1: {
        rankId: 'BASE_SHERPA',
        rankName: 'Hito Base Personal · 4 Sherpas en Rampa',
        symmetryReq: '50 Clientes Directos + 2 Reg. / 2 Eq. en rampa',
        reserveWithdrawal: 0,
        carFinancingCap: 0,
      },
      2: {
        rankId: 'DIR_CIUDAD',
        rankName: '1. Director de Ciudad',
        symmetryReq: '2 Calificados Registro / 2 Equilibrio',
        reserveWithdrawal: 18000,
        carFinancingCap: 0,
      },
      3: {
        rankId: 'DIR_ESTATAL',
        rankName: '2. Director Estatal',
        symmetryReq: '2 Dir. de Ciudad Registro / 2 Equilibrio',
        reserveWithdrawal: 75000,
        carFinancingCap: 0,
      },
      4: {
        rankId: 'DIR_REGIONAL',
        rankName: '3. Director Regional',
        symmetryReq: '2 Dir. Estatal Registro / 2 Equilibrio',
        reserveWithdrawal: 150000,
        carFinancingCap: 800000,
      },
    }),
    upperHorizons2030: Object.freeze([
      '4. Director Nacional (2 Dir. Regional Reg. / 2 Eq.)',
      '5. Director Internacional (2 Dir. Nacional Reg. / 2 Eq.)',
      '6. Director Mundial (2 Dir. Internacional Reg. / 2 Eq.)',
      '7. Socio Accionista (2 Dir. Mundial Reg. / 2 Eq.)',
    ]),
  });

  function calculateSinergixFourYearPlan(options = {}) {
    const c = SINERGIX_COMPENSATION_SSOT;
    const rawClients = Number(options.blockClients ?? c.defaultBlockClients);
    const blockClients = Number.isFinite(rawClients)
      ? Math.min(100, Math.max(35, Math.round(rawClients)))
      : c.defaultBlockClients;
    const cyclesPerYear = c.cyclesPerYear; // Bloqueado en 13 ciclos/año
    const qualifiesRankReserve = blockClients >= c.minQualificationClients;
    const steadyPersonalCycles = blockClients * cyclesPerYear;

    // Año 1: Tracción semanal (52 sem) + Bono de Organización
    const r1 = c.rankReserveLadder[1];
    const y1SubtotalOperativo =
      c.y1RampPersonalCycles * c.sponsorRatePerCycle +
      c.y1RampNetworkCycles * c.networkCycleRate +
      c.y1WeightedMatchingCycles * c.networkCycleRate * c.matchingRate7Gen +
      c.organizationBonusY1;

    const year1 = {
      year: 1,
      stageLabel: 'Año 1 · Tracción + 4 Sherpas',
      rankName: r1.rankName,
      symmetryReq: r1.symmetryReq,
      consolidatedSherpas: 4,
      activeNetworkClients: 85,
      personalCycles: c.y1RampPersonalCycles,
      networkCycles: c.y1RampNetworkCycles,
      patrocinio: c.y1RampPersonalCycles * c.sponsorRatePerCycle,
      ciclosRed: c.y1RampNetworkCycles * c.networkCycleRate,
      seguimiento7Gen: c.y1WeightedMatchingCycles * c.networkCycleRate * c.matchingRate7Gen,
      bonoOrganizacion: c.organizationBonusY1,
      subtotalOperativo: y1SubtotalOperativo,
      promedioMensualOperativo: y1SubtotalOperativo / 12,
      retiroReserva: 0,
      totalLiquidoAnual: y1SubtotalOperativo,
      promedioMensualLiquido: y1SubtotalOperativo / 12,
      carFinancingCapInfo: 0,
      clpInformativeOnly: c.y1RampPersonalCycles * c.networkCycleRate,
      // Alias Safe-Bridge: Mantiene paridad con tests heredados y UI previa
      totalAnual: y1SubtotalOperativo,
      promedioMensual: y1SubtotalOperativo / 12,
    };

    // Años 2 al 4: Consolidación 4x4 + Retiros de Reserva por Rango
    const cohorts = [
      { year: 2, stageLabel: 'Año 2 · 50 Clientes + Gen 1', gens: [4, 0, 0, 0, 0, 0, 0] },
      { year: 3, stageLabel: 'Año 3 · 50 Clientes + Gen 1–2', gens: [4, 16, 0, 0, 0, 0, 0] },
      { year: 4, stageLabel: 'Año 4 · 50 Clientes + Gen 1–3', gens: [4, 16, 64, 0, 0, 0, 0] },
    ];

    const years2to4 = cohorts.map(({ year, stageLabel, gens }) => {
      const ladder = c.rankReserveLadder[year];
      const consolidatedSherpas = gens.reduce((s, n) => s + n, 0);
      const activeNetworkClients = consolidatedSherpas * blockClients;
      const networkCycles = activeNetworkClients * cyclesPerYear;
      const weightedUnits = gens.reduce((s, count, idx) => s + count * (idx + 1), 0);

      const patrocinio = steadyPersonalCycles * c.sponsorRatePerCycle;
      const ciclosRed = networkCycles * c.networkCycleRate;
      const seguimiento7Gen =
        weightedUnits * blockClients * cyclesPerYear * c.networkCycleRate * c.matchingRate7Gen;
      const subtotalOperativo = patrocinio + ciclosRed + seguimiento7Gen;
      const retiroReserva = qualifiesRankReserve ? ladder.reserveWithdrawal : 0;
      const totalLiquidoAnual = subtotalOperativo + retiroReserva;
      const carFinancingCapInfo = qualifiesRankReserve ? ladder.carFinancingCap : 0;

      return {
        year,
        stageLabel,
        rankName: ladder.rankName,
        symmetryReq: ladder.symmetryReq,
        consolidatedSherpas,
        activeNetworkClients,
        personalCycles: steadyPersonalCycles,
        networkCycles,
        patrocinio,
        ciclosRed,
        seguimiento7Gen,
        bonoOrganizacion: 0,
        subtotalOperativo,
        promedioMensualOperativo: subtotalOperativo / 12,
        retiroReserva,
        totalLiquidoAnual,
        promedioMensualLiquido: totalLiquidoAnual / 12,
        carFinancingCapInfo,
        clpInformativeOnly: steadyPersonalCycles * c.networkCycleRate,
        // Alias Safe-Bridge: Mantiene paridad con tests heredados y UI previa
        totalAnual: subtotalOperativo,
        promedioMensual: subtotalOperativo / 12,
      };
    });

    const timeline = [year1, ...years2to4];
    const acumuladoOperativo4Anios = timeline.reduce((s, r) => s + r.subtotalOperativo, 0);
    const acumuladoReserva4Anios = timeline.reduce((s, r) => s + r.retiroReserva, 0);
    const granTotalLiquido4Anios = acumuladoOperativo4Anios + acumuladoReserva4Anios;
    const carCapRegional = qualifiesRankReserve ? c.rankReserveLadder[4].carFinancingCap : 0;
    const carDownPayment = qualifiesRankReserve ? c.rankReserveLadder[4].reserveWithdrawal : 0;

    return {
      blockClients,
      cyclesPerYear,
      qualifiesRankReserve,
      timeline,
      totalPersonalCycles4Yr: timeline.reduce((s, r) => s + r.personalCycles, 0), // 2,327
      totalNetworkCycles4Yr: timeline.reduce((s, r) => s + r.networkCycles, 0),   // 71,303
      acumuladoOperativo4Anios,                                                   // $5,658,715.00
      promedioMensualOperativo48m: acumuladoOperativo4Anios / 48,                 // $117,889.90
      acumuladoReserva4Anios,                                                     // $243,000.00
      granTotalLiquido4Anios,                                                     // $5,901,715.00
      promedioMensualLiquido48m: granTotalLiquido4Anios / 48,                     // $122,952.40
      beneficioAutomotrizInfo: {
        topeFinanciamiento: carCapRegional,                                       // $800,000.00
        engancheReserva: carDownPayment,                                          // $150,000.00
        porcentajeEnganche: carCapRegional ? (carDownPayment / carCapRegional) * 100 : 0, // 18.75% -> mostrar 18.8%
        saldoMaximoFinanciar: carCapRegional - carDownPayment,                    // $650,000.00
      },
      totalClpInformative4Yr: timeline.reduce((s, r) => s + r.clpInformativeOnly, 0), // $116,350.00
      upperHorizons2030: c.upperHorizons2030,
      // Alias Safe-Bridge: Mantiene paridad con tests heredados y UI previa
      acumulado4Anios: acumuladoOperativo4Anios,
      promedioMensualGlobal48m: acumuladoOperativo4Anios / 48,
    };
  }

  return { SINERGIX_COMPENSATION_SSOT, calculateSinergixFourYearPlan };
});
