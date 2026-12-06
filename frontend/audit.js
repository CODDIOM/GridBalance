"""Dataset CSV uploader and Audit & Sessions / Billing table renderer."""

async function uploadDatasetCSV(input) {
  const file = input.files?.[0];
  if (!file) return;
  const text = await file.text();
  const lines = text.trim().split(/\r?\n/).filter(Boolean);
  if (lines.length < 2) return;
  const headers = lines[0].split(",").map((h) => h.trim().toLowerCase());
  const samples = lines
    .slice(1)
    .map((line) => {
      const cols = line.split(",").map((c) => c.trim());
      const row = {};
      headers.forEach((h, idx) => (row[h] = cols[idx]));
      return {
        base_load_a: Number(row.base_load_a ?? row.base ?? cols[0] ?? 45),
        solar_a: Number(row.solar_a ?? row.solar ?? 0),
        evs_connected: Number(row.evs_connected ?? 3),
      };
    })
    .filter((s) => !Number.isNaN(s.base_load_a));

  if (samples.length > 0) {
    await fetch("/api/dataset/replay", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ samples }),
    });
  }
  input.value = "";
}

async function refreshSessions() {
  try {
    const evseFilter = document.getElementById("session-evse-filter")?.value || "";
    const statusFilter = document.getElementById("session-status-filter")?.value || "";
    const params = new URLSearchParams({ limit: "8" });
    if (evseFilter) params.set("evse_id", evseFilter);
    if (statusFilter) params.set("status", statusFilter);
    const [res, billRes] = await Promise.all([
      fetch(`/api/sessions?${params.toString()}`),
      fetch("/api/billing"),
    ]);
    if (billRes.ok) {
      const b = await billRes.json();
      const be = document.getElementById("bill-energy");
      const bc = document.getElementById("bill-cost");
      const bs = document.getElementById("bill-saved");
      if (be) be.textContent = `${Number(b.total_energy_kwh || 0).toFixed(3)} kWh`;
      if (bc) bc.textContent = `${Number(b.total_session_cost_tl || 0).toFixed(2)} TL`;
      if (bs) bs.textContent = `${Number(b.estimated_cost_saved_tl || 0).toFixed(2)} TL`;
    }
    const rows = await res.json();
    const tbody = document.getElementById("sessions-tbody");
    if (!rows.length) {
      tbody.innerHTML = `<tr><td colspan="7" style="color:var(--muted);">${typeof t === "function" ? t("no_sessions") : "No matching sessions."}</td></tr>`;
      return;
    }
    tbody.innerHTML = rows
      .map(
        (s) => `
        <tr>
          <td><code>${s.session_id}</code></td>
          <td>${s.evse_id.toUpperCase()}</td>
          <td>${s.energy_kwh.toFixed(3)}</td>
          <td>${(s.cost_tl || 0).toFixed(2)} TL</td>
          <td>${s.peak_current_a.toFixed(1)} A</td>
          <td>${s.throttle_events}</td>
          <td><span class="evse-status ${s.status === "active" ? "status-charging" : "status-idle"}">${typeof t === "function" ? t(`status_${s.status}`) : s.status}</span></td>
        </tr>`
      )
      .join("");
  } catch (_) {}
}
