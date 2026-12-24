"""Headless Playwright browser smoke test verifying desktop + mobile layout, Autopilot, and 0 errors."""

from __future__ import annotations

import json
import os
import re
import shutil
import threading
import time
from pathlib import Path

import pytest
import uvicorn

from backend.control_core import ControlCoreState
from backend.main import app


def _start_uvicorn_in_thread():
    config = uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning", lifespan="off")
    server = uvicorn.Server(config)

    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(50):
        if server.started and server.servers:
            sock = server.servers[0].sockets[0]
            return server, thread, sock.getsockname()[1]
        time.sleep(0.05)
    raise RuntimeError("Uvicorn test server failed to start")


def test_browser_ui_desktop_and_mobile_smoke():
    if os.getenv("GRIDBALANCE_BROWSER_E2E") != "1":
        pytest.skip("Set GRIDBALANCE_BROWSER_E2E=1 to run headless Playwright UI smoke tests.")
    sync_api = pytest.importorskip("playwright.sync_api")

    prev_core = app.state.core
    app.state.core = ControlCoreState(":memory:")
    server, thread, port = _start_uvicorn_in_thread()
    base_url = f"http://127.0.0.1:{port}/?demo=1"
    chrome_bin = shutil.which("google-chrome") or shutil.which("chromium")
    launch_kwargs: dict = {"headless": True}
    if chrome_bin and Path(chrome_bin).exists():
        launch_kwargs["executable_path"] = chrome_bin

    console_errors: list[str] = []
    failed_requests: list[str] = []
    http_errors: list[str] = []

    try:
        with sync_api.sync_playwright() as p:
            browser = p.chromium.launch(**launch_kwargs)
            page = browser.new_page(viewport={"width": 1920, "height": 1080})
            page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
            page.on("requestfailed", lambda req: failed_requests.append(req.url))
            page.on("response", lambda resp: http_errors.append(f"{resp.status} {resp.url}") if resp.status >= 400 else None)

            page.goto(base_url, wait_until="networkidle")
            page.wait_for_selector("#managed-total")
            assert page.locator("#btn-autopilot").is_visible()
            assert page.locator("#agent-strip-mode-pill").is_visible()
            assert not page.locator("#ai-agent-strip .agent-mode-group").is_visible()
            assert "undefined" not in page.locator("#site-selector").inner_text()
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")

            # Verify unified Autopilot toggle synchronizes DER + AI Ops Agent and simplifies Topbar
            assert not page.locator(".topbar .mode-switch").is_visible()
            page.locator("#btn-autopilot").click()
            page.wait_for_function("!window._autopilotEnabled && document.getElementById('agent-strip-mode-pill').innerText.includes('SHADOW')", timeout=4000)
            assert page.locator(".topbar .mode-switch").is_visible()
            page.locator("#btn-autopilot").click()
            page.wait_for_function("window._autopilotEnabled && document.getElementById('agent-strip-mode-pill').innerText.includes('AUTO')", timeout=4000)
            assert not page.locator(".topbar .mode-switch").is_visible()

            # Verify Operator RBAC modal sign-in replaces window.prompt cleanly
            page.locator("#btn-operator-auth").click()
            page.wait_for_selector("#auth-modal[open]", timeout=3000)
            page.locator("#auth-modal button[type='submit']").click()
            page.wait_for_function("document.getElementById('btn-operator-auth').textContent.includes('admin')", timeout=3000)

            # Verify #site-selector switches to site2 (160A) and back to site1 (100A) in demo mode
            page.locator("#site-selector").select_option("site2")
            page.wait_for_function("document.getElementById('site-selector').value === 'site2'", timeout=3000)
            demo_sites = page.evaluate("async () => (await fetch('/api/sites')).json()")
            assert any(s["site_id"] == "site2" and s["active"] is True for s in demo_sites)
            demo_health = page.evaluate("async () => (await fetch('/api/health')).json()")
            assert demo_health["feeder_limit_a"] == 160.0
            page.wait_for_function("document.querySelector('.feeder-card .card-header h2').innerText.includes('160 A')", timeout=4000)
            page.locator("#site-selector").select_option("site1")
            page.wait_for_function("document.getElementById('site-selector').value === 'site1'", timeout=3000)

            # Exercise Overview 24h Time Scrubber & Auto-Play
            page.locator("details.overview-details > summary").click()
            page.locator("button[data-i18n='btn_scrubber_night']").click()
            assert page.locator("#scrubber-hour-label").inner_text() == "03:00"
            page.locator("button[data-i18n='btn_scrubber_peak']").click()
            assert page.locator("#scrubber-hour-label").inner_text() == "19:00"
            page.locator("#btn-scrubber-play").click()
            assert "active" in (page.locator("#btn-scrubber-play").get_attribute("class") or "")
            page.locator("#btn-scrubber-play").click()

            # Verify Audit & Sessions API JSON dropdown opens modal with Copy JSON and 0 404s
            page.locator("button[data-i18n='nav_audit']").click()
            assert page.locator("#audit-integrity-badge").is_visible()
            page.locator("#audit-integrity-badge").click()
            page.wait_for_selector("#ocpp-modal[open]", timeout=3000)
            assert "entries_checked" in page.locator("#ocpp-modal-body").inner_text()
            page.locator("#ocpp-modal .ocpp-close-btn").click()
            page.locator("summary[data-i18n='btn_api_exports']").click()
            page.locator("a[data-i18n='btn_kpi_json']").click()
            page.wait_for_selector("#ocpp-modal[open]", timeout=3000)
            page.locator("#btn-copy-modal-json").click()
            page.locator("#ocpp-modal .ocpp-close-btn").click()

            # Exercise OCPP 2.0.1 diagnostics buttons
            page.locator("#view-audit details.inline-advanced > summary").click()
            page.locator("button[data-i18n='btn_ocpp2_sec']").click()
            page.locator("button[data-i18n='btn_ocpp2_tx']").click()
            page.locator("button[data-i18n='btn_ocpp2_vars']").click()
            page.locator("button[data-i18n='btn_ocpp2_setvars']").click()
            page.locator("button[data-i18n='btn_ocpp2_report']").click()
            page.locator("#ocpp-evse-select").select_option("evse-2")
            page.locator("button[data-i18n='btn_ocpp2_boot']").click()
            page.locator("button[data-i18n='btn_ocpp2_hb']").click()
            page.locator("#ocpp-live-list li.ocpp-clickable").first.click()
            page.wait_for_selector("#ocpp-modal[open]", timeout=3000)
            assert "EVSE-2" in page.locator("#ocpp-modal-title").inner_text()
            page.locator("#ocpp-modal .ocpp-close-btn").click()

            # Verify Chargers -> expanded EV catalog selection & OCPP 2.0.1 quick-switch
            page.locator("button[data-i18n='nav_chargers']").click()
            page.locator("select[data-id='evse-1']").select_option("Hyundai Ioniq 5")
            assert "Hyundai Ioniq 5" in page.locator("#evse-grid .evse-card").first.inner_text()
            assert page.evaluate("""() => Array.from(document.querySelectorAll('#evse-grid .evse-card')).every(card => {
                const cr = card.getBoundingClientRect();
                return Array.from(card.querySelectorAll('.evse-actions-primary > *')).every(el => {
                    const er = el.getBoundingClientRect();
                    return er.left >= cr.left - 1 && er.right <= cr.right + 1;
                });
            })""")
            adv = page.locator("#evse-grid .evse-card").nth(2).locator("details.evse-advanced")
            adv.locator("summary").click()
            assert adv.get_attribute("open") is not None
            page.evaluate("""() => {
                window._evSelRef = document.querySelector("select[data-id='evse-3']");
                window._evSelRef.focus();
            }""")
            page.wait_for_timeout(2300)
            assert adv.get_attribute("open") is not None
            assert page.evaluate("""() => {
                const cur = document.querySelector("select[data-id='evse-3']");
                return cur === window._evSelRef && document.activeElement === cur;
            }""")
            adv.locator("summary").click()
            assert adv.get_attribute("open") is None
            page.locator("button[data-id='evse-3'][onclick*='openOcppConsole']").click()
            assert page.locator("#ocpp-evse-select").input_value() == "evse-3"
            page.locator("button[data-i18n='btn_ocpp2_status']").click()
            assert page.locator("#action-toast").is_visible()
            page.locator("button[data-i18n='btn_ocpp2_model']").click()
            page.wait_for_selector("#ocpp-modal[open]", timeout=3000)
            assert "EVSE-3" in page.locator("#ocpp-modal-title").inner_text()
            page.locator("#ocpp-modal .ocpp-close-btn").click()

            # Verify the chat-first agent card: one advanced drawer holds the what-if sandbox,
            # the copilot answer arrives as a chat turn, and the outcome memory can be cleared.
            page.locator("button[data-i18n='nav_chargers']").click()
            agent_more = page.locator("#ai-agent-card details.agent-more")
            agent_more.locator("summary").click()
            assert agent_more.get_attribute("open") is not None
            page.locator("#agent-whatif-cap").fill("70")
            page.locator("#agent-whatif-bess").fill("10")
            page.locator("#agent-whatif-mode").select_option("soc_priority")
            page.locator("button[data-i18n='agent_whatif_run']").click()
            page.wait_for_selector("#agent-whatif-result .agent-whatif-stats", timeout=5000)
            assert page.locator("#agent-whatif-verdict").inner_text() in ("SAFE", "TIGHT", "VIOLATION")
            assert "70.0 A" in page.locator("#agent-whatif-cap-label").inner_text()
            page.locator(".agent-whatif-apply").click()
            page.wait_for_function("document.getElementById('action-toast').innerText.includes('70.0 A')", timeout=3000)

            page.locator("#agent-copilot-input").fill("Why is this recommended?")
            page.locator("#agent-copilot-form button[type='submit']").click()
            page.wait_for_selector("#agent-copilot-answer .agent-answer-text", timeout=5000)
            assert "explain" in page.locator("#agent-copilot-answer .agent-answer-meta .badge").first.inner_text()

            page.locator("#agent-copilot-input").fill("When should the EVs charge overnight?")
            page.locator("#agent-copilot-form button[type='submit']").click()
            page.wait_for_function(
                "() => { const els = document.querySelectorAll('#agent-copilot-answer .agent-bubble-user'); return els.length >= 2 && els[els.length - 1].innerText.includes('overnight'); }",
                timeout=5000,
            )
            assert "TL" in page.locator("#agent-copilot-answer .agent-answer-text").last.inner_text()
            assert "object Object" not in page.locator("#agent-copilot-answer").inner_text()

            page.locator("#agent-copilot-input").fill("planı uygula")
            page.locator("#agent-copilot-form button[type='submit']").click()
            page.wait_for_selector("#agent-copilot-answer .agent-copilot-actions .agent-apply-btn[data-q]", timeout=5000)
            page.locator("#agent-copilot-answer .agent-copilot-actions .agent-apply-btn[data-q]").last.click()
            page.wait_for_function("document.getElementById('agent-copilot-answer').innerText.includes('uygulandı')", timeout=5000)

            # Toggle TR language and verify Agent UI pill, chips & placeholder switch to Turkish, then restore EN
            page.locator("#btn-lang").click()
            page.wait_for_function("document.getElementById('agent-mode-pill').innerText.includes('OTOP')", timeout=4000)
            assert "boşluk" in page.locator("#agent-copilot-suggestions").inner_text()
            assert "Gece Tarifesi" in page.locator("#tab-panel-scenarios").inner_text()
            assert page.evaluate("feederChart.data.datasets[0].label.includes('Şalter')")
            # Dynamic alert messages follow the Turkish UI language; EN text stays unchanged.
            assert page.evaluate(
                "window.translateAlert('Heartbeat timeout (> 6 s): evse-1 marked OFFLINE.', true)"
            ) == "Kalp atışı zaman aşımı (> 6 s): evse-1 ÇEVRİMDIŞI işaretlendi."
            assert page.evaluate(
                "window.translateAlert('Heartbeat timeout (> 6 s): evse-1 marked OFFLINE.', false)"
            ) == "Heartbeat timeout (> 6 s): evse-1 marked OFFLINE."
            assert page.evaluate(
                "window.translateAlert('OCPP SecurityEvent (tamper): unsupported firmware', true)"
            ) == "OCPP güvenlik olayı (tamper): unsupported firmware"
            assert page.evaluate(
                "window.translateAlert('AI schedule applied to 3 EVSE(s) (est. savings 12.3 TL).', true)"
            ) == "3 EVSE'ye AI planı uygulandı (tahmini tasarruf 12.3 TL)."
            # Static DER labels and badges follow the Turkish UI language too.
            assert "Sınır:" in (page.locator("#der-limit-note").text_content() or "")
            assert "NOMINAL" not in (page.locator("#der-badge-temp").text_content() or "")
            # Extra static labels (modals, export links, demo badge) also switch to Turkish.
            assert page.locator("a[href='/api/schema/migrations']").text_content() == "Geçiş Şeması JSON"
            assert "EV Tak" in (page.locator("#custom-ev-modal").text_content() or "")
            assert page.locator("#ws-badge").text_content() == "Demo: Tarayıcı (2sn)"
            # Modules listening for the langchange event (fleet flow, A/B compare, PWM scope) refresh on toggle.
            assert "Filo Akışı" in (page.locator("#btn-fleet-flow").text_content() or "")
            assert "Karşılaştır" in (page.locator("#btn-ab-compare").text_content() or "")
            # AI Ops Agent insights (title, rationale, action label) follow the Turkish UI language.
            insights_text = page.locator("#agent-insight-list").inner_text()
            assert "Besleme sağlıklı — işlem gerekmiyor" in insights_text
            assert "Boş kapasite" in insights_text
            assert "Feeder healthy" not in insights_text
            assert page.evaluate(
                "window.translateInsight({title: 'Grid voltage sag at 365.0 V', rationale: 'r', action: {label: 'Cap feeder at 99.0 A'}}, true).action.label"
            ) == "Beslemeyi 99.0 A'da sınırla"
            assert page.evaluate(
                "window.translateAgentLog('Assessed 2 insight(s); top: Feeder healthy — no action required.', true)"
            ) == "2 içgörü değerlendirildi; en üst: Besleme sağlıklı — işlem gerekmiyor."
            # Evidence keys/values and what-if notes/verdicts follow the Turkish UI language.
            assert "tıkanıklık riski=düşük" in insights_text
            assert "congestion_risk" not in insights_text
            assert page.evaluate(
                "window.translateEvidenceText('congestion_risk', 'low', false)"
            ) == "congestion_risk=low"
            assert page.evaluate(
                "window.translateAgentText('Temporary cap narrows the envelope from 99.0 A to 70.0 A.', true)"
            ) == "Geçici sınır zarfı 99.0 A'dan 70.0 A'ya düşürür."
            assert page.evaluate("t('verdict_safe')") == "GÜVENLİ"
            alert_text = page.locator("#alert-list").inner_text()
            assert "Otopilot aktif" in alert_text
            assert "Autopilot active:" not in alert_text
            page.locator("#btn-lang").click()
            page.wait_for_function("document.getElementById('agent-mode-pill').innerText.includes('AUTO')", timeout=4000)
            assert "Why is this recommended?" in page.locator("#agent-copilot-answer .agent-bubble-user").first.inner_text()

            page.wait_for_selector("#agent-memory-list", timeout=3000)
            page.locator("#btn-agent-memory-clear").click()
            page.wait_for_function("!document.getElementById('btn-agent-memory-clear').disabled", timeout=3000)

            # Verify AI Planner tab: ML forecast + cost-aware plan, model card and demo parity
            page.locator("#nav-ai-tab").click()
            page.wait_for_selector("#view-ai:not(.hidden)", timeout=5000)
            page.wait_for_selector("#ai-evs .ai-ev", timeout=8000)
            assert "TL" in page.locator("#ai-stats").inner_text()
            assert page.locator("#aiPlanChart").is_visible()
            assert page.locator("#ai-model table.ai-table tbody tr").count() == 3
            assert page.locator("#ai-evs .ai-ev .ai-badge").count() >= 1
            assert page.locator("#btn-ai-export").is_visible()
            assert page.locator("#btn-ai-export-json").is_visible()
            page.locator("#ai-evs .ai-ev-ctrl").first.select_option("90")
            page.wait_for_function("document.getElementById('ai-evs').innerText.includes('target 90%')", timeout=5000)
            page.locator("#ai-evs .ai-ev-urg-btn").first.click()
            page.wait_for_function("document.getElementById('ai-window').value === 'asis'", timeout=5000)
            page.locator("#ai-window").select_option("asis")
            page.wait_for_function(
                "document.querySelectorAll('#ai-evs .ai-ev').length > 0 && "
                "document.getElementById('ai-stats').innerText.includes('TL')",
                timeout=8000,
            )
            page.locator("#btn-ai-apply").click()
            page.wait_for_selector("#ai-advisory.applied", timeout=5000)

            # Verify mobile (390x844) 0 horizontal overflow across Overview & Audit
            page.set_viewport_size({"width": 390, "height": 844})
            page.wait_for_function("document.documentElement.scrollWidth <= window.innerWidth", timeout=3000)
            page.locator("button[data-i18n='nav_overview']").click()
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            page.locator("#nav-ai-tab").click()
            page.wait_for_selector("#view-ai:not(.hidden)", timeout=5000)
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")

            # Chat-first agent panel on a 390 px screen: one bubble per question, answer below it,
            # the Autopilot switch stays reachable, and nothing overflows sideways.
            page.locator("button[data-i18n='nav_chargers']").click()
            page.wait_for_selector("#ai-agent-card", timeout=5000)
            # Keyboard path: type in the composer and press Enter, with no mouse click.
            assert page.locator("#ai-agent-card .agent-chat").get_attribute("tabindex") == "0"
            page.locator("#agent-copilot-input").fill("Why is this recommended?")
            page.locator("#agent-copilot-input").press("Enter")
            page.wait_for_function(
                "() => { const els = document.querySelectorAll('#agent-copilot-answer .agent-bubble-user'); return els.length >= 4 && els[els.length - 1].innerText.includes('Why is this recommended?'); }",
                timeout=8000,
            )
            assert "Why is this recommended?" in page.locator("#agent-copilot-answer .agent-bubble-user").last.inner_text()
            assert page.locator("#agent-copilot-answer .agent-answer-text").count() >= 1
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            assert page.locator("#agent-mode-auto").is_visible()

            # The switch paints on the next 2 s snapshot, so wait for it instead of sleeping.
            page.locator("#agent-mode-auto").click()
            page.wait_for_function(
                "document.getElementById('agent-mode-auto').classList.contains('active')", timeout=8000
            )
            assert "AUTO" in page.locator("#agent-mode-pill").inner_text()
            page.locator("#agent-mode-shadow").click()
            page.wait_for_function(
                "document.getElementById('agent-mode-shadow').classList.contains('active')", timeout=8000
            )
            assert "SHADOW" in page.locator("#agent-mode-pill").inner_text()

            # Verify floating bottom-right AI Copilot bubble works on any tab and keeps 0 overflow
            page.locator("button[data-i18n='nav_audit']").click()
            assert page.locator("#ai-fab-btn").is_visible()
            page.locator("#ai-fab-btn").click()
            page.wait_for_selector("#ai-fab-drawer:not(.hidden)", timeout=3000)
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            page.locator("#ai-fab-input").fill("How much headroom do we have right now?")
            page.locator("#ai-fab-form button[type='submit']").click()
            page.wait_for_function("document.getElementById('ai-fab-messages').innerText.includes('headroom')", timeout=5000)
            page.keyboard.press("Escape")
            page.wait_for_function("document.getElementById('ai-fab-drawer').classList.contains('hidden')", timeout=3000)

            # Verify OCPP action filter, Audit live search, Shortcuts modal & 1-Click Guided Jury Demo Tour
            page.locator("#session-search").fill("evse-1")
            page.wait_for_timeout(150)
            assert "EVSE-1" in page.locator("#sessions-tbody").inner_text()
            page.locator("button[data-i18n='btn_reset_filters']").click()
            page.locator("#ocpp-action-filter").select_option("BootNotification")
            page.locator("#ocpp-action-filter").select_option("")
            page.locator("button[data-i18n='nav_overview']").click()
            page.wait_for_selector("#btn-shortcuts-help", timeout=3000)
            page.locator("#btn-shortcuts-help").click()
            page.wait_for_selector("#shortcuts-modal[open]", timeout=3000)
            page.locator("#shortcuts-modal .ocpp-close-btn").click()
            page.wait_for_selector("#btn-jury-tour", timeout=3000)
            page.locator("#btn-ab-compare").click()
            page.wait_for_selector("#ab-compare-modal[open]", timeout=3000)
            page.locator("#ab-compare-modal .ocpp-close-btn").click()
            page.locator("#btn-digital-twin").click()
            page.wait_for_selector("#digital-twin-modal[open]", timeout=3000)
            page.wait_for_selector("#twin-stage img.twin-bg", timeout=3000)
            page.locator("#twin-plug-btn").click()
            page.wait_for_timeout(300)
            page.locator("#twin-plug-btn").click()
            page.locator("#twin-btn-solar").click()
            page.locator("#twin-btn-solar").click()
            page.locator("#digital-twin-modal .ocpp-close-btn").click()
            page.locator("#btn-presenter-notes").click()
            page.wait_for_selector("#presenter-notes-hud:not(.hidden)", timeout=3000)
            page.locator("#presenter-notes-close").click()
            page.locator("button[data-i18n='nav_chargers']").click()
            page.wait_for_selector("#agent-allocation-readout", timeout=3000)
            assert "EVSE-1" in page.locator("#agent-allocation-readout").inner_text()
            page.locator("#btn-admin-override").click()
            page.wait_for_function("document.getElementById('btn-admin-override').innerText.includes('Release')", timeout=3000)
            page.locator("#btn-admin-override").click()
            page.locator("button[data-i18n='nav_overview']").click()
            page.locator("#btn-jury-tour").click()
            page.wait_for_selector("#jury-tour-hud:not(.hidden)", timeout=3000)
            assert "1/5" in page.locator("#tour-hud-title").inner_text()
            page.locator("#tour-btn-next").click()
            page.wait_for_function("document.getElementById('tour-hud-title').innerText.includes('2/5')", timeout=3000)
            page.locator("#tour-btn-stop").click()
            page.wait_for_function("document.getElementById('jury-tour-hud').classList.contains('hidden')", timeout=3000)
            page.locator("#btn-interactive-tutorial").click()
            page.wait_for_selector("#gb-tut-card:not(.hidden)", timeout=3000)
            assert "1 / 9" in page.locator("#gb-tut-badge").inner_text()
            page.locator("#gb-tut-next").click()
            page.wait_for_function("document.getElementById('gb-tut-badge').innerText.includes('2 / 9')", timeout=3000)
            page.locator("#gb-tut-close").click()

            # Tablet landscape (1024 px): the topbar wraps onto two rows instead of overflowing sideways.
            page.set_viewport_size({"width": 1024, "height": 768})
            page.wait_for_timeout(400)
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            assert page.evaluate(
                "Array.from(document.querySelectorAll('.topbar *')).every((el) => el.getBoundingClientRect().right <= window.innerWidth + 1)"
            )

            # Reset demo wipes the stored conversation (correct localStorage key) and visible turns.
            assert page.evaluate("localStorage.getItem('gridbalance-agent-chat') !== null")
            page.evaluate("window.resetDemo()")
            page.wait_for_function("localStorage.getItem('gridbalance-agent-chat') === null", timeout=5000)
            assert page.locator("#agent-copilot-answer .agent-bubble-user").count() == 0

            # Untrusted API strings must render as text, never HTML (session/OCPP XSS guard).
            xss = '<img src=x onerror="window.__gbXss=1">'
            xss_page = browser.new_page(viewport={"width": 1280, "height": 900})
            xss_page.route(
                re.compile(r".*/api/sessions.*"),
                lambda route: route.fulfill(
                    status=200,
                    content_type="application/json",
                    body=json.dumps([
                        {
                            "session_id": xss,
                            "evse_id": xss,
                            "energy_kwh": 1.0,
                            "cost_tl": 1.0,
                            "peak_current_a": 6.0,
                            "throttle_events": xss,
                            "status": xss,
                        }
                    ]),
                ),
            )
            xss_page.route(
                re.compile(r".*/api/ocpp/logs.*"),
                lambda route: route.fulfill(
                    status=200,
                    content_type="application/json",
                    body=json.dumps([
                        {"timestamp": "2026-01-01T00:00:00", "evse_id": xss, "action": xss, "payload": {"text": xss}}
                    ]),
                ),
            )
            # No ?demo=1: the browser's demo fetch shim would bypass the network (and the route).
            xss_page.goto(f"http://127.0.0.1:{port}/", wait_until="networkidle")
            xss_page.evaluate("window.__gbXss = null")
            xss_page.locator("button[data-i18n='nav_audit']").click()
            xss_page.wait_for_function(
                "() => document.getElementById('sessions-tbody').innerText.includes('<img')", timeout=5000
            )
            xss_page.wait_for_function(
                "() => document.getElementById('ocpp-live-list').innerText.includes('<img')", timeout=5000
            )
            assert xss_page.evaluate("window.__gbXss") is None
            assert xss_page.locator("#sessions-tbody img").count() == 0
            assert xss_page.locator("#ocpp-live-list img").count() == 0
            xss_page.evaluate(
                "(x) => window.renderPwmScope({ evses: [{ evse_id: x, status: 'idle', connected_vehicle: false, current_a: 0, allocated_limit_a: 0 }] })",
                xss,
            )
            assert xss_page.evaluate("window.__gbXss") is None
            assert xss_page.locator("#pwm-scope-meta img").count() == 0
            assert "<img" in xss_page.locator("#pwm-scope-meta").inner_text().lower()
            xss_page.close()

            browser.close()
    finally:
        server.should_exit = True
        thread.join(timeout=3)
        app.state.core = prev_core

    assert http_errors == []
    assert console_errors == []
    assert failed_requests == []
