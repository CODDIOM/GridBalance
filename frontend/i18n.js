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
    chart_title: "Real-Time Feeder Load: GridBalance-IoT vs. Unmanaged",
    tab_scenarios: "Scenarios & Stress Test",
    tab_der: "DER & Thermal Controls",
    alerts_title: "Alert & Audit Feed",
    sessions_title: "Charging Sessions & Energy Audit",
    th_session: "Session ID",
    th_evse: "EVSE",
    th_energy: "Energy (kWh)",
    th_peak: "Peak (A)",
    th_throttles: "Throttles",
    th_status: "Status",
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
    chart_title: "Anlık Besleyici Yükü: GridBalance-IoT vs. Yönetimsiz",
    tab_scenarios: "Senaryolar & Stres Testi",
    tab_der: "DER & Termal Kontroller",
    alerts_title: "Uyarı ve Denetim Akışı",
    sessions_title: "Şarj Oturumları ve Enerji Denetimi",
    th_session: "Oturum ID",
    th_evse: "İstasyon",
    th_energy: "Enerji (kWh)",
    th_peak: "Pik (A)",
    th_throttles: "Kısma",
    th_status: "Durum",
  },
};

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
  const current = localStorage.getItem("gridbalance-lang") || "en";
  const next = current === "en" ? "tr" : "en";
  localStorage.setItem("gridbalance-lang", next);
  applyLang(next);
}

document.addEventListener("DOMContentLoaded", () => {
  applyLang(localStorage.getItem("gridbalance-lang") || "en");
});
