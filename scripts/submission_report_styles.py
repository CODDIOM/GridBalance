"""CSS stylesheet template for GridBalance-IoT COM473 Final Project Report PDF."""

from __future__ import annotations

REPORT_CSS = """
  @page {
    size: A4;
    margin: 16mm 17mm 18mm 17mm;
    @bottom-left { content: "COM473 Capstone Project · Istanbul Aydin University"; font-size: 8.5pt; color: #64748b; font-family: "Plus Jakarta Sans", Arial, sans-serif; }
    @bottom-right { content: "Page " counter(page) " of " counter(pages); font-size: 8.5pt; color: #64748b; font-family: "Plus Jakarta Sans", Arial, sans-serif; }
  }
  @page :first {
    margin: 0;
    @bottom-left { content: none; }
    @bottom-right { content: none; }
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { font-family: "Plus Jakarta Sans", "Segoe UI", Arial, sans-serif; color: #1e293b; line-height: 1.5; font-size: 9.4pt; }

  /* Cover */
  .cover {
    width: 210mm; min-height: 297mm; padding: 24mm 22mm;
    background: __COVER_BG_CSS__;
    color: #f8fafc; display: flex; flex-direction: column; justify-content: space-between;
    page-break-after: always;
  }
  .cover-top { display: flex; align-items: center; gap: 14px; border-bottom: 1px solid rgba(255,255,255,0.18); padding-bottom: 14px; }
  .cover-top img { width: 50px; height: 50px; border-radius: 12px; }
  .cover-top .uni { font-size: 10.5pt; font-weight: 700; letter-spacing: 0.04em; color: #5eead4; text-transform: uppercase; }
  .cover-top .dept { font-size: 9.2pt; color: #cbd5e1; margin-top: 2px; }
  .cover-hero { margin: 14mm 0 10mm 0; }
  .cover-tag { display: inline-block; padding: 5px 12px; border-radius: 999px; background: rgba(15,23,42,0.72); border: 1px solid rgba(94,234,212,0.5); color: #5eead4; font-size: 8.8pt; font-weight: 700; margin-bottom: 12px; }
  .cover h1 { font-size: 27pt; line-height: 1.15; font-weight: 800; letter-spacing: -0.02em; margin-bottom: 10px; text-shadow: 0 2px 12px rgba(0,0,0,0.45); }
  .cover-sub { font-size: 11pt; color: #e2e8f0; max-width: 155mm; line-height: 1.4; font-weight: 500; }
  .cover-metrics { display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin-top: 12mm; }
  .cm-card { background: rgba(15,23,42,0.72); border: 1px solid rgba(255,255,255,0.18); border-radius: 10px; padding: 11px 12px; backdrop-filter: blur(6px); }
  .cm-val { font-size: 16pt; font-weight: 800; color: #5eead4; display: block; }
  .cm-lbl { font-size: 8pt; color: #e2e8f0; margin-top: 2px; display: block; }
  .cover-meta { border-top: 1px solid rgba(255,255,255,0.18); display: grid; grid-template-columns: 1.3fr 1fr; gap: 14px; font-size: 9.2pt; background: rgba(15,23,42,0.48); border-radius: 10px; padding: 12px 14px; }
  .cover-meta h4 { font-size: 8.2pt; text-transform: uppercase; letter-spacing: 0.06em; color: #5eead4; margin-bottom: 5px; }
  .cover-meta p { color: #f1f5f9; margin-bottom: 2.5px; text-align: left; }

  /* Clean Editorial Typography & Nested Lists */
  .sec-head { display: flex; align-items: baseline; gap: 10px; border-bottom: 1.5px solid #e2e8f0; padding-bottom: 5px; margin: 0 0 10px 0; page-break-after: avoid; }
  .sec-num { font-size: 11pt; font-weight: 800; color: #0d9488; font-family: "JetBrains Mono", monospace; }
  h2 { font-size: 13.6pt; font-weight: 800; color: #0f172a; letter-spacing: -0.01em; }
  h3 { font-size: 10.2pt; font-weight: 700; color: #0f172a; margin: 10px 0 5px 0; page-break-after: avoid; }
  p.lead { font-size: 9.4pt; color: #475569; margin-bottom: 9px; }
  code { font-family: "JetBrains Mono", monospace; font-size: 8.2pt; color: #0f766e; font-weight: 600; }

  ul.bullets { margin: 5px 0 10px 16px; }
  ul.bullets > li { margin-bottom: 5px; color: #1e293b; }
  ul.bullets ul { margin: 2px 0 4px 16px; list-style-type: circle; }
  ul.bullets ul li { margin-bottom: 2px; font-size: 8.9pt; color: #475569; }

  .strip-3 { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; margin: 8px 0 11px 0; page-break-inside: avoid; }
  .stat-card { background: #f8fafc; border: 1px solid #e2e8f0; border-top: 3px solid #cbd5e1; border-radius: 8px; padding: 9px 11px; }
  .stat-card.bad { border-top-color: #dc2626; }
  .stat-card.warn { border-top-color: #d97706; }
  .stat-card.good { border-top-color: #0d9488; background: #f0fdfa; border-color: #ccfbf1; }
  .stat-card .lbl { font-size: 7.8pt; font-weight: 700; text-transform: uppercase; letter-spacing: 0.04em; color: #64748b; }
  .stat-card .val { font-size: 14.5pt; font-weight: 800; color: #0f172a; margin: 2px 0; }
  .stat-card.bad .val { color: #dc2626; }
  .stat-card.warn .val { color: #b45309; }
  .stat-card.good .val { color: #0d9488; }
  .stat-card .desc { font-size: 8.1pt; color: #475569; line-height: 1.35; }

  .tou-bar { display: grid; grid-template-columns: repeat(3, 1fr); background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; overflow: hidden; margin: 8px 0; page-break-inside: avoid; }
  .tou-cell { padding: 8px 11px; border-right: 1px solid #e2e8f0; }
  .tou-cell:last-child { border-right: none; }
  .tou-cell .t-name { font-size: 7.8pt; font-weight: 700; color: #64748b; text-transform: uppercase; }
  .tou-cell .t-price { font-size: 11.5pt; font-weight: 800; color: #0f172a; margin: 1px 0; }
  .tou-cell .t-note { font-size: 7.9pt; color: #475569; }

  .eq-box { background: #f8fafc; border: 1px solid #e2e8f0; border-left: 3.5px solid #0d9488; padding: 8px 12px; margin: 8px 0 10px 0; border-radius: 0 8px 8px 0; font-family: "JetBrains Mono", monospace; font-size: 8.4pt; color: #0f172a; line-height: 1.58; }

  .pwm-bar { display: inline-block; height: 8px; background: #0d9488; border-radius: 4px; vertical-align: middle; margin-right: 8px; }
  .pwm-bar.pause { background: #dc2626; }

  table { width: 100%; border-collapse: collapse; margin: 6px 0 11px 0; font-size: 8.4pt; page-break-inside: avoid; }
  th { background: #0f172a; color: #ffffff; text-align: left; padding: 6px 8px; font-weight: 700; font-size: 8.1pt; }
  td { border-bottom: 1px solid #e2e8f0; padding: 5.5px 8px; vertical-align: top; }
  tr:nth-child(even) td { background: #f8fafc; }
  .pass { color: #0d9488; font-weight: 800; }

  .fig { margin: 8px 0 10px 0; text-align: center; page-break-inside: avoid; }
  .fig img { max-width: 100%; border: 1px solid #e2e8f0; border-radius: 8px; }
  .fig.compact img { max-height: 215px; width: auto; }
  .fig-cap { font-size: 8pt; color: #64748b; margin-top: 4px; font-style: italic; }
  .two-col { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; page-break-inside: avoid; }
  .page-break { page-break-before: always; }
"""
