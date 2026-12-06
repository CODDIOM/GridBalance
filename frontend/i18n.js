const I18N = {
  en: {
    nav_overview: "Overview",
    nav_chargers: "Chargers & Control",
    nav_audit: "Audit & Sessions",
    kpi_exceedance: "Breaker Exceedance (≤ 99 A)",
    kpi_latency: "Throttle Response Latency",
    kpi_utilization: "Spare Capacity Utilization",
    kpi_recovery: "Offline LWT Recovery",
    feeder_title: "100 A Building Feeder",
    unmanaged_lbl: "Unmanaged Load",
    stat_base: "Base Load",
    stat_ev: "EV Load",
    stat_headroom: "Headroom",
    stat_tariff: "Tariff",
    stat_delivered: "Delivered",
    stat_eff_limit: "Eff. Limit",
    stat_cost_saved: "Cost Saved",
    stat_peak_shaved: "Peak Shaved",
    forecast_lbl: "+5m / +15m Forecast",
    risk_low: "low",
    risk_medium: "medium",
    risk_high: "high",
    chart_title: "Real-Time Feeder Load: GridBalance-IoT vs. Unmanaged",
    tab_scenarios: "Scenarios & Stress Test",
    tab_der: "DER & Thermal Controls",
    alerts_title: "Alert & Audit Feed",
    sessions_title: "Charging Sessions & Energy Audit",
    th_session: "Session ID",
    th_evse: "EVSE",
    th_energy: "Energy (kWh)",
    th_cost: "Cost (TL)",
    th_peak: "Peak (A)",
    bill_energy_lbl: "Total Energy",
    bill_cost_lbl: "Session Cost",
    bill_saved_lbl: "Peak Savings",
    evse_bar_title: "Per-EVSE Current vs. OCPP Cap",
    th_throttles: "Throttles",
    th_status: "Status",
    btn_clear: "Clear",
    filter_all: "All",
    filter_critical: "Critical",
    filter_warning: "Warning",
    filter_info: "Info",
    opt_all_evses: "All EVSEs",
    opt_all_status: "All Status",
    opt_active: "Active",
    opt_completed: "Completed",
    plug_ev: "Plug EV",
    unplug_ev: "Unplug EV",
    evse_current: "Current",
    evse_power: "Power",
    evse_cap: "OCPP Cap",
    bar_actual: "Actual (A)",
    bar_cap: "OCPP Cap (A)",
    btn_drop_lwt: "Drop (LWT)",
    btn_reconnect: "Reconnect",
    btn_urgent: "Urgent (30m)",
    btn_normal: "Normal",
    btn_remote_start: "Remote Start",
    btn_remote_stop: "Remote Stop",
    btn_reset: "Reset",
    mode_equal: "Equal Split",
    mode_priority: "SoC-Priority",
    der_temp: "Transformer Temp",
    der_voltage: "Grid Voltage",
    der_solar: "Solar PV Offset",
    der_bess: "BESS Discharge",
    lbl_base_slider: "Building Base Load",
    btn_24h_cycle: "24h Daily Cycle",
    btn_real_data: "Real Campus Data",
    btn_upload_csv: "Upload CSV",
    btn_sample_csv: "Sample CSV",
    spot_lbl: "Dynamic Spot Tariff (TL/kWh):",
    btn_apply_spot: "Apply Spot",
    btn_auto_tou: "Auto ToU",
    no_alerts: "No alerts matching filter",
    no_sessions: "No matching sessions.",
    status_charging: "charging",
    status_idle: "idle",
    status_paused_by_lb: "paused (6A)",
    status_full: "full",
    status_offline: "offline",
    status_active: "active",
    status_completed: "completed",
  },
  tr: {
    nav_overview: "Genel Özet",
    nav_chargers: "Şarj & Kontrol",
    nav_audit: "Denetim & Oturumlar",
    kpi_exceedance: "Şalter Aşımı (≤ 99 A)",
    kpi_latency: "Kısma Tepki Gecikmesi",
    kpi_utilization: "Kapasite Kullanım Oranı",
    kpi_recovery: "Çevrimdışı LWT Kurtarma",
    feeder_title: "100 A Bina Ana Besleyicisi",
    unmanaged_lbl: "Yönetimsiz Yük",
    stat_base: "Baz Yük",
    stat_ev: "EV Yükü",
    stat_headroom: "Kalan Kapasite",
    stat_tariff: "Tarife",
    stat_delivered: "Aktarılan",
    stat_eff_limit: "Etkin Limit",
    stat_cost_saved: "Tasarruf",
    stat_peak_shaved: "Pik Tıraşlama",
    forecast_lbl: "+5dk / +15dk Tahmin",
    risk_low: "düşük",
    risk_medium: "orta",
    risk_high: "yüksek",
    chart_title: "Anlık Besleyici Yükü: GridBalance-IoT vs. Yönetimsiz",
    tab_scenarios: "Senaryolar & Stres Testi",
    tab_der: "DER & Termal Kontroller",
    alerts_title: "Uyarı ve Denetim Akışı",
    sessions_title: "Şarj Oturumları ve Enerji Denetimi",
    th_session: "Oturum ID",
    th_evse: "İstasyon",
    th_energy: "Enerji (kWh)",
    th_cost: "Maliyet (TL)",
    th_peak: "Pik (A)",
    bill_energy_lbl: "Toplam Enerji",
    bill_cost_lbl: "Oturum Maliyeti",
    bill_saved_lbl: "Pik Tasarrufu",
    evse_bar_title: "İstasyon Bazlı Akım vs. OCPP Limiti",
    th_throttles: "Kısma",
    th_status: "Durum",
    btn_clear: "Temizle",
    filter_all: "Tümü",
    filter_critical: "Kritik",
    filter_warning: "Uyarı",
    filter_info: "Bilgi",
    opt_all_evses: "Tüm İstasyonlar",
    opt_all_status: "Tüm Durumlar",
    opt_active: "Aktif",
    opt_completed: "Tamamlandı",
    plug_ev: "Araç Bağla",
    unplug_ev: "Araç Ayır",
    evse_current: "Akım",
    evse_power: "Güç",
    evse_cap: "OCPP Limiti",
    bar_actual: "Gerçekleşen (A)",
    bar_cap: "OCPP Limiti (A)",
    btn_drop_lwt: "Düşür (LWT)",
    btn_reconnect: "Bağlan",
    btn_urgent: "Acil (30dk)",
    btn_normal: "Normal",
    btn_remote_start: "Uzaktan Başlat",
    btn_remote_stop: "Uzaktan Durdur",
    btn_reset: "Sıfırla",
    mode_equal: "Eşit Dağıtım",
    mode_priority: "SoC Öncelikli",
    der_temp: "Trafo Sıcaklığı",
    der_voltage: "Şebeke Gerilimi",
    der_solar: "Solar PV Desteği",
    der_bess: "BESS Deşarjı",
    lbl_base_slider: "Bina Baz Yükü",
    btn_24h_cycle: "24s Gün Döngüsü",
    btn_real_data: "Gerçek Kampüs Verisi",
    btn_upload_csv: "CSV Yükle",
    btn_sample_csv: "Örnek CSV",
    spot_lbl: "Dinamik Spot Tarife (TL/kWh):",
    btn_apply_spot: "Spot Uygula",
    btn_auto_tou: "Otomatik ToU",
    no_alerts: "Filtreye uyan uyarı yok",
    no_sessions: "Eşleşen oturum yok.",
    status_charging: "şarj oluyor",
    status_idle: "boşta",
    status_paused_by_lb: "beklemede (6A)",
    status_full: "dolu",
    status_offline: "çevrimdışı",
    status_active: "aktif",
    status_completed: "tamamlandı",
  },
};

function currentLang() {
  return localStorage.getItem("gridbalance-lang") || "en";
}

function t(key) {
  const dict = I18N[currentLang()] || I18N.en;
  return dict[key] || I18N.en[key] || key;
}

function applyLang(lang) {
  const dict = I18N[lang] || I18N.en;
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    const key = el.getAttribute("data-i18n");
    if (dict[key]) el.textContent = dict[key];
  });
  const btn = document.getElementById("btn-lang");
  if (btn) btn.textContent = lang === "tr" ? "EN" : "TR";
}

function toggleLang() {
  const next = currentLang() === "en" ? "tr" : "en";
  localStorage.setItem("gridbalance-lang", next);
  applyLang(next);
  if (typeof evseBarChart !== "undefined" && evseBarChart) {
    evseBarChart.data.datasets[0].label = t("bar_actual");
    evseBarChart.data.datasets[1].label = t("bar_cap");
    evseBarChart.update("none");
  }
  if (window._lastSnapshot && typeof updateDashboard === "function") {
    updateDashboard(window._lastSnapshot, true);
  }
}

document.addEventListener("DOMContentLoaded", () => {
  applyLang(currentLang());
});
