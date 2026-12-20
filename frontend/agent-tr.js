// Turkish localization for AI Ops Agent insight titles, rationales, action labels and decision log.
// Unknown text stays in its original form; English mode bypasses this module.
(function () {
  const RISK = { low: "düşük", medium: "orta", high: "yüksek" };
  const riskTr = (v) => RISK[v] || v;

  // Exact-string rules for rationales, titles, action labels and log messages.
  const RULES = [
    // Rule titles
    [/^Grid voltage sag at ([\d.]+) V$/, "Şebeke gerilim düşmesi: $1 V"],
    [/^Grid voltage swell at ([\d.]+) V$/, "Şebeke gerilim yükselmesi: $1 V"],
    [/^Transformer at ([\d.]+) °C — derating not automated$/, "Trafo $1 °C — kısıtlama otomatik değil"],
    [/^Feeder congestion predicted in 5 min \(([\d.]+) A base\)$/, "5 dk içinde besleme tıkanıklığı öngörülüyor ($1 A baz yük)"],
    [/^3-phase imbalance ([\d.]+) A \(> (\d+) A\)$/, "3 faz dengesizliği $1 A (> $2 A)"],
    [/^Peak tariff ([\d.]+) TL\/kWh — BESS idle at (\d+)% SoC$/, "Puant tarife $1 TL/kWh — BESS %$2 SoC'de boşta"],
    [/^([\d.]+) A solar surplus is being exported$/, "$1 A güneş fazlası şebekeye veriliyor"],
    [/^Agent cap ([\d.]+) A is no longer required$/, "Ajan sınırı $1 A artık gerekli değil"],
    [/^Off-peak window \(([\d.]+) TL\/kWh\) with ([\d.]+) A headroom$/, "Gece düşük tarife ($1 TL/kWh), $2 A boş kapasite"],
    [/^(.+) is OFFLINE \(LWT \/ heartbeat loss\)$/, "$1 ÇEVRİMDIŞI (LWT / kalp atışı kaybı)"],
    [/^(\d+) vehicle\(s\) cannot reach target SoC before departure$/, "$1 araç kalkıştan önce hedef SoC'ye ulaşamaz"],
    [/^Shifting EV load saves ([\d.]+) TL \(([\d.]+)%\)$/, "EV yükünü kaydırmak $1 TL tasarruf sağlar (%$2)"],
    [/^Feeder healthy — no action required$/, "Besleme sağlıklı — işlem gerekmiyor"],

    // Action labels
    [/^Cap feeder at ([\d.]+) A$/, "Beslemeyi $1 A'da sınırla"],
    [/^Enable Auto Thermal Guard$/, "Oto Termal Korumayı Aç"],
    [/^Reserve ([\d.]+) A fleet cap$/, "$1 A filo sınırı ayır"],
    [/^Auto-balance L1 \/ L2 \/ L3$/, "L1 / L2 / L3 otomatik dengele"],
    [/^Discharge BESS at ([\d.]+) A$/, "BESS'i $1 A'da deşarj et"],
    [/^Enable Auto BESS capture$/, "Oto BESS yakalamayı aç"],
    [/^Release agent fleet cap$/, "Ajan filo sınırını serbest bırak"],
    [/^Switch to SoC-Priority$/, "SoC Önceliğine geç"],
    [/^Soft reset (.+)$/, "$1 cihazına yumuşak sıfırlama gönder"],
    [/^Prioritise earliest departures \(SoC-Priority\)$/, "En erken kalkışlara öncelik ver (SoC Önceliği)"],
    [/^Release V2G on (.+?) for recharge$/, "$1 cihazında şarj için V2G'yi bırak"],
    [/^Release V2G on (.+)$/, "$1 cihazında V2G'yi bırak"],
    [/^Peak-shave 10 A V2G via (.+?) \((\d+)% SoC\)$/, "$1 üzerinden 10 A V2G zirve tıraşı (%$2 SoC)"],
    [/^Peak-shave 10 A V2G via (.+)$/, "$1 üzerinden 10 A V2G zirve tıraşı"],
    [/^Sync AI schedule \(([\d.]+)% save\)$/, "AI planını eşitle (%$1 tasarruf)"],

    // Rule rationales
    [/^Measured ([\d.]+) V is below the 380 V statutory floor\. Holding the feeder at ([\d.]+) A protects EVSE rectifiers(?: from over-current damage)? until voltage recovers\.$/,
      "Ölçülen $1 V, 380 V yasal tabanının altında. Beslemeyi $2 A'da tutmak, gerilim toparlanana kadar EVSE doğrultucularını aşırı akımdan korur."],
    [/^Voltage above 415 V raises apparent power on every EVSE\. Capping the feeder at ([\d.]+) A keeps the transformer inside its insulation envelope\.$/,
      "415 V üzerindeki gerilim her EVSE'de görünür gücü artırır. Beslemeyi $1 A'da sınırlamak trafoyu yalıtım zarfı içinde tutar."],
    [/^Top-oil temperature crossed the 65 °C derating knee but the thermal drift model is off\. Enabling it (?:lets|makes) the feeder limit follow the IEC 60076 load curve automatically(?: instead of relying on an operator)?\.$/,
      "Üst yağ sıcaklığı 65 °C kısıtlama dizinini geçti ama termal drift modeli kapalı. Etkinleştirmek, besleme sınırının IEC 60076 yük eğrisini otomatik izlemesini sağlar."],
    [/^Live headroom is ([\d.]+) A and the (?:moving-average )?forecaster projects ([\d.]+) A of base load within 5 minutes \((low|medium|high) risk\)\. Reserving a ([\d.]+) A fleet cap keeps total demand under 99 A\.$/,
      (m, h, p, r, cap) => `Anlık boş kapasite ${h} A ve tahminci 5 dakika içinde ${p} A baz yük öngörüyor (${riskTr(r)} risk). ${cap} A filo sınırı ayırmak toplam talebi 99 A altında tutar.`],
    [/^Live headroom is ([\d.]+) A and the (?:moving-average )?forecaster projects ([\d.]+) A of base load within 5 minutes \((low|medium|high) risk\)\. The feeder already sits at its ([\d.]+) A envelope, so a fleet cap would change nothing; shift flexible load instead\.$/,
      (m, h, p, r, eff) => `Anlık boş kapasite ${h} A ve tahminci 5 dakika içinde ${p} A baz yük öngörüyor (${riskTr(r)} risk). Besleme zaten ${eff} A zarfında; filo sınırı bir şey değiştirmez, esnek yükü kaydırın.`],
    [/^Single-phase vehicles are stacked on the same phase\. Round-robin re-assignment across L1\/L2\/L3 cuts neutral current without touching the total energy budget\.$/,
      "Tek fazlı araçlar aynı fazda yığılmış. L1/L2/L3 arasında sırayla yeniden atama, toplam enerji bütçesine dokunmadan nötr akımını düşürür."],
    [/^Discharging the stationary battery during the EPDK peak window shaves the most expensive kWh of the day and (?:simultaneously )?frees feeder headroom for EVs\.$/,
      "EPDK puant penceresinde sabit bataryayı deşarj etmek günün en pahalı kWh'lerini tıraşlar ve EV'ler için besleme kapasitesi açar."],
    [/^Auto-BESS stores the midday PV surplus instead of exporting it at a low feed-in tariff, so the same kWh can displace peak-hour imports later\.$/,
      "Oto-BESS öğle güneş fazlasını düşük satış tarifesinden şebekeye vermek yerine depolar; aynı kWh daha sonra puant saatlerde ithalatı azaltır."],
    [/^Headroom recovered to ([\d.]+) A with low congestion risk, so the temporary fleet cap can be released to restore full charging speed\.$/,
      "Boş kapasite $1 A'ya toparlandı ve tıkanıklık riski düşük; geçici filo sınırı kaldırılarak tam şarj hızı geri verilebilir."],
    [/^Cheapest energy of the day: switching to SoC-Priority water-filling drains the lowest-SoC vehicles first while the tariff is low\.$/,
      "Günün en ucuz enerjisi: SoC Önceliği dağıtımına geçmek tarife düşükken en düşük SoC'li araçları önce doldurur."],
    [/^A soft OCPP reset re-establishes the WebSocket and clears the stale reservation\. The 6 A IEC floor already protects the feeder in the meantime\.$/,
      "Yumuşak OCPP sıfırlaması WebSocket'i yeniden kurar ve eski rezervasyonu temizler. Bu sırada 6 A IEC tabanı beslemeyi zaten korur."],
    [/^The 24 h cost-aware plan leaves ([\d.]+) kWh unmet for (.+) inside the current headroom\. SoC-Priority water-filling serves the earliest departures first instead of splitting the deficit evenly across every charger\.$/,
      (m, kwh, who) => `24 saatlik maliyet odaklı plan, mevcut kapasite içinde ${kwh} kWh karşılanmamış bırakıyor (${who === "the fleet" ? "filo" : who}). SoC Önceliği dağıtımı, açığı her cihaza eşit bölmek yerine en erken kalkışlara önce hizmet verir.`],
    [/^Charging immediately \(peak (.+?), ([\d.]+) A\) costs ([\d.]+) TL against ([\d.]+) TL when the ML forecast is followed\. This is advisory: the 2 s balancer still owns the PWM duty cycle\.$/,
      (m, when, a, asap, planned) => `Hemen şarj etmek (puant ${when === "later" ? "sonra" : when}, ${a} A) ${asap} TL'ye mal olur; ML tahmini izlendiğinde ${planned} TL. Bu bir öneridir: 2 saniyelik dengeleyici PWM görev döngüsünü hâlâ kendisi yönetir.`],
    [/^Headroom ([\d.]+) A, transformer ([\d.]+) °C, voltage ([\d.]+) V, congestion risk (low|medium|high)\. The 2 s closed loop is already inside every KPI target\.$/,
      (m, h, t, v, r) => `Boş kapasite ${h} A, trafo ${t} °C, gerilim ${v} V, tıkanıklık riski ${riskTr(r)}. 2 saniyelik kapalı döngü zaten her KPI hedefinin içinde.`],

    // Decision log messages
    [/^Autonomy mode set to '(.+)'\.$/, "Otonomi modu '$1' olarak ayarlandı."],
    [/^Assessed (\d+) insight\(s\); top: (.+)\.$/, (m, n, title) => `${n} içgörü değerlendirildi; en üst: ${applyText(title, true)}.`],
    [/^Assessed (\d+) insight\(s\)\.$/, "$1 içgörü değerlendirildi."],
    [/^(.+?) (improved|underperformed) the feeder state\.$/, (m, id, res) => `${id} besleme durumunu ${res === "improved" ? "iyileştirdi" : "beklenenin altında bıraktı"}.`],
    [/^(.+?) (improved|underperformed) \(headroom ([\d.]+) → ([\d.]+) A, quality ([+-]?[\d.]+)\)\.$/,
      (m, id, res, b, a, q) => `${id} ${res === "improved" ? "iyileştirdi" : "beklenenin altında kaldı"} (boş kapasite ${b} → ${a} A, kalite ${q}).`],
    [/^(.+?) dismissed by (.+)\.$/, "$1 $2 tarafından yok sayıldı."],
    [/^Outcome memory cleared \((\d+) record\(s\)\)\.$/, "Sonuç belleği temizlendi ($1 kayıt)."],
    [/^Admin override active — final say stays with operator\.$/, "Yönetici müdahalesi aktif — son söz operatörde."],
    [/^Control returned to 100% AI Autopilot\.$/, "Kontrol %100 AI Otopilot'a döndü."],

    // What-if sandbox notes (backend and static demo wording)
    [/^Plan exceeds the ([\d.]+) A envelope(?: — rejected by the guardrail)?\.$/, "Plan $1 A zarfını aşıyor — güvenlik kuralı reddetti."],
    [/^Plan lands inside the breaker but eats the safety margin; expect throttling on the next surge\.$/, "Plan şalterin içinde kalıyor ama güvenlik payını yiyor; sonraki sıçramada kısma beklenir."],
    [/^Temporary cap (?:reduces|narrows) the envelope from ([\d.]+) A to ([\d.]+) A\.$/, "Geçici sınır zarfı $1 A'dan $2 A'ya düşürür."],
    [/^Rebalancing cuts neutral current by ([\d.]+) A\.$/, "Dengeleme nötr akımını $1 A azaltır."],
    [/^BESS discharge frees ([\d.]+) A of (?:feeder )?headroom\.$/, "BESS deşarjı $1 A besleme kapasitesi açar."],
  ];

  // Evidence keys and enum values rendered next to an insight (readable in Turkish, raw in English).
  const EVIDENCE_KEYS = {
    headroom_a: "boş kapasite (A)", congestion_risk: "tıkanıklık riski", voltage_v: "gerilim (V)",
    nominal_v: "nominal (V)", transformer_temp_c: "trafo sıcaklığı (°C)", knee_c: "dizin (°C)",
    predicted_base_5m_a: "5 dk baz yük (A)", imbalance_a: "dengesizlik (A)", tariff_tier: "tarife",
    tariff_rate_tl: "tarife (TL/kWh)", bess_soc_pct: "BESS SoC (%)", solar_a: "güneş (A)",
    base_load_a: "baz yük (A)", offline_evses: "çevrimdışı EVSE", infeasible_evses: "ulaşılamayan EVSE",
    shortfall_kwh: "eksik enerji (kWh)", planned_peak_a: "planlanan pik (A)", savings_tl: "tasarruf (TL)",
    savings_pct: "tasarruf (%)", peak_slot_hour: "pik saat", active_count: "aktif araç",
  };
  const EVIDENCE_VALUES = {
    low: "düşük", medium: "orta", high: "yüksek",
    off_peak: "Gece", standard: "Gündüz", peak: "Puant", spot: "Spot",
    true: "evet", false: "hayır",
  };

  function translateEvidenceText(key, value, isTr) {
    const val = Array.isArray(value) ? value.join(", ") : String(value);
    if (!isTr) return `${key}=${val}`;
    const k = EVIDENCE_KEYS[key] || key;
    const v = EVIDENCE_VALUES[val] || val;
    return `${k}=${v}`;
  }

  // Rationale templates split into two sentences (backend vs static demo wording differs slightly).
  function applyText(text, isTr) {
    if (!isTr || typeof text !== "string") return text;
    for (const [re, tr] of RULES) {
      if (re.test(text)) return text.replace(re, tr);
    }
    return text;
  }

  function translateInsight(ins, isTr) {
    if (!isTr || !ins || typeof ins !== "object") return ins;
    const title = applyText(ins.title, isTr);
    const rationale = applyText(ins.rationale, isTr);
    const action = ins.action ? Object.assign({}, ins.action, { label: applyText(ins.action.label, isTr) }) : ins.action;
    if (title === ins.title && rationale === ins.rationale && action === ins.action) return ins;
    return Object.assign({}, ins, { title, rationale, action });
  }

  function translateAgentLog(message, isTr) {
    const out = applyText(message, isTr);
    // Action labels are logged verbatim, so the same table covers them.
    return out;
  }

  window.translateAgentText = applyText;
  window.translateInsight = translateInsight;
  window.translateAgentLog = translateAgentLog;
  window.translateEvidenceText = translateEvidenceText;
})();
