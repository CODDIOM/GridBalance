/**
 * EVSE Cards Renderer — updates cards in-place so open <select> dropdowns & <details> survive 2s refreshes.
 */
(function () {
  function renderEvseCards(evseGrid, snap, isTr) {
    if (!evseGrid || !snap || !Array.isArray(snap.evses)) return;
    window._openEvseAdvanced = window._openEvseAdvanced || new Set();
    evseGrid.querySelectorAll("details.evse-advanced[data-evse]").forEach((el) => {
      if (el.open) window._openEvseAdvanced.add(el.dataset.evse);
      else window._openEvseAdvanced.delete(el.dataset.evse);
    });
    const canPatch =
      evseGrid.children.length === snap.evses.length &&
      snap.evses.every((e) => Boolean(evseGrid.querySelector(`.evse-card[data-evse="${e.evse_id}"]`)));
    const rankOrder = [...snap.evses]
      .filter((x) => x.connected_vehicle && x.status !== "offline")
      .sort(
        (a, b) =>
          (b.priority || 1) - (a.priority || 1) ||
          (a.departure_minutes || 120) - (b.departure_minutes || 120) ||
          (a.soc_pct || 0) - (b.soc_pct || 0)
      );
    const rankMap = Object.fromEntries(rankOrder.map((x, idx) => [x.evse_id, idx + 1]));
    const cardsHtml = (snap.evses || []).map((e) => {
      const isOffline = e.status === "offline";
      const plugText = e.connected_vehicle
        ? typeof t === "function" ? t("unplug_ev") : "Unplug EV"
        : typeof t === "function" ? t("plug_ev") : "Plug EV";
      const plugAction = e.connected_vehicle ? "unplug" : "plug";
      const plugBtn = `<button onclick="evseAction('${e.evse_id}', '${plugAction}')">${plugText}</button>`;
      const netBtn = isOffline
        ? `<button onclick="evseAction('${e.evse_id}', 'reconnect')">${typeof t === "function" ? t("btn_reconnect") : "Reconnect"}</button>`
        : `<button class="btn-danger" onclick="evseAction('${e.evse_id}', 'disconnect')">${typeof t === "function" ? t("btn_drop_lwt") : "Drop (LWT)"}</button>`;

      const assignedPhase = e.assigned_phase || "L1";
      const phaseLabel = e.phases === 1 ? `1P-${assignedPhase}` : "3P";
      const phaseBtn = `<button onclick="togglePhase('${e.evse_id}', ${e.phases}, '${assignedPhase}')">${phaseLabel} &#8644;</button>`;
      const depMin = e.departure_minutes || 120;
      const targetSoc = e.target_soc_pct || 80;
      const urgentLabel = depMin <= 30 ? (typeof t === "function" ? t("btn_normal") : "Normal") : (typeof t === "function" ? t("btn_urgent") : "Urgent (30m)");
      const urgentBtn = `<button onclick="setUrgent('${e.evse_id}', ${depMin <= 30 ? 120 : 30})">${urgentLabel}</button>`;
      const v2gBtn = `<button onclick="toggleV2G('${e.evse_id}', ${!e.v2g_enabled})">${e.v2g_enabled ? "V2G: ON" : "V2G"}</button>`;
      const remoteLabel = e.connected_vehicle ? (typeof t === "function" ? t("btn_remote_stop") : "Remote Stop") : (typeof t === "function" ? t("btn_remote_start") : "Remote Start");
      const ocppRemoteBtn = `<button onclick="remoteStartStop('${e.evse_id}', ${e.connected_vehicle})">${remoteLabel}</button>`;
      const resetLabel = typeof t === "function" ? t("btn_reset") : "Reset";
      const resetBtn = `<button onclick="resetEVSE('${e.evse_id}')">${resetLabel}</button>`;
      const isVip = (e.priority || 1) >= 3;
      const prioBtn = `<button onclick="togglePriority('${e.evse_id}', ${isVip ? 1 : 3})">${isVip ? "VIP: ON" : "VIP"}</button>`;
      const faultBtn = `<button class="btn-danger" onclick="injectFault('${e.evse_id}', ${e.status !== "offline"})">${e.status === "offline" ? (isTr ? "Arıza Gider" : "Clear Fault") : (isTr ? "Arıza" : "Fault")}</button>`;
      const pinCap = e.manual_cap_a != null ? Number(e.manual_cap_a) : null;
      const pinBtn = `<button onclick="toggleEvseCapPin('${e.evse_id}', ${pinCap == null ? 16 : "null"})">${pinCap != null ? `📌 ${pinCap.toFixed(0)}A (Clear)` : (isTr ? "📌 16A Sınır" : "📌 Cap 16A")}</button>`;

      const DEFAULT_EV_MODELS = { "evse-1": "Togg T10X", "evse-2": "Tesla Model 3", "evse-3": "Renault Zoe", "evse-4": "BYD Atto 3" };
      window._evModels = window._evModels || { ...DEFAULT_EV_MODELS };
      const vehicleName = window._evModels[e.evse_id] || "";
      const catalog = window.EV_VEHICLE_CATALOG || {};
      const modelList = Object.keys(catalog).length ? Object.keys(catalog) : ["Togg T10X", "Tesla Model 3", "Renault Zoe", "BYD Atto 3"];
      if (vehicleName && !modelList.includes(vehicleName)) modelList.unshift(vehicleName);
      const customLbl = typeof t === "function" && t("lang_code") === "tr" ? "+ Özel Araç (kWh)..." : "+ Custom EV (kWh)...";
      const presetOpts =
        modelList.map((m) => `<option value="${m}" ${vehicleName === m ? "selected" : ""}>${m}</option>`).join("") +
        `<option value="__custom__">${customLbl}</option>`;
      const presetSelect = `<select aria-label="EV Profile" onchange="plugPresetEV('${e.evse_id}', this.value)" style="font-size:0.72rem;padding:3px 6px;border-radius:6px;border:1px solid var(--border);background:var(--card-bg);color:var(--text);">${presetOpts}</select>`;

      const BASE_CAP_KWH = { "Togg T10X": 88.5, "Tesla Model 3": 60.0, "Renault Zoe": 52.0, "BYD Atto 3": 60.4 };
      const CAP_KWH = (window._customEvCaps || {})[e.evse_id] || catalog[vehicleName]?.battery_kwh || BASE_CAP_KWH[vehicleName] || 60.0;
      const etaTxt =
        e.power_kw > 0.2 && e.soc_pct < targetSoc
          ? ` · ${isTr ? "Kalan ~" : "ETA ~"}${Math.max(1, Math.round((((targetSoc - e.soc_pct) / 100) * CAP_KWH) / e.power_kw * 60))}${isTr ? "dk" : "m"}`
          : "";
      const isThermalGuard = (snap.transformer_temp_c || 45) > 65;
      const dlmLabel = isThermalGuard ? (isTr ? "Termal" : "Thermal") : isTr ? "DLM" : "DLM Cap";
      const dlmPill =
        e.connected_vehicle && e.status === "charging" && e.allocated_limit_a < 31.5
          ? `<span class="evse-dlm-pill ${isThermalGuard ? "warn" : ""}">${dlmLabel} ${e.allocated_limit_a.toFixed(1)}A</span>`
          : "";
      const pwmPct = e.connected_vehicle && e.current_a >= 6 ? Math.min(96, Math.round(e.current_a / 0.6)) : 0;
      const pwmTag = pwmPct > 0 ? `<small class="pwm-tag">${pwmPct}% PWM</small>` : "";
      const queuePill =
        e.status === "paused_by_lb"
          ? `<span class="evse-queue-pill queued">${isTr ? "Sırada · 6A Koruma" : "Queued · 6A Guard"}</span>`
          : e.v2g_enabled
          ? `<span class="evse-queue-pill v2g">V2G</span>`
          : snap.allocation_mode === "soc_priority" && rankMap[e.evse_id]
          ? `<span class="evse-queue-pill rank">#${rankMap[e.evse_id]}</span>`
          : "";
      const pinPill = pinCap != null ? `<span class="badge" style="color:var(--amber);border-color:var(--amber);">📌 ${pinCap.toFixed(0)}A</span>` : "";
      const headerHtml = `<span class="evse-title">${e.evse_id.toUpperCase()} <span class="badge">${phaseLabel}</span>${isVip ? ' <span class="badge" style="color:var(--amber);">VIP</span>' : ""}${pinPill}${queuePill}${dlmPill}${vehicleName ? `<small class="evse-model-tag">${vehicleName}</small>` : ""}</span><span class="evse-status status-${e.status}">${typeof t === "function" ? t(`status_${e.status}`) : e.status.replace("_", " ")}</span>`;
      const metricsHtml = `<div><span class="evse-metric-label">${typeof t === "function" ? t("evse_current") : "Current"}</span><strong>${e.current_a.toFixed(1)} A ${pwmTag}</strong></div><div><span class="evse-metric-label">${typeof t === "function" ? t("evse_power") : "Power"}</span><strong>${e.power_kw.toFixed(1)} kW</strong></div><div><span class="evse-metric-label">${typeof t === "function" ? t("evse_cap") : "OCPP Cap"}</span><strong>${e.allocated_limit_a.toFixed(1)} A</strong></div>`;
      const socHtml = `<div style="display:flex;justify-content:space-between;font-size:0.75rem;margin-bottom:4px;"><span>SoC (${isTr ? "Hedef" : "Target"} ${targetSoc.toFixed(0)}% · ${depMin}${isTr ? "dk" : "m"}${etaTxt})</span><span>${e.soc_pct.toFixed(1)}%</span></div><div class="soc-bar-bg"><div class="soc-bar-fill" style="width:${e.soc_pct}%"></div></div>`;
      const advSummary = `&#9881; ${isTr ? "Gelişmiş Kontroller" : "Advanced Controls"}`;
      const advActions = `${phaseBtn}${prioBtn}${pinBtn}${urgentBtn}<button onclick="toggleTargetSoC('${e.evse_id}', ${targetSoc >= 95 ? 80 : 100})">${isTr ? "Hedef" : "Target"} ${targetSoc >= 95 ? "80%" : "100%"}</button>${v2gBtn}${ocppRemoteBtn}${netBtn}${faultBtn}${resetBtn}`;

      if (canPatch) {
        const card = evseGrid.querySelector(`.evse-card[data-evse="${e.evse_id}"]`);
        card.className = `evse-card ${e.status || "idle"}`;
        card.querySelector(".evse-header").innerHTML = headerHtml;
        card.querySelector(".evse-metrics").innerHTML = metricsHtml;
        card.querySelector(".evse-soc-wrap").innerHTML = socHtml;
        const primary = card.querySelector(".evse-actions-primary");
        const sel = primary?.querySelector("select");
        if (sel && document.activeElement !== sel) {
          const sig = `${modelList.join("|")}::${customLbl}`;
          if (sel.dataset.sig !== sig) { sel.innerHTML = presetOpts; sel.dataset.sig = sig; }
          if (sel.value !== vehicleName && vehicleName) sel.value = vehicleName;
        }
        const pb = primary?.querySelector("button");
        if (pb) { pb.textContent = plugText; pb.setAttribute("onclick", `evseAction('${e.evse_id}', '${plugAction}')`); }
        const advEl = card.querySelector("details.evse-advanced");
        if (advEl) {
          advEl.querySelector("summary").innerHTML = advSummary;
          advEl.querySelector(".evse-actions").innerHTML = advActions;
        }
        return "";
      }
      return `
        <div class="evse-card ${e.status || "idle"}" data-evse="${e.evse_id}">
          <div class="evse-header">${headerHtml}</div>
          <div class="evse-metrics">${metricsHtml}</div>
          <div class="evse-soc-wrap">${socHtml}</div>
          <div class="evse-actions-primary">${presetSelect}${plugBtn}<button onclick="inspectOCPP('${e.evse_id}')">OCPP 1.6</button><button onclick="openOcppConsole('${e.evse_id}')">2.0.1</button></div>
          <details class="evse-advanced" data-evse="${e.evse_id}"${window._openEvseAdvanced.has(e.evse_id) ? " open" : ""} ontoggle="window._openEvseAdvanced && window._openEvseAdvanced[this.open ? 'add' : 'delete']('${e.evse_id}')"><summary>${advSummary}</summary><div class="evse-actions">${advActions}</div></details>
        </div>
      `;
    });
    if (!canPatch) evseGrid.innerHTML = cardsHtml.join("");
  }

  window.renderEvseCards = renderEvseCards;
})();
