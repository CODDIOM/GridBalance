/**
 * Browser port of backend/ml_forecaster.py + backend/smart_planner.py (same model, same algorithm).
 * Used by the static GitHub Pages demo; parity with Python is enforced by tests/test_ai_planner.py.
 */
(function () {
  const M = window.GridBalanceAIModel;
  const SLOT_MIN = 30, N_SLOTS = 48, MIN_A = 6.0, MAX_A = 32.0;
  const DEFAULT_TARIFFS = { off_peak: 1.85, standard: 3.2, peak: 4.9 };
  const CARBON_OBJECTIVES = ["cost", "carbon", "balanced"];
  const CARBON_ANCHORS = [[0, 470], [4, 500], [6, 520], [8, 470], [11, 360], [14, 330], [17, 390], [20, 520], [22, 490], [24, 470]];
  const r2 = (x) => Math.round((x + 0) * 100) / 100 + 0;

  function carbonIntensityG(hour) {
    const h = ((hour % 24) + 24) % 24;
    for (let i = 0; i < CARBON_ANCHORS.length - 1; i++) {
      const [h0, v0] = CARBON_ANCHORS[i], [h1, v1] = CARBON_ANCHORS[i + 1];
      if (h >= h0 && h <= h1) return Math.round((v0 + ((v1 - v0) * (h - h0)) / (h1 - h0)) * 10) / 10;
    }
    return CARBON_ANCHORS[CARBON_ANCHORS.length - 1][1];
  }

  function features(hour) {
    const f = [1.0];
    for (let k = 1; k <= M.harmonics; k++) {
      const ang = (2.0 * Math.PI * k * hour) / 24.0;
      f.push(Math.sin(ang), Math.cos(ang));
    }
    return f;
  }
  function predictGross(hour) {
    const f = features(((hour % 24) + 24) % 24);
    return Math.max(0.0, f.reduce((a, v, i) => a + v * M.weights[i], 0.0));
  }
  function solarA(hour) {
    const h = ((hour % 24) + 24) % 24;
    const i0 = Math.floor(h) % 24, frac = h - Math.floor(h), p = M.solar_profile_a;
    return p[i0] + (p[(i0 + 1) % 24] - p[i0]) * frac;
  }
  function forecastCurve(nowHour, currentGross, nSlots = N_SLOTS, slotH = SLOT_MIN / 60.0) {
    const offset = currentGross - predictGross(nowHour);
    const out = [];
    for (let s = 0; s < nSlots; s++) {
      const t = s * slotH, hour = (((nowHour + t) % 24) + 24) % 24;
      out.push({ slot: s, hour, gross_a: Math.max(0.0, predictGross(hour) + offset * Math.exp(-t / M.tau_h)), solar_a: solarA(hour) });
    }
    return out;
  }
  function tariffTier(hour) {
    const h = Math.floor(hour) % 24;
    if (h >= 22 || h < 6) return "off_peak";
    return h >= 17 && h < 22 ? "peak" : "standard";
  }
  function windowMinutes(win, nowHour) {
    if (!win || win === "asis") return null;
    if (win === "overnight") return Math.max(60, Math.round((((7.0 - nowHour) % 24 + 24) % 24) * 60.0));
    return Math.trunc(Number(win) * 60.0);
  }
  const kwPerAmp = (phases, v) => (phases === 3 ? (1.7320508075688772 * v) / 1000.0 : v / 1.7320508075688772 / 1000.0);

  function allocate(evs, headroom, durations, orderCmp, prices, voltage) {
    const hr = headroom.slice(), out = {};
    evs.forEach((ev, idx) => {
      const kwa = kwPerAmp(ev.phases, voltage);
      let rem = ev.need_kwh;
      const amps = new Array(N_SLOTS).fill(0), kwh = new Array(N_SLOTS).fill(0);
      const slots = [];
      for (let s = 0; s < N_SLOTS; s++) if (durations[idx][s] > 0 && hr[s] >= MIN_A) slots.push(s);
      slots.sort((a, b) => orderCmp(a, b, prices));
      for (const s of slots) {
        if (rem <= 1e-6) break;
        const d = durations[idx][s];
        const cur = Math.max(MIN_A, Math.min(MAX_A, hr[s], rem / (kwa * d)));
        const delivered = Math.min(rem, kwa * cur * d);
        amps[s] = cur; kwh[s] = delivered; hr[s] -= cur; rem -= delivered;
      }
      out[ev.evse_id] = { amps, kwh, cost: kwh.reduce((a, k, s) => a + k * prices[s], 0), shortfall: Math.max(0, rem) };
    });
    return out;
  }

  function buildPlan(o) {
    const objective = CARBON_OBJECTIVES.includes(o.objective) ? o.objective : "cost";
    const tariffs = o.tariffs || DEFAULT_TARIFFS, limit = o.feederLimitA ?? 100.0, margin = o.marginA ?? 1.0;
    const voltage = o.voltageV ?? 400.0, battery = o.batteryKwh ?? 60.0, spot = o.spotPrice ?? null;
    const curve = forecastCurve(o.nowHour, o.currentGrossA);
    const net = curve.map((c) => Math.max(0.0, c.gross_a - c.solar_a));
    const headroom = net.map((n) => Math.max(0.0, limit - margin - n));
    const prices = curve.map((c) => (spot !== null ? spot : tariffs[tariffTier(c.hour)]));
    const carbons = curve.map((c) => carbonIntensityG(c.hour));
    let smartCmp = (a, b) => prices[a] - prices[b] || a - b;
    if (objective === "carbon") smartCmp = (a, b) => carbons[a] - carbons[b] || a - b;
    else if (objective === "balanced") {
      const pLo = Math.min(...prices), pHi = Math.max(...prices), cLo = Math.min(...carbons), cHi = Math.max(...carbons);
      const pSpan = pHi - pLo || 1.0, cSpan = cHi - cLo || 1.0;
      const score = (s) => (prices[s] - pLo) / pSpan + (carbons[s] - cLo) / cSpan;
      smartCmp = (a, b) => score(a) - score(b) || a - b;
    }
    const evs = o.evses
      .filter((e) => e.connected_vehicle && e.status !== "offline" && e.soc_pct < e.target_soc_pct)
      .map((e) => ({
        evse_id: e.evse_id, phases: Number(e.phases ?? 3), soc_pct: Number(e.soc_pct), target_soc_pct: Number(e.target_soc_pct),
        departure_minutes: Number(e.departure_minutes ?? 120), priority: Number(e.priority ?? 1),
        need_kwh: ((e.target_soc_pct - e.soc_pct) / 100.0) * battery,
      }))
      .sort((a, b) => a.departure_minutes - b.departure_minutes || b.priority - a.priority || (a.evse_id < b.evse_id ? -1 : a.evse_id > b.evse_id ? 1 : 0));
    const durations = evs.map((ev) => Array.from({ length: N_SLOTS }, (_, s) => Math.max(0, Math.min(SLOT_MIN, ev.departure_minutes - s * SLOT_MIN)) / 60.0));
    const smart = allocate(evs, headroom, durations, (a, b) => smartCmp(a, b), prices, voltage);
    const asap = allocate(evs, headroom, durations, (a, b) => a - b, prices, voltage);

    const series = {}, plans = [];
    evs.forEach((ev) => {
      const sm = smart[ev.evse_id], base = asap[ev.evse_id];
      const total = sm.kwh.reduce((a, b) => a + b, 0);
      const used = sm.amps.map((a, s) => (a > 0 ? s : -1)).filter((s) => s >= 0);
      let finish = null;
      if (used.length) { const last = Math.max(...used); finish = Math.trunc(last * SLOT_MIN + Math.min(SLOT_MIN, ev.departure_minutes - last * SLOT_MIN)); }
      const plannedCo2 = sm.kwh.reduce((a, k, s) => a + k * carbons[s], 0);
      const asapCo2 = base.kwh.reduce((a, k, s) => a + k * carbons[s], 0);
      series[ev.evse_id] = sm.amps.map(r2);
      plans.push({
        evse_id: ev.evse_id, soc_pct: r2(ev.soc_pct), target_soc_pct: r2(ev.target_soc_pct), departure_minutes: ev.departure_minutes,
        need_kwh: r2(ev.need_kwh), planned_kwh: r2(total), final_soc_pct: r2(Math.min(100, ev.soc_pct + (total / battery) * 100)),
        feasible: sm.shortfall <= 0.01, shortfall_kwh: r2(sm.shortfall), finish_min: finish, now_current_a: r2(sm.amps[0]),
        planned_cost_tl: r2(sm.cost), asap_cost_tl: r2(base.cost), savings_tl: r2(base.cost - sm.cost),
        planned_co2_g: r2(plannedCo2), asap_co2_g: r2(asapCo2), co2_saved_g: r2(asapCo2 - plannedCo2),
      });
    });
    const totalPlan = plans.reduce((a, p) => a + p.planned_cost_tl, 0), totalAsap = plans.reduce((a, p) => a + p.asap_cost_tl, 0);
    const totalCo2 = plans.reduce((a, p) => a + p.planned_co2_g, 0), totalAsapCo2 = plans.reduce((a, p) => a + p.asap_co2_g, 0);
    const totalKwh = plans.reduce((a, p) => a + p.planned_kwh, 0);
    const totalAmps = Array.from({ length: N_SLOTS }, (_, s) => r2(Object.values(series).reduce((a, arr) => a + arr[s], 0)));
    return {
      model: M.model, objective, now_hour: r2(((o.nowHour % 24) + 24) % 24), slot_minutes: SLOT_MIN,
      slots: curve.map((c, s) => ({
        slot: s, hour: r2(c.hour), price_tl: r2(prices[s]), tier: spot !== null ? "spot" : tariffTier(c.hour), carbon_g_per_kwh: r2(carbons[s]), gross_base_a: r2(c.gross_a),
        solar_a: r2(c.solar_a), net_base_a: r2(net[s]), limit_for_ev_a: r2(Math.max(0, limit - margin - net[s])), planned_total_a: totalAmps[s],
      })),
      series_a: series, evses: plans,
      summary: {
        planned_cost_tl: r2(totalPlan), asap_cost_tl: r2(totalAsap), savings_tl: r2(totalAsap - totalPlan),
        savings_pct: r2(totalAsap > 0 ? ((totalAsap - totalPlan) / totalAsap) * 100 : 0),
        planned_co2_kg: r2(totalCo2 / 1000), asap_co2_kg: r2(totalAsapCo2 / 1000), co2_saved_kg: r2((totalAsapCo2 - totalCo2) / 1000),
        co2_saved_pct: r2(totalAsapCo2 > 0 ? ((totalAsapCo2 - totalCo2) / totalAsapCo2) * 100 : 0),
        carbon_intensity_g_per_kwh: totalKwh > 0 ? r2(totalCo2 / totalKwh) : 0,
        objective, all_feasible: plans.every((p) => p.feasible),
        evs_planned: plans.length, peak_planned_total_a: totalAmps.length ? Math.max(...totalAmps) : 0,
      },
    };
  }
  function applyDemoPlan(demoState, plan, addAlert) {
    const list = plan.evses || [];
    if (!list.length) return { applied: false, reason: "No plugged EVs require charging.", evses_updated: [], summary: plan.summary };
    const updated = [];
    list.forEach((item) => {
      const ev = demoState.evses.find((x) => x.evse_id === item.evse_id);
      if (!ev) return;
      const dep = Math.max(5, Math.min(1440, Math.round(Number(item.departure_minutes || 120))));
      const nowA = Number(item.now_current_a || 0);
      const prio = nowA >= 16.0 ? 3 : (nowA >= MIN_A ? 2 : 1);
      const safeCap = Number(Math.max(MIN_A, Math.min(MAX_A, nowA >= MIN_A ? nowA : MIN_A)).toFixed(1));
      ev.departure_minutes = dep;
      ev.priority = prio;
      demoState.ocppLog.unshift({
        timestamp: new Date().toISOString(),
        evse_id: ev.evse_id,
        action: "SetChargingProfile",
        payload: { action: "SetChargingProfile", stackLevel: 2, chargingRateUnit: "A", limit: safeCap, source: "ai-planner" },
      });
      demoState.ocppLog = demoState.ocppLog.slice(0, 25);
      updated.push({ evse_id: ev.evse_id, departure_minutes: dep, priority: prio, slot0_cap_a: safeCap, deferred: nowA < MIN_A });
    });
    addAlert("info", "ai-planner", `AI schedule applied to ${updated.length} EVSE(s) (est. savings ${Number(plan.summary.savings_tl).toFixed(2)} TL).`);
    if (demoState) demoState.aiPlanApplied = true;
    return { applied: true, operator: "demo-admin", evses_updated: updated, summary: plan.summary };
  }
  window.GridBalanceAI = { buildPlan, applyDemoPlan, windowMinutes, forecastCurve, predictGross, solarA, carbonIntensityG, model: M };
})();
