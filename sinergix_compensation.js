/**
 * sinergix_compensation.js — Fuente Única de Verdad (SSOT) del Plan de Compensación Sinergix a 4 Años
 * Equipo en Acción® · Sinergix CRM
 * Gobernanza: RULE-2026-CROSS-DEVICE-MIRROR-001
 */

(function (global, factory) {
  if (typeof exports === 'object' && typeof module !== 'undefined') {
    module.exports = factory();
  } else if (typeof define === 'function' && define.amd) {
    define(factory);
  } else {
    const exportsObj = factory();
    global.SINERGIX_COMPENSATION_SSOT = exportsObj.SINERGIX_COMPENSATION_SSOT;
    global.calculateSinergixFourYearPlan = exportsObj.calculateSinergixFourYearPlan;
    global.SNX = Object.assign(global.SNX || {}, exportsObj);
  }
})(typeof globalThis !== 'undefined' ? globalThis : typeof window !== 'undefined' ? window : this, function () {
  'use strict';

  const SINERGIX_COMPENSATION_SSOT = Object.freeze({
    sponsorRatePerCycle: 500,        // $500.00 MXN por ciclo de 28 días
    networkCycleRate: 50,            // $50.00 MXN por ciclo en red (28 días)
    matchingRate7Gen: 0.10,          // 10.0% sobre ingreso por ciclos hasta 7ª generación
    organizationBonusY1: 50000,      // $50,000.00 MXN Bono de Organización (Año 1)
    defaultBlockClients: 50,         // Base consolidada de clientes constantes
    cyclesPerYear: 13,               // 52 semanas / 4 semanas (ciclos de 28 días)
    y1RampPersonalCycles: 377,       // Rampa Año 1 (1 nuevo Ascendens por semana)
    y1RampNetworkCycles: 1103,       // Rampa inicial Año 1 de los 4 Sherpas (A1-A4)
    y1WeightedMatchingCycles: 1813,  // Ciclos ponderados para Seguimiento 10% en Año 1
    maxAcceleratorReferrals30d: 4,   // Tope de escasez controlada cada 30 días
  });

  function calculateSinergixFourYearPlan(options) {
    const opts = options || {};
    const c = SINERGIX_COMPENSATION_SSOT;
    const blockClients = typeof opts.blockClients === 'number' ? opts.blockClients : c.defaultBlockClients;
    const cyclesPerYear = c.cyclesPerYear; // Constante inmutable de negocio (13 ciclos de 28 días por año)

    const steadyPersonalCycles = blockClients * cyclesPerYear; // 650 ciclos/año (Años 2-4 para 50 clientes)

    // Año 1: Tracción semanal fija (52 sem · 1 Ascendens/sem) + ignición de 4 Sherpas frontales
    const year1 = {
      year: 1,
      stageLabel: 'Año 1 · Tracción + 4 Sherpas',
      consolidatedSherpas: 4,
      activeNetworkClients: 85, // Equivalente anualizado (1,103 / 13); informativo
      personalCycles: c.y1RampPersonalCycles,
      networkCycles: c.y1RampNetworkCycles,
      patrocinio: c.y1RampPersonalCycles * c.sponsorRatePerCycle,
      ciclosRed: c.y1RampNetworkCycles * c.networkCycleRate,
      seguimiento7Gen: c.y1WeightedMatchingCycles * c.networkCycleRate * c.matchingRate7Gen,
      bonoOrganizacion: c.organizationBonusY1,
      clpInformativeOnly: c.y1RampPersonalCycles * c.networkCycleRate, // Informativo: ya incluido
    };
    year1.totalAnual =
      year1.patrocinio + year1.ciclosRed + year1.seguimiento7Gen + year1.bonoOrganizacion;
    year1.promedioMensual = year1.totalAnual / 12;

    // Años 2 al 4: Mantenimiento de clientes estables + duplicación 4x4 (Gen 1 a Gen 7 habilitadas)
    const cohorts = [
      { year: 2, stageLabel: 'Año 2 · Clientes Estables + Gen 1', gens: [4, 0, 0, 0, 0, 0, 0] },
      { year: 3, stageLabel: 'Año 3 · Clientes Estables + Gen 1–2', gens: [4, 16, 0, 0, 0, 0, 0] },
      { year: 4, stageLabel: 'Año 4 · Clientes Estables + Gen 1–3', gens: [4, 16, 64, 0, 0, 0, 0] },
    ];

    const years2to4 = cohorts.map(function (cohort) {
      const year = cohort.year;
      const stageLabel = cohort.stageLabel;
      const gens = cohort.gens;

      const consolidatedSherpas = gens.reduce(function (sum, n) { return sum + n; }, 0);
      const activeNetworkClients = consolidatedSherpas * blockClients;
      const networkCycles = activeNetworkClients * cyclesPerYear;
      const weightedSherpaUnits = gens.reduce(function (sum, count, idx) { return sum + count * (idx + 1); }, 0);

      const patrocinio = steadyPersonalCycles * c.sponsorRatePerCycle;
      const ciclosRed = networkCycles * c.networkCycleRate;
      const seguimiento7Gen =
        weightedSherpaUnits * blockClients * cyclesPerYear * c.networkCycleRate * c.matchingRate7Gen;
      const totalAnual = patrocinio + ciclosRed + seguimiento7Gen;

      return {
        year: year,
        stageLabel: stageLabel,
        consolidatedSherpas: consolidatedSherpas,
        activeNetworkClients: activeNetworkClients,
        personalCycles: steadyPersonalCycles,
        networkCycles: networkCycles,
        patrocinio: patrocinio,
        ciclosRed: ciclosRed,
        seguimiento7Gen: seguimiento7Gen,
        bonoOrganizacion: 0,
        totalAnual: totalAnual,
        promedioMensual: totalAnual / 12,
        clpInformativeOnly: steadyPersonalCycles * c.networkCycleRate,
      };
    });

    const timeline = [year1].concat(years2to4);
    const acumulado4Anios = timeline.reduce(function (sum, r) { return sum + r.totalAnual; }, 0);

    return {
      timeline: timeline,
      totalPersonalCycles4Yr: timeline.reduce(function (sum, r) { return sum + r.personalCycles; }, 0),
      totalNetworkCycles4Yr: timeline.reduce(function (sum, r) { return sum + r.networkCycles; }, 0),
      acumulado4Anios: acumulado4Anios,
      promedioMensualGlobal48m: acumulado4Anios / 48,
      totalClpInformative4Yr: timeline.reduce(function (sum, r) { return sum + r.clpInformativeOnly; }, 0),
    };
  }

  return {
    SINERGIX_COMPENSATION_SSOT: SINERGIX_COMPENSATION_SSOT,
    calculateSinergixFourYearPlan: calculateSinergixFourYearPlan
  };
});
