// Turkish localization for dynamic alert messages from the backend or the static demo.
// Unknown messages stay in their original form (technical log text).
(function () {
  const state = (v) => (/^enabled/i.test(v) ? "açık" : "kapalı");

  const RULES = [
    // Connectivity, safety and load-balancer core
    [/^(.+?) reconnected and re-synced in ([\d.]+) s\.$/, "$1 yeniden bağlandı ve $2 s içinde eşitlendi."],
    [/^MQTT LWT received: (.+?) offline — 32 A reservation released immediately\.$/, "MQTT LWT alındı: $1 çevrimdışı — 32 A rezervasyon hemen serbest bırakıldı."],
    [/^Heartbeat timeout \(> ([\d.]+) s\): (.+?) marked OFFLINE\.$/, "Kalp atışı zaman aşımı (> $1 s): $2 ÇEVRİMDIŞI işaretlendi."],
    [/^6 A IEC floor active: paused (.+?) \(highest SoC\) to protect feeder\.$/, "6 A IEC tabanı aktif: şebekeyi korumak için $1 (en yüksek SoC) duraklatıldı."],
    [/^3-phase imbalance ([\d.]+) A \(> 20 A\)\.$/, "3 fazlı dengesizlik $1 A (> 20 A)."],

    // OCPP protocol acknowledgements
    [/^OCPP 1\.6J BootNotification accepted \((.+)\)\.$/, "OCPP 1.6J BootNotification kabul edildi ($1)."],
    [/^OCPP SecurityEvent \((.+)\): (.+)$/, "OCPP güvenlik olayı ($1): $2"],
    [/^OCPP WS RemoteStartTransaction accepted \(idTag=(.+)\)\.$/, "OCPP WS RemoteStartTransaction kabul edildi (idTag=$1)."],
    [/^OCPP WS RemoteStopTransaction accepted\.$/, "OCPP WS RemoteStopTransaction kabul edildi."],
    [/^OCPP WS Reset \((.+)\) accepted\.$/, "OCPP WS Reset ($1) kabul edildi."],
    [/^OCPP 2\.0\.1 SignCertificate accepted \(csr=(.+)\)\.$/, "OCPP 2.0.1 SignCertificate kabul edildi (csr=$1)."],
    [/^OCPP 2\.0\.1 SignCertificate rejected \((.+)\)\.$/, "OCPP 2.0.1 SignCertificate reddedildi ($1)."],
    [/^OCPP replay blocked: duplicate uniqueId (.+)\.$/, "OCPP tekrar saldırısı engellendi: yinelenen uniqueId $1."],
    [/^OCPP replay blocked: duplicate nonce (.+)\.$/, "OCPP tekrar saldırısı engellendi: yinelenen nonce $1."],
    [/^OCPP signature rejected \((.+)\)\.$/, "OCPP imzası reddedildi ($1)."],
    [/^OCPP signature missing on signed-only profile\.$/, "İmza zorunlu profilde OCPP imzası eksik."],
    [/^OCPP 1\.6J RemoteStartTransaction accepted \(idTag=(.+)\)\.$/, "OCPP 1.6J RemoteStartTransaction kabul edildi (idTag=$1)."],
    [/^OCPP 1\.6J RemoteStopTransaction accepted\.$/, "OCPP 1.6J RemoteStopTransaction kabul edildi."],
    [/^OCPP 1\.6J Reset \((.+)\) accepted\.$/, "OCPP 1.6J Reset ($1) kabul edildi."],
    [/^OCPP 2\.0\.1 SecurityEvent \((.+)\) verified\.$/, "OCPP 2.0.1 SecurityEvent ($1) doğrulandı."],
    [/^OCPP 2\.0\.1 SecurityEvent verified\.$/, "OCPP 2.0.1 SecurityEvent doğrulandı."],
    [/^OCPP 2\.0\.1 SetVariables \((.+)=(.+)\) applied\.$/, "OCPP 2.0.1 SetVariables ($1=$2) uygulandı."],
    [/^OCPP 2\.0\.1 SetVariables applied\.$/, "OCPP 2.0.1 SetVariables uygulandı."],
    [/^OCPP 2\.0\.1 SetChargingProfile accepted \(limit [\d.]+ A, stack \d+\)\.$/, "OCPP 2.0.1 SetChargingProfile kabul edildi (limit $1 A, yığın $2)."],
    [/^OCPP 2\.0\.1 ReserveNow accepted \(reservation (.+), token (.+)\)\.$/, "OCPP 2.0.1 ReserveNow kabul edildi (rezervasyon $1, token $2)."],
    [/^OCPP 2\.0\.1 ReserveNow rejected \((.+)\)\.$/, "OCPP 2.0.1 ReserveNow reddedildi ($1)."],
    [/^OCPP 2\.0\.1 reservation cancelled \(reservation (.+)\)\.$/, "OCPP 2.0.1 rezervasyonu iptal edildi (rezervasyon $1)."],
    [/^OCPP 2\.0\.1 reservation consumed \(token=(.+)\)\.$/, "OCPP 2.0.1 rezervasyonu kullanıldı (token=$1)."],
    [/^OCPP 2\.0\.1 transaction blocked: connector reserved for another token\.$/, "OCPP 2.0.1 işlem engellendi: konektör başka bir token için rezerve edilmiş."],
    [/^OCPP 2\.0\.1 UpdateFirmware accepted \((.+)\)\.$/, "OCPP 2.0.1 UpdateFirmware kabul edildi ($1)."],
    [/^OCPP 2\.0\.1 UpdateFirmware rejected \((.+)\)\.$/, "OCPP 2.0.1 UpdateFirmware reddedildi ($1)."],
    [/^OCPP 2\.0\.1 InstallCertificate accepted \(serial (.+), type (.+)\)\.$/, "OCPP 2.0.1 InstallCertificate kabul edildi (seri $1, tür $2)."],
    [/^OCPP 2\.0\.1 InstallCertificate rejected \((.+)\)\.$/, "OCPP 2.0.1 InstallCertificate reddedildi ($1)."],
    [/^OCPP 2\.0\.1 certificate deleted \(serial (.+)\)\.$/, "OCPP 2.0.1 sertifikası silindi (seri $1)."],
    [/^OCPP 2\.0\.1 DeleteCertificate rejected \((.+)\)\.$/, "OCPP 2.0.1 DeleteCertificate reddedildi ($1)."],
    [/^OCPP 2\.0\.1 CertificateSigned accepted \(serial (.+)\)\.$/, "OCPP 2.0.1 CertificateSigned kabul edildi (seri $1)."],
    [/^OCPP 2\.0\.1 CertificateSigned rejected \((.+)\)\.$/, "OCPP 2.0.1 CertificateSigned reddedildi ($1)."],
    [/^OCPP 2\.0\.1 SetVariableMonitoring accepted \((.+)\)\.$/, "OCPP 2.0.1 SetVariableMonitoring kabul edildi ($1)."],
    [/^OCPP 2\.0\.1 SetVariableMonitoring rejected \((.+)\)\.$/, "OCPP 2.0.1 SetVariableMonitoring reddedildi ($1)."],
    [/^OCPP 2\.0\.1 monitor (.+) triggered: (.+) (.+) \((.+)\)\.$/, "OCPP 2.0.1 izleyici $1 tetiklendi: $2 $3 ($4)."],
    [/^OCPP 2\.0\.1 display message (.+) accepted \((.+)\)\.$/, "OCPP 2.0.1 görüntü mesajı $1 kabul edildi ($2)."],
    [/^OCPP 2\.0\.1 display message (.+) replaced \((.+)\)\.$/, "OCPP 2.0.1 görüntü mesajı $1 değiştirildi ($2)."],
    [/^OCPP 2\.0\.1 SetDisplayMessage rejected \((.+)\)\.$/, "OCPP 2.0.1 SetDisplayMessage reddedildi ($1)."],
    [/^OCPP 2\.0\.1 display message (.+) cleared\.$/, "OCPP 2.0.1 görüntü mesajı $1 silindi."],
    [/^OCPP 2\.0\.1 ClearDisplayMessage rejected \((.+)\)\.$/, "OCPP 2.0.1 ClearDisplayMessage reddedildi ($1)."],
    [/^OCPP 2\.0\.1 GetLog rejected \((.+)\)\.$/, "OCPP 2.0.1 GetLog reddedildi ($1)."],
    [/^OCPP 2\.0\.1 GetLog accepted \(request (.+), (.+)\)\.$/, "OCPP 2.0.1 GetLog kabul edildi (istek $1, $2)."],
    [/^OCPP 2\.0\.1 GetLog canceled previous request (.+)\.$/, "OCPP 2.0.1 GetLog önceki isteği iptal etti ($1)."],
    [/^OCPP 2\.0\.1 log upload (.+) \(request (.+)\)\.$/, "OCPP 2.0.1 log yüklemesi $1 (istek $2)."],
    [/^OCPP 2\.0\.1 log upload idle\.$/, "OCPP 2.0.1 log yüklemesi boşta."],
    [/^OCPP 2\.0\.1 log status rejected \((.+)\)\.$/, "OCPP 2.0.1 log durumu reddedildi ($1)."],
    [/^OCPP 2\.0\.1 security event (.+) recorded \((.+)\)\.$/, "OCPP 2.0.1 güvenlik olayı $1 kaydedildi ($2)."],
    [/^OCPP 2\.0\.1 SecurityEventNotification rejected \((.+)\)\.$/, "OCPP 2.0.1 SecurityEventNotification reddedildi ($1)."],
    [/^OCPP 2\.0\.1 GetVariables rejected \((.+)\)\.$/, "OCPP 2.0.1 GetVariables reddedildi ($1)."],
    [/^OCPP 2\.0\.1 SetVariables rejected \((.+)\)\.$/, "OCPP 2.0.1 SetVariables reddedildi ($1)."],
    [/^OCPP 2\.0\.1 SetVariables applied \((.+) accepted, (.+) rejected\)\.$/, "OCPP 2.0.1 SetVariables uygulandı ($1 kabul, $2 reddedildi)."],
    [/^OCPP 2\.0\.1 NotifyReport rejected \((.+)\)\.$/, "OCPP 2.0.1 NotifyReport reddedildi ($1)."],
    [/^OCPP 2\.0\.1 NotifyReport received \(request (.+), (.+) variables\)\.$/, "OCPP 2.0.1 NotifyReport alındı (istek $1, $2 değişken)."],
    [/^OCPP 2\.0\.1 NotifyEvent rejected \((.+)\)\.$/, "OCPP 2.0.1 NotifyEvent reddedildi ($1)."],
    [/^OCPP 2\.0\.1 NotifyEvent recorded \(([\d]+) events, seqNo ([\d]+)\)\.$/, "OCPP 2.0.1 NotifyEvent kaydedildi ($1 olay, seqNo $2)."],
    [/^OCPP 2\.0\.1 ChangeAvailability accepted \(connector (.+) -> (.+)\)\.$/, "OCPP 2.0.1 ChangeAvailability kabul edildi (konnektör $1 -> $2)."],
    [/^OCPP 2\.0\.1 ChangeAvailability rejected \((.+)\)\.$/, "OCPP 2.0.1 ChangeAvailability reddedildi ($1)."],
    [/^OCPP 2\.0\.1 SetNetworkProfile accepted \(slot (.+), (.+)\)\.$/, "OCPP 2.0.1 SetNetworkProfile kabul edildi (yuva $1, $2)."],
    [/^OCPP 2\.0\.1 SetNetworkProfile rejected \((.+)\)\.$/, "OCPP 2.0.1 SetNetworkProfile reddedildi ($1)."],
    [/^OCPP 2\.0\.1 UnlockConnector rejected \(connector ([\d]+) unknown\)\.$/, "OCPP 2.0.1 UnlockConnector reddedildi (konnektör $1 bilinmiyor)."],
    [/^OCPP 2\.0\.1 UnlockConnector blocked \(connector ([\d]+), ongoing transaction\)\.$/, "OCPP 2.0.1 UnlockConnector engellendi (konnektör $1, devam eden işlem)."],
    [/^OCPP 2\.0\.1 UnlockConnector unlocked \(connector ([\d]+)\)\.$/, "OCPP 2.0.1 UnlockConnector kilidi açıldı (konnektör $1)."],
    [/^OCPP 2\.0\.1 UnlockConnector rejected \((.+)\)\.$/, "OCPP 2.0.1 UnlockConnector reddedildi ($1)."],
    [/^OCPP 2\.0\.1 DataTransfer accepted \(vendor (.+), message (.+)\)\.$/, "OCPP 2.0.1 DataTransfer kabul edildi (satıcı $1, mesaj $2)."],
    [/^OCPP 2\.0\.1 DataTransfer rejected \(unknown vendor (.+)\)\.$/, "OCPP 2.0.1 DataTransfer reddedildi (bilinmeyen satıcı $1)."],
    [/^OCPP 2\.0\.1 DataTransfer rejected \(unknown message (.+) for vendor (.+)\)\.$/, "OCPP 2.0.1 DataTransfer reddedildi ($2 satıcısı için bilinmeyen mesaj $1)."],
    [/^OCPP 2\.0\.1 DataTransfer rejected \((.+)\)\.$/, "OCPP 2.0.1 DataTransfer reddedildi ($1)."],
    [/^OCPP 2\.0\.1 RequestStartTransaction accepted \(transaction (.+), token (.+)\)\.$/, "OCPP 2.0.1 RequestStartTransaction kabul edildi (işlem $1, token $2)."],
    [/^OCPP 2\.0\.1 RequestStartTransaction rejected \((.+)\)\.$/, "OCPP 2.0.1 RequestStartTransaction reddedildi ($1)."],
    [/^OCPP 2\.0\.1 RequestStopTransaction accepted \(transaction (.+)\)\.$/, "OCPP 2.0.1 RequestStopTransaction kabul edildi (işlem $1)."],
    [/^OCPP 2\.0\.1 RequestStopTransaction rejected \((.+)\)\.$/, "OCPP 2.0.1 RequestStopTransaction reddedildi ($1)."],
    [/^OCPP 2\.0\.1 firmware installed \((.+)\)\.$/, "OCPP 2.0.1 ürün yazılımı kuruldu ($1)."],
    [/^OCPP 2\.0\.1 firmware update failed \((.+)\)\.$/, "OCPP 2.0.1 ürün yazılımı güncellemesi başarısız ($1)."],
    [/^OCPP 2\.0\.1 firmware status rejected \((.+)\)\.$/, "OCPP 2.0.1 ürün yazılımı durumu reddedildi ($1)."],
    [/^OCPP authorization rejected \((.+)\) for (.+)\.$/, "OCPP yetkilendirmesi reddedildi ($1) — $2."],
    [/^OCPP 2\.0\.1 BootNotification Accepted \(interval=10s\)\.$/, "OCPP 2.0.1 BootNotification kabul edildi (aralık=10s)."],
    [/^OCPP 2\.0\.1 BootNotification Accepted\.$/, "OCPP 2.0.1 BootNotification kabul edildi."],
    [/^OCPP 1\.6 Soft Reset executed; EVSE restored\.$/, "OCPP 1.6 Soft Reset çalıştırıldı; EVSE geri geldi."],

    // Operator and AI agent actions
    [/^Autonomy mode set to '(.+)'(?: by operator)?\.$/, "Otonomi modu '$1' olarak ayarlandı."],
    [/^Operator fleet cap set to ([\d.]+) A \(Admin Override\)\.$/, "Operatör filo sınırı $1 A olarak ayarlandı (Yönetici Müdahalesi)."],
    [/^Admin override released — 100% control returned to AI Autopilot\.$/, "Yönetici müdahalesi kaldırıldı — kontrolün %100'ü AI Otopilot'a döndü."],
    [/^Admin override active — AI preserves operator decisions\.$/, "Yönetici müdahalesi aktif — AI operatör kararlarını koruyor."],
    [/^Operator action '(.+)' sent to (.+)\.$/, "Operatör komutu '$1' $2 cihazına gönderildi."],
    [/^AI schedule applied to (\d+) EVSE\(s\) by (.+) \(est\. savings ([\d.]+) TL\)\.$/, "$2 tarafından $1 EVSE'ye AI planı uygulandı (tahmini tasarruf $3 TL)."],
    [/^AI schedule applied to (\d+) EVSE\(s\) \(est\. savings ([\d.]+) TL\)\.$/, "$1 EVSE'ye AI planı uygulandı (tahmini tasarruf $2 TL)."],
    [/^AI Auto-Healed (.+): OCPP Soft Reset recovered link & cleared fault\.$/, "Yapay zekâ $1 cihazını onardı: OCPP Soft Reset bağlantıyı geri getirdi ve arızayı temizledi."],
    [/^AI Ops Agent applied: (.+)\.$/, "AI Operasyon Ajanı uyguladı: $1."],
    [/^Unified Autopilot (enabled|disabled) via copilot by (.+)\.$/, (m, st, op) => `Birleşik Otopilot, ${op} tarafından copilot ile ${st === "enabled" ? "açıldı" : "kapatıldı"}.`],
    [/^Autonomous V2G active: (.+) discharging 10 A(?: during peak)?\.$/, "Otonom V2G aktif: $1 10 A deşarj ediyor."],

    // DER, tariffs and grid quality
    [/^Solar PV self-consumption offset set to ([\d.]+) A\.$/, "Güneş PV öz-tüketim dengelemesi $1 A olarak ayarlandı."],
    [/^Stationary BESS discharging ([\d.]+) A \(SoC ([\d.]+)%\)\.$/, "Sabit BESS $1 A deşarj ediyor (SoC %$2)."],
    [/^Allocation mode switched to (.+)\.$/, "Tahsis modu $1 olarak değiştirildi."],
    [/^Simulation speed set to ([\d.]+)x \((paused|running)\)\.$/, (m, sp, st) => `Simülasyon hızı ${sp}x olarak ayarlandı (${st === "paused" ? "duraklatıldı" : "çalışıyor"}).`],
    [/^Building base load adjusted to ([\d.]+) A\.$/, "Bina temel yükü $1 A olarak ayarlandı."],
    [/^Demo KPIs, DER offsets, and alert feed reset\.$/, "Demo KPI'ları, DER dengelemesi ve uyarı akışı sıfırlandı."],
    [/^Auto-BESS (enabled|disabled)(?: \((.+)\))?\.$/, (m, st, detail) => {
      const map = { "solar capture + peak shaving": "güneş yakalama + zirve tıraşlama", "manual mode": "manuel mod" };
      return `Oto-BESS ${state(st)}${detail ? ` (${map[detail] || detail})` : ""}.`;
    }],
    [/^Auto transformer thermal physics (enabled|disabled)\.$/, (m, st) => `Oto trafo termal fiziği ${state(st)}.`],
    [/^Auto Thermal (enabled|disabled)\.$/, (m, st) => `Oto Termal ${state(st)}.`],
    [/^Transformer at ([\d.]+)°C — thermal derating active \(limit ([\d.]+) A\)\.$/, "Trafo $1°C — termal derating aktif (sınır $2 A)."],
    [/^Transformer at ([\d.]+)°C — nominal ([\d.]+) A limit restored\.$/, "Trafo $1°C — nominal $2 A sınırı geri geldi."],
    [/^Restored automatic ToU tariff schedule\.$/, "Otomatik saatlik tarife programı geri yüklendi."],
    [/^Dynamic spot tariff active: ([\d.]+) TL\/kWh\.$/, "Dinamik spot tarife aktif: $1 TL/kWh."],
    [/^Under-voltage sag \(([\d.]+) V < 380 V\): feeder derated to ([\d.]+) A\.$/, "Gerilim düşmesi ($1 V < 380 V): besleme $2 A seviyesine düşürüldü."],
    [/^Grid voltage swell: ([\d.]+) V \(nominal 400 V\)\.$/, "Şebeke gerilim yükselmesi: $1 V (nominal 400 V)."],
    [/^Grid voltage set to ([\d.]+) V \(nominal\)\.$/, "Şebeke gerilimi $1 V (nominal) olarak ayarlandı."],
    [/^Grid voltage anomaly: ([\d.]+) V\.$/, "Şebeke gerilim anormalliği: $1 V."],

    // EVSE fault, cap and phase actions
    [/^Per-EVSE manual cap cleared on (.+)\.$/, "$1 cihazında manuel sınır kaldırıldı."],
    [/^Per-EVSE manual cap pinned to ([\d.]+) A on (.+)\.$/, "$2 cihazında manuel sınır $1 A olarak sabitlendi."],
    [/^Ground-fault \/ contactor trip on (.+) — output cut to 0 A\.$/, "$1 cihazında toprak kaçağı / kontaktör açması — çıkış 0 A'ya kesildi."],
    [/^Ground-fault on (.+) — output cut to 0 A\.$/, "$1 cihazında toprak kaçağı — çıkış 0 A'ya kesildi."],
    [/^Fault cleared on (.+); charger restored\.$/, "$1 cihazında arıza temizlendi; şarj cihazı geri geldi."],
    [/^Auto-balanced 1-phase EVSEs across L1\/L2\/L3(?:: (.+))?\.$/, (m, detail) => {
      const d = detail ? detail.replace(/^all 3-phase$/, "tüm 3 fazlı") : "";
      return `Tek fazlı EVSE'ler L1/L2/L3 arasında otomatik dengelendi${d ? `: ${d}` : ""}.`;
    }],
    [/^Bulk fleet action '(.+)' applied to all (\d+) EVSEs\.$/, "Toplu filo komutu '$1' tüm $2 EVSE'ye uygulandı."],
    [/^Bulk (plug|unplug) applied to all EVSEs\.$/, (m, act) => `Toplu ${act === "plug" ? "takma" : "çıkarma"} tüm EVSE'lere uygulandı.`],

    // Sites, backup and config
    [/^Switched active substation to '?([^' ]+)'? \(([\d.]+) ?A(?: feeder cap, ([\d.]+) ?A margin)?\)\.$/, (m, id, cap, margin) => `Aktif trafo merkezi ${id} olarak değiştirildi (${cap}A kapasite${margin ? `, ${margin}A pay` : ""}).`],
    [/^Registered site '(.+)' \((.+), ([\d.]+) A\)\.$/, "Yeni saha '$1' kaydedildi ($2, $3 A)."],
    [/^On-demand database backup written \((\d+) bytes\)\.$/, "İsteğe bağlı veritabanı yedeği yazıldı ($1 bayt)."],
    [/^Offsite database backup uploaded \((\d+) bytes\)\.$/, "Uzak konuma veritabanı yedeği yüklendi ($1 bayt)."],
    [/^Site configuration updated\.$/, "Saha yapılandırması güncellendi."],

    // Scenarios, daily cycle, stress test and dataset replay
    [/^Off-Peak Night activated: 20 A base, 2 EVs @ full 32 A \(84 A total\)\.$/, "Gece Düşük Tarife senaryosu: 20 A temel, 2 EV tam 32 A (toplam 84 A)."],
    [/^Campus Daytime Peak activated: 45 A base, 3 EVs \(Unmanaged = 141 A Trip\)\.$/, "Kampüs Gündüz Zirvesi senaryosu: 45 A temel, 3 EV (Kontrolsüz = 141 A Açma)."],
    [/^Peak \+ HVAC Surge activated: 60 A base, 3 EVs \(13 A safe throttle\)\.$/, "Zirve + Klima Sıçraması senaryosu: 60 A temel, 3 EV (13 A güvenli kısıtlama)."],
    [/^6 A IEC Floor Test: 80 A base \+ 4 EVs -> highest-SoC EVSE paused\.$/, "6 A IEC Taban Testi: 80 A temel + 4 EV -> en yüksek SoC'li EVSE duraklatıldı."],
    [/^Started 60-Second Stress Test \(Zero Breaker Trips proof\)\.$/, "60 Saniyelik Stres Testi başlatıldı (Sıfır Şalter Açması kanıtı)."],
    [/^Started 24-Hour Accelerated Daily Cycle( \(Night -> Solar Midday -> Evening Peak\))?\.$/, (m, detail) => `24 Saatlik Hızlandırılmış Günlük Döngü başlatıldı${detail ? " (Gece -> Güneşli Öğle -> Akşam Zirvesi)" : ""}.`],
    [/^Replaying uploaded real meter CSV \((\d+) rows\)\.$/, "Yüklenen gerçek sayaç CSV'si oynatılıyor ($1 satır)."],
    [/^Replaying real dataset '([^']+)' \((\d+) intervals\)\.$/, "Gerçek veri seti '$1' oynatılıyor ($2 aralık)."],
    [/^Replaying (\S+) real dataset \((\d+) intervals\)\.$/, "Gerçek veri seti '$1' oynatılıyor ($2 aralık)."],
    [/^Replaying Istanbul Campus 24h real meter dataset(?: \((\d+) intervals\))?\.$/, (m, n) => `İstanbul Kampüs 24 saatlik gerçek sayaç veri seti oynatılıyor${n ? ` (${n} aralık)` : ""}.`],
    [/^Stage 1 \(0–10s\): Building idle at 45 A base load\.$/, "Aşama 1 (0–10 sn): Bina boşta, 45 A temel yük."],
    [/^Stage 2 \(10–30s\): 3 EVs plugged in \(Unmanaged = 141 A Trip!\)\.$/, "Aşama 2 (10–30 sn): 3 EV takıldı (Kontrolsüz = 141 A Açma!)."],
    [/^Stage 3 \(30–45s\): HVAC Surge \(\+15 A -> 60 A base; Unmanaged = 156 A Fault!\)\.$/, "Aşama 3 (30–45 sn): Klima Sıçraması (+15 A -> 60 A temel; Kontrolsüz = 156 A Arıza!)."],
    [/^Stage 4 \(45–60s\): EVSE-3 full\/unplugged; headroom redistributed to remaining 2 EVs\.$/, "Aşama 4 (45–60 sn): EVSE-3 doldu/ayrıldı; boş kapasite kalan 2 EV'ye dağıtıldı."],
    [/^00:00–08:00 Night Off-Peak: 20 A base, 0 A Solar, off-peak tariff\.$/, "00:00–08:00 Gece Düşük Tarife: 20 A temel, 0 A güneş, düşük tarife."],
    [/^08:00–16:00 Midday Solar: 45 A base, 25 A Solar PV offset \(20 A net\)\.$/, "08:00–16:00 Güneşli Öğle: 45 A temel, 25 A güneş PV dengelemesi (20 A net)."],
    [/^16:00–24:00 Evening Peak: 60 A base, 0 A Solar, peak tariff\.$/, "16:00–24:00 Akşam Zirvesi: 60 A temel, 0 A güneş, zirve tarife."],
    [/^24-Hour Daily Cycle completed with 0 breaker trips!$/, "24 Saatlik Günlük Döngü 0 şalter açmasıyla tamamlandı!"],
    [/^60-Second Stress Test completed with 0 breaker trips!$/, "60 Saniyelik Stres Testi 0 şalter açmasıyla tamamlandı!"],

    // Static demo seed alerts
    [/^Autopilot active: 2s closed-loop SoC-Priority, Auto-BESS & Thermal Guard\.$/, "Otopilot aktif: 2 sn kapalı çevrim SoC önceliği, Oto-BESS ve Termal Koruma."],
    [/^Peak shaving clamped unmanaged 141\.0 A wave to <= 99 A feeder limit\.$/, "Zirve tıraşlama, kontrolsüz 141.0 A dalgasını <= 99 A besleme sınırına çekti."],
    [/^TLS 1\.3 & Mosquitto ACL topic isolation verified across 4 EVSEs\.$/, "TLS 1.3 ve Mosquitto ACL konu izolasyonu 4 EVSE'de doğrulandı."],
    [/^Tamper-evident SHA-256 ledger chain initialized \(0 anomalies\)\.$/, "Değiştirilemez SHA-256 kayıt zinciri başlatıldı (0 anomali)."],
  ];

  function translateAlert(message, isTr) {
    if (!isTr || typeof message !== "string") return message;
    for (const [re, tr] of RULES) {
      if (re.test(message)) return message.replace(re, tr);
    }
    return message;
  }

  window.translateAlert = translateAlert;
})();
