// Extra EN/TR labels for static HTML elements that are not part of i18n.js.
// Loaded after i18n.js; merges into the shared I18N dictionaries before DOMContentLoaded.
(function () {
  if (typeof I18N !== "object" || !I18N.en || !I18N.tr) return;
  const EXTRA = {
    stress_done_title: ["✅ 60-Second Stress Test Passed — Zero Breaker Trips", "✅ 60 Saniyelik Stres Testi Geçti — Sıfır Şalter Açması"],
    com473_badge: ["COM473 Validation", "COM473 Doğrulaması"],
    step_1: ["0s Idle (45A)", "0sn Boşta (45A)"],
    step_2: ["10s 3 EVs (141A)", "10sn 3 EV (141A)"],
    step_3: ["30s HVAC (156A)", "30sn Klima (156A)"],
    step_4: ["45s 1 EV Full", "45sn 1 EV Dolu"],
    phase_balance_badge: ["L1 / L2 / L3 Balance", "L1 / L2 / L3 Dengesi"],
    no_sessions_yet: ["No sessions recorded yet.", "Henüz oturum kaydı yok."],
    waiting_telemetry: ["Waiting for telemetry...", "Telemetri bekleniyor..."],
    sim_pause: ["Sim: Pause", "Sim: Duraklat"],
    benchmark_json: ["Benchmark JSON", "Kıyaslama JSON"],
    audit_verify: ["Audit Verify", "Denetim Doğrulama"],
    migrations_json: ["Migrations JSON", "Geçiş Şeması JSON"],
    sha_title: ["Inspect SHA-256 Audit Ledger Verification", "SHA-256 Denetim Kayıt Doğrulamasını İncele"],
    sha_valid_short: ["SHA-256 Valid", "SHA-256 Geçerli"],
    auth_title: ["🔒 Operator RBAC Sign-In", "🔒 Operatör RBAC Girişi"],
    auth_operator_id: ["Operator ID", "Operatör ID"],
    auth_api_key: ["API / Role Key", "API / Rol Anahtarı"],
    auth_key_placeholder: ["Optional in open demo mode", "Açık demo modunda isteğe bağlı"],
    auth_sign_out: ["Sign Out", "Çıkış Yap"],
    auth_sign_in: ["Sign In", "Giriş Yap"],
    custom_ev_title: ["🚗 Custom EV Profile", "🚗 Özel EV Profili"],
    custom_ev_model: ["Vehicle Model", "Araç Modeli"],
    custom_ev_kwh: ["Battery Capacity (kWh)", "Batarya Kapasitesi (kWh)"],
    custom_ev_soc: ["Initial SoC (%)", "Başlangıç SoC (%)"],
    btn_cancel: ["Cancel", "İptal"],
    btn_plug_ev: ["Plug EV", "EV Tak"],
  };
  Object.keys(EXTRA).forEach((key) => {
    I18N.en[key] = EXTRA[key][0];
    I18N.tr[key] = EXTRA[key][1];
  });
})();
