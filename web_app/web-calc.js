// QuantiSheet on the web - Calculators (web stage W5). The desktop's own
// Calculators dialog (concrete, brick and block, roofing, rebar, beam,
// column, footing, metal studs, steel, earthwork, aggregate, drywall,
// paint) run in this browser through app/webapi.py: the same code, so the
// same numbers and wording. A takeoff group can fill the sizes, and Add
// to Estimate puts the quantities on this job's estimate.
(function () {
  "use strict";
  const JOB = "/job/job.pdf", NEXT = "/job/job-next.pdf";
  let box = null, busy = false;

  function css() {
    if (document.getElementById("qsCalcCss")) return;
    const s = document.createElement("style");
    s.id = "qsCalcCss";
    s.textContent =
      "#qsCalc{position:fixed;inset:0;z-index:200010;background:rgba(20,30,28,.55);display:flex;align-items:center;justify-content:center}" +
      "#qsCalc .box{background:#fff;border-radius:8px;width:min(620px,96vw);max-height:92vh;display:flex;flex-direction:column;" +
      "font:14px system-ui,sans-serif;color:#1d2b29}" +
      "#qsCalc .head{display:flex;align-items:center;gap:10px;padding:12px 14px 6px;flex-wrap:wrap}" +
      "#qsCalc .head b{font-size:17px}#qsCalc .head select{height:30px;font:600 14px system-ui,sans-serif;max-width:100%}" +
      "#qsCalc .res{margin:0 14px 8px;padding:10px 12px;background:#eef5f3;border-left:4px solid #0e6a60;border-radius:4px;line-height:1.5}" +
      "#qsCalc .msg{padding:0 14px 6px;color:#4d5f5c;font-size:13px;min-height:16px;white-space:pre-line}" +
      "#qsCalc .msg.note{color:#1d2b29;background:#fff6dd;border-left:4px solid #c08a00;margin:0 14px 8px;padding:8px 10px;border-radius:4px}" +
      "#qsCalc .ask{position:absolute;inset:0;background:rgba(255,255,255,.96);display:flex;align-items:center;justify-content:center;border-radius:8px}" +
      "#qsCalc .ask .q{width:min(460px,92%);display:flex;flex-direction:column;gap:8px}" +
      "#qsCalc .ask .q b{font-size:15px}#qsCalc .ask .q div{white-space:pre-line;font-size:13px;color:#1d2b29;max-height:40vh;overflow:auto}" +
      "#qsCalc .ask input,#qsCalc .ask select,#qsCalc .ask textarea{height:32px;font:14px system-ui,sans-serif}" +
      "#qsCalc .ask textarea{height:110px}#qsCalc .ask .b{display:flex;gap:8px;justify-content:flex-end}" +
      "#qsCalc .ask button{height:32px;padding:0 14px;border:1px solid #0e6a60;border-radius:4px;background:#fff;color:#0e6a60;font:600 13px system-ui,sans-serif}" +
      "#qsCalc .ask button.go{background:#0e6a60;color:#fff}" +
      "#qsCalc .ask.mail .q{max-height:90%;overflow:auto}#qsCalc .ask .lbl{display:flex;flex-direction:column;gap:4px;font-size:13px}" +
      "#qsCalc .ask .list{display:flex;flex-direction:column;gap:4px;max-height:40vh;overflow:auto}" +
      "#qsCalc .ask .inv{text-align:left;height:auto;min-height:40px;padding:6px 10px;border-color:#c9d6d3;color:#1d2b29;font-weight:400}" +
      "#qsCalc .ask .inv.on{border-color:#0e6a60;background:#e3f0ed;font-weight:600}" +
      "#qsCalc .rows table{border-collapse:collapse;font-size:13px}#qsCalc .rows td,#qsCalc .rows th{padding:2px 8px 2px 0;vertical-align:top}" +
      "#qsCalc .rows{overflow:auto;padding:0 14px 8px;display:grid;grid-auto-rows:max-content;align-content:start;min-height:0;grid-template-columns:minmax(110px,40%) 1fr;gap:6px 10px;align-items:center}" +
      // Dec 19: the Calculator card's keypad (quanticalc's Keypad works out each press)
      "#qsCalc .rows.pad{display:block}#qsCalc .pad .seg{display:inline-flex;gap:4px;margin:0 6px 8px 0}" +
      "#qsCalc .pad .seg button{height:30px;padding:0 12px;border:1px solid #0e6a60;border-radius:15px;background:#fff;color:#0e6a60;font:600 13px system-ui,sans-serif}" +
      "#qsCalc .pad .seg button.on{background:#0e6a60;color:#fff}" +
      "#qsCalc .pad .scr{background:#1b1c1f;color:#fff;border-radius:8px;padding:10px 14px;text-align:right;margin-bottom:8px}" +
      "#qsCalc .pad .scr input{width:100%;height:auto;border:0;background:transparent!important;box-shadow:none;color:#9a9da6;font:16px ui-monospace,monospace;text-align:right;outline:none}" +
      "#qsCalc .pad .scr .v{font:700 30px system-ui,sans-serif;min-height:36px;word-break:break-all}#qsCalc .pad .scr .v.err{font-size:15px;color:#f05252}#qsCalc .pad .scr .v.prev{color:#9a9da6}" +
      "#qsCalc .pad .keys{display:grid;gap:6px;margin-bottom:6px}#qsCalc .pad .keys.b{grid-template-columns:repeat(4,1fr)}#qsCalc .pad .keys.s,#qsCalc .pad .keys.f{grid-template-columns:repeat(5,1fr)}#qsCalc .pad .scr .ln{color:#5b6b68;font-size:13px;margin-top:2px}#qsCalc .pad .den{margin-left:8px;height:32px;border:1px solid #c9d6d3;border-radius:16px;font-weight:700}" +
      "#qsCalc .pad .keys button{height:46px;border:1px solid #c9d6d3;border-radius:8px;background:#fff;color:#1d2b29;font:600 18px system-ui,sans-serif}" +
      "#qsCalc .pad .keys.s button{height:38px;font-size:14px;background:#f5f6f8}#qsCalc .pad .keys button.op{background:#e2f1ee;color:#0e6a60;border-color:#0e6a60}" +
      "#qsCalc .pad .keys button.eq{background:#0e6a60;color:#fff;border-color:#0e6a60;font-weight:800}" +
      "#qsCalc .rows label{font-size:13px;color:#4d5f5c}#qsCalc .rows .full{grid-column:1/-1;font-size:12px;color:#6a7a77}" +
      "#qsCalc .rows input,#qsCalc .rows select{height:30px;font:14px system-ui,sans-serif;width:100%;box-sizing:border-box;min-width:0}" +
      "#qsCalc .rows textarea{min-height:110px;font:13px ui-monospace,monospace;width:100%;box-sizing:border-box}" +
      "#qsCalc .num{display:flex;align-items:center;gap:6px}#qsCalc .num span{font-size:12px;color:#6a7a77;white-space:nowrap}" +
      "#qsCalc .num input{width:120px;flex:none;text-align:right}" +
      "#qsCalc .rows button,#qsCalc .bar button{height:30px;padding:0 12px;border:1px solid #0e6a60;border-radius:4px;background:#fff;" +
      "color:#0e6a60;font:600 13px system-ui,sans-serif;cursor:pointer}" +
      "#qsCalc .bar{display:flex;flex-wrap:wrap;gap:6px;padding:10px 14px;border-top:1px solid #d5dedc}" +
      "#qsCalc .bar .go{background:#0e6a60;color:#fff}#qsCalc button:disabled{opacity:.5;cursor:default}" +
      "#qsCalc .tabs{display:flex;flex-wrap:wrap;gap:4px}#qsCalc .tabs button{height:28px;padding:0 10px;border:1px solid #c9d6d3;" +
      "border-radius:14px;background:#fff;color:#1d2b29;font:13px system-ui,sans-serif}" +
      "#qsCalc .tabs button.on{background:#0e6a60;border-color:#0e6a60;color:#fff}" +
      "#qsCalc .grp{font:700 13px system-ui,sans-serif;color:#0e6a60;border-bottom:1px solid #d5dedc;padding-top:6px}" +
      "#qsCalc .rows .out{font-size:14px;color:#1d2b29;padding:8px 10px;background:#eef5f3;border-left:4px solid #0e6a60;border-radius:4px;line-height:1.5}" +
      "#qsCalc .rows .chk{font-size:13px;color:#1d2b29;display:flex;align-items:center;gap:6px}" +
      "#qsCalc .rows .chk input{width:auto;height:auto}" +
      "#qsCalc .tbl{overflow-x:auto}#qsCalc .tbl table{border-collapse:collapse;width:100%;font-size:13px}" +
      "#qsCalc .tbl th,#qsCalc .tbl td{border-bottom:1px solid #e1e8e6;padding:4px 6px;text-align:left;white-space:nowrap}" +
      "#qsCalc .tbl tr.cur td{background:#e3f0ed}#qsCalc .tbl input{height:26px;min-width:70px}" +
      "#qsCalc[data-dialog] .box{width:min(1000px,96vw)}" +
      "#qsCalc .btns{display:flex;flex-wrap:wrap;gap:6px}" +
      // phones: the window is the screen; one column, labels above fields;
      // a table's rows are cards (each value with its heading); buttons and
      // fields finger-sized; the title and Close stay on screen
      "@media (max-width: 699px){" +
      "#qsCalc{align-items:stretch}" +
      "#qsCalc .box{width:100vw!important;max-width:100vw;height:100dvh;max-height:100dvh;border-radius:0}" +
      "#qsCalc .head{padding:10px 12px 4px}#qsCalc .msg{padding:0 12px 4px}" +
      "#qsCalc .rows{grid-template-columns:1fr;gap:4px;padding:0 12px 10px;flex:1 1 auto}" +
      "#qsCalc .rows > label{margin-top:6px}" +
      "#qsCalc .rows input,#qsCalc .rows select,#qsCalc .rows textarea,#qsCalc .rows button{min-height:44px;font-size:16px}" +
      "#qsCalc .num input{width:100%;flex:1}" +
      "#qsCalc .btns button{flex:1 1 calc(50% - 6px);min-height:44px;white-space:normal}" +
      "#qsCalc .bar{padding:8px 12px calc(8px + env(safe-area-inset-bottom))}#qsCalc .bar button{min-height:44px;flex:1}" +
      "#qsCalc .tbl{overflow:visible}" +
      "#qsCalc .tbl table,#qsCalc .tbl tbody,#qsCalc .tbl tr,#qsCalc .tbl td{display:block;width:auto}" +
      "#qsCalc .tbl tr:has(th){display:none}" +
      "#qsCalc .tbl tr{border:1px solid #d5dedc;border-radius:8px;margin:6px 0;padding:6px 10px;background:#fff}" +
      "#qsCalc .tbl tr.cur{border-color:#0e6a60;box-shadow:0 0 0 2px #0e6a6033}#qsCalc .tbl tr.cur td{background:none}" +
      "#qsCalc .tbl td{display:flex;gap:10px;align-items:center;border:none;padding:3px 0!important;white-space:normal;min-height:24px}" +
      "#qsCalc .tbl td::before{content:attr(data-h);flex:0 0 38%;color:#6a7a77;font-size:12px}" +
      "#qsCalc .tbl td[data-h='']::before{display:none}" +
      "#qsCalc .tbl td:empty{display:none}#qsCalc .tbl td input{flex:1;min-width:0}" +
      "#qsCalc .rows.svc{grid-template-columns:1fr 1fr}#qsCalc .rows.svc button{height:52px;white-space:normal}" +
      "}" +
      "#qsCalc .rows.svc{display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:8px}" +
      "#qsCalc .rows.svc button{height:40px;text-align:left}" +
      "#qsCalc .lst{max-height:220px;border:1px solid #d5dedc;border-radius:4px}" +
      "#qsCalc .lst div{padding:5px 8px;font-size:13px;cursor:pointer;border-bottom:1px solid #eef2f1}" +
      "#qsCalc .lst div.cur{background:#e3f0ed;font-weight:600}#qsCalc .tbl tr[data-i]{cursor:pointer}" +
      // finger-sized cells and buttons on a phone
      "@media (pointer: coarse), (max-width: 699px){#qsCalc .tbl input{height:44px;font-size:16px;min-width:84px}" +
      "#qsCalc .tbl td{padding:6px 6px}#qsCalc .lst div{padding:11px 10px}" +
      "#qsCalc .rows button,#qsCalc .bar button,#qsCalc .rows input,#qsCalc .rows select{min-height:44px}" +
      // a touch screen of any width (an iPad too): 16 px text in fields, so
      // it reads at arm's length and iOS doesn't zoom in on a tap
      "#qsCalc .rows input,#qsCalc .rows select,#qsCalc .rows textarea{font-size:16px}" +
      // the email panel and other questions: the same finger sizes, 16 px
      // text (iOS doesn't zoom in)
      "#qsCalc .ask input,#qsCalc .ask select,#qsCalc .ask button,#qsCalc .ask .inv{min-height:44px;font-size:16px}" +
      "#qsCalc .rows.svc button{min-height:52px;height:auto}}";
    document.head.appendChild(s);
    // Dec 18: the card home, Back, quick switches, Imperial /
    // Metric, big Copy and Add to Estimate - QuantiSheet's own colors
    const h = document.createElement("style");
    h.id = "qsCalcHomeCss";
    // Dec 18: QuantiSheet's own colour tokens (app/theme.py LIGHT and
    // DARK, the quantisheet.com teal), light or dark with the device;
    // thin line icons coloured by the theme - the desktop window's look
    h.textContent =
      "#qsCalc:not([data-dialog]){--q-bg:#f3f4f6;--q-card:#ffffff;--q-card2:#f5f6f8;--q-raised:#eceef2;--q-line:#e5e7eb;--q-line2:#d1d5db;--q-ink:#16181d;--q-sub:#5f6470;--q-faint:#9aa0ab;--q-acc:#0e6a60;--q-acc2:#0b5a51;--q-acct:#0e6a60;--q-soft:#e2f1ee;--q-on:#ffffff;--q-shadow:rgba(16,24,40,.06)}" +
      "@media (prefers-color-scheme: dark){#qsCalc:not([data-dialog]){--q-bg:#1b1c1f;--q-card:#232428;--q-card2:#2b2d32;--q-raised:#33353b;--q-line:#3a3c43;--q-line2:#4a4d55;--q-ink:#e8e9ec;--q-sub:#9a9da6;--q-faint:#6b6e77;--q-acc:#0e6a60;--q-acc2:#1f746b;--q-acct:#3dbba9;--q-soft:#173430;--q-on:#ffffff;--q-shadow:rgba(0,0,0,.35);color-scheme:dark}}" +
      "#qsCalc:not([data-dialog]) .box,#qsCalc:not([data-dialog]) .head,#qsCalc:not([data-dialog]) .bar{background:var(--q-bg);color:var(--q-ink)}" +
      "#qsCalc:not([data-dialog]) .box{border-radius:14px}" +
      "#qsCalc:not([data-dialog]) .head b{color:var(--q-ink)}" +
      "#qsCalc:not([data-dialog]) .msg{color:var(--q-sub)}" +
      "#qsCalc:not([data-dialog]) .rows label,#qsCalc:not([data-dialog]) .grp{color:var(--q-sub)}#qsCalc:not([data-dialog]) .grp{border-bottom-color:var(--q-line)}" +
      "#qsCalc:not([data-dialog]) .rows .full,#qsCalc:not([data-dialog]) .num span{color:var(--q-faint)}" +
      "#qsCalc:not([data-dialog]) .rows input,#qsCalc:not([data-dialog]) .rows select,#qsCalc:not([data-dialog]) .rows textarea,#qsCalc:not([data-dialog]) .head select{background:var(--q-card);color:var(--q-ink);border:1px solid var(--q-line2);border-radius:8px;padding:0 10px;outline:none}" +
      "#qsCalc:not([data-dialog]) .rows input:focus,#qsCalc:not([data-dialog]) .rows select:focus,#qsCalc:not([data-dialog]) .head select:focus{border-color:var(--q-acct);box-shadow:0 0 0 3px color-mix(in srgb,var(--q-acct) 22%,transparent)}" +
      "#qsCalc:not([data-dialog]) .head select{height:36px}" +
      "#qsCalc:not([data-dialog]) .bar{border-top:1px solid var(--q-line)}" +
      "#qsCalc:not([data-dialog]) .rows button{background:var(--q-card);color:var(--q-ink);border:1px solid var(--q-line2);border-radius:8px}" +
      "#qsCalc .head .back{height:36px;padding:0 16px;border:1px solid var(--q-line2);border-radius:18px;background:var(--q-card);color:var(--q-ink);font:600 13px system-ui,sans-serif;cursor:pointer}" +
      "#qsCalc .head .back:hover{border-color:var(--q-acct)}" +
      "#qsCalc .head .units{display:inline-flex;border:1px solid var(--q-line2);border-radius:18px;overflow:hidden;margin-left:auto;background:var(--q-card);padding:2px;gap:2px}" +
      "#qsCalc .head .units button{height:30px;padding:0 14px;border:none;border-radius:15px;background:transparent;color:var(--q-sub);font:600 13px system-ui,sans-serif;cursor:pointer}" +
      "#qsCalc .head .units button.on{background:var(--q-soft);color:var(--q-acct)}" +
      "#qsCalc .chips{display:flex;flex-wrap:wrap;gap:6px;padding:0 14px 8px}" +
      "#qsCalc .chips button{height:34px;padding:0 14px;border:1px solid var(--q-line2);border-radius:17px;background:var(--q-card);color:var(--q-ink);font:13px system-ui,sans-serif;cursor:pointer}" +
      "#qsCalc .chips button:hover{border-color:var(--q-acct)}" +
      "#qsCalc .chips button.on{background:var(--q-soft);border-color:var(--q-acct);color:var(--q-acct);font-weight:600}" +
      "#qsCalc .home{overflow:auto;padding:4px 18px 18px;background:var(--q-bg);flex:1 1 auto;min-height:0}" +
      "#qsCalc .home .hello{color:var(--q-sub);font-size:13px;margin:2px 0 12px}" +
      "#qsCalc .home input.find{width:100%;box-sizing:border-box;height:44px;border:1px solid var(--q-line2);border-radius:12px;padding:0 16px;font:15px system-ui,sans-serif;margin-bottom:14px;background:var(--q-card);color:var(--q-ink);outline:none}" +
      "#qsCalc .home input.find:focus{border-color:var(--q-acct);box-shadow:0 0 0 4px color-mix(in srgb,var(--q-acct) 22%,transparent)}" +
      "#qsCalc .home .grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:12px}" +
      "#qsCalc .home .card{display:flex;align-items:center;gap:14px;min-height:80px;padding:12px 16px 12px 14px;background:var(--q-card);border:1px solid var(--q-line);border-radius:14px;box-shadow:0 1px 2px var(--q-shadow);cursor:pointer;text-align:left;font:14px system-ui,sans-serif;color:var(--q-ink);width:100%;transition:border-color .15s,box-shadow .2s,transform .2s}" +
      "#qsCalc .home .card:hover,#qsCalc .home .card:focus-visible{border-color:var(--q-acct);outline:none;box-shadow:0 10px 30px var(--q-shadow);transform:translateY(-2px)}" +
      "#qsCalc .home .card .ic{flex:none;width:48px;height:48px;border-radius:12px;background:var(--q-soft);color:var(--q-acct);display:flex;align-items:center;justify-content:center}" +
      "#qsCalc .home .card .ic svg{width:24px;height:24px}" +
      "#qsCalc .home .card .tx{flex:1;min-width:0}" +
      "#qsCalc .home .card b{display:block;font-size:16px;font-weight:600;margin-bottom:3px}#qsCalc .home .card span.sub{color:var(--q-sub);font-size:13px}" +
      "#qsCalc .home .card .go{flex:none;color:var(--q-faint);font-size:22px;line-height:1}" +
      "#qsCalc .home .none{color:var(--q-sub);padding:16px 4px}" +
      "#qsCalc[data-page=home] .res,#qsCalc[data-page=home] .rows,#qsCalc[data-page=home] .chips,#qsCalc[data-page=home] [data-x=copy],#qsCalc[data-page=home] [data-x=add],#qsCalc[data-page=home] .head select,#qsCalc[data-page=home] .head .back{display:none!important}" +
      "#qsCalc[data-page=calc] .home{display:none}" +
      "#qsCalc:not([data-dialog]) .res{background:var(--q-card);color:var(--q-ink);border:1px solid var(--q-line);border-left:3px solid var(--q-acct);border-radius:12px;padding:12px 14px}" +
      "#qsCalc .res table{border-collapse:collapse;margin-top:4px}#qsCalc .res td{padding:2px 8px 2px 0;vertical-align:top}" +
      // Dec 28 (QuantiCalc 0.6): "How it's worked out" steps, a calculator's
      // drawing (Stairs) and the disclaimer under every answer
      "#qsCalc .res ol{margin:2px 0 0;padding-left:22px}#qsCalc .res li{margin:1px 0}" +
      "#qsCalc .drawing{flex:none;margin:0 14px 8px;color:var(--q-ink,#1d2b29)}#qsCalc .drawing svg{display:block;max-width:100%;max-height:340px;height:auto;margin:0 auto}" +
      "#qsCalc .disc{margin:0 14px 8px;font-size:12px;line-height:1.45;color:var(--q-sub,#4d5f5c)}" +
      "#qsCalc .disc button{border:0;background:none;padding:0;font:inherit;color:var(--q-acct,#0e6a60);text-decoration:underline;cursor:pointer}" +
      "#qsCalc .ask .q .terms p{margin:0 0 8px;white-space:normal}" +
      "#qsCalc[data-page=home] .drawing,#qsCalc[data-page=home] .disc{display:none}" +
      // a long answer (Stairs' code check, the steps) and a drawing no longer
      // squeeze the inputs off a phone: the whole calculator scrolls, with
      // the top line and the buttons kept in place (Dec 28)
      "#qsCalc[data-page=calc]:not([data-dialog]) .box{overflow-y:auto;-webkit-overflow-scrolling:touch}" +
      "#qsCalc[data-page=calc]:not([data-dialog]) .box>*{flex:none}" +
      "#qsCalc[data-page=calc]:not([data-dialog]) .rows{overflow:visible}" +
      "#qsCalc[data-page=calc]:not([data-dialog]) .head{position:sticky;top:0;z-index:3}" +
      "#qsCalc[data-page=calc]:not([data-dialog]) .bar{position:sticky;bottom:0;z-index:3;margin-top:auto}" +
      "#qsCalc[data-page=calc]:not([data-dialog]) .ask{position:fixed;z-index:4}" +
      "#qsCalc .bar [data-x=copy],#qsCalc .bar [data-x=add]{min-height:44px;padding:0 20px;font-size:15px;font-weight:600;border-radius:10px}" +
      "#qsCalc .bar [data-x=copy]{background:var(--q-card);color:var(--q-ink);border:1px solid var(--q-line2)}" +
      "#qsCalc .bar [data-x=copy]:hover{border-color:var(--q-acct)}" +
      "#qsCalc .bar [data-x=add]{background:var(--q-acc);color:var(--q-on);border:1px solid var(--q-acc)}" +
      "#qsCalc .bar [data-x=add]:hover:not(:disabled){background:var(--q-acc2);border-color:var(--q-acc2)}" +
      "#qsCalc:not([data-dialog]) .bar [data-x=close]{background:var(--q-card);color:var(--q-ink);border:1px solid var(--q-line2);border-radius:10px}" +
      "#qsCalc .bar .why{flex-basis:100%;font-size:12px;color:var(--q-sub)}" +
      "#qsCalc:not([data-dialog]) .rows .out,#qsCalc:not([data-dialog]) .rows .chk{background:var(--q-card);color:var(--q-ink)}#qsCalc:not([data-dialog]) .rows .out{border-left-color:var(--q-acct);border-radius:10px}" +
      "#qsCalc:not([data-dialog]) .tbl th,#qsCalc:not([data-dialog]) .tbl td{border-bottom-color:var(--q-line)}#qsCalc:not([data-dialog]) .tbl tr.cur td,#qsCalc:not([data-dialog]) .lst div.cur{background:var(--q-soft)}" +
      "#qsCalc:not([data-dialog]) .ask{background:color-mix(in srgb,var(--q-bg) 96%,transparent)}#qsCalc:not([data-dialog]) .ask .q div{color:var(--q-ink)}" +
      // a phone: one column of the same cards
      "@media (max-width: 699px){#qsCalc .home .grid{grid-template-columns:1fr}" +
      "#qsCalc .head .back,#qsCalc .head .units button,#qsCalc .chips button{min-height:44px}" +
      "#qsCalc .head .units{border-radius:24px}#qsCalc .head .units button{border-radius:20px}" +
      "#qsCalc .head select{flex:1 1 100%;min-height:44px;font-size:16px}" +
      "#qsCalc:not([data-dialog]) .box{border-radius:0}}" +
      "@media (pointer: coarse){#qsCalc .head .back,#qsCalc .head .units button,#qsCalc .chips button{min-height:44px}}" +
      // iPhone zooms in on any text box or list under 16px and stays zoomed
      // (Dec 20: Concrete "blew up" in QuantiCalc): the search box and the
      // switch-calculator list too, on a phone, an iPad or a narrow window
      "@media (pointer: coarse), (max-width: 699px){#qsCalc .home input.find,#qsCalc .head select,#qsCalc input,#qsCalc select,#qsCalc textarea{font-size:16px}}";
    document.head.appendChild(h);
  }

  // the desktop's result text is a little HTML: bold, italics, line
  // breaks and an OK / OVER color - only those are kept
  // The desktop's labels hold a little rich text (Qt's): bold, tables,
  // small print, colors, &nbsp;. It's parsed (DOMParser runs nothing) and
  // rebuilt from a short list of tags and style properties; everything
  // else - scripts, images, links, event handlers - is dropped. Plain text
  // keeps its line breaks, as a Qt label shows it.
  const TAGS = new Set(["B", "I", "U", "EM", "STRONG", "BR", "P", "DIV", "SPAN", "SMALL", "BIG", "SUB", "SUP",
    "TABLE", "THEAD", "TBODY", "TR", "TD", "TH", "UL", "OL", "LI", "H1", "H2", "H3", "H4", "HR", "FONT", "CODE", "PRE"]);
  const DROP = new Set(["SCRIPT", "STYLE", "IFRAME", "OBJECT", "EMBED", "IMG", "SVG", "MATH", "LINK", "META",
    "VIDEO", "AUDIO", "FORM", "INPUT", "BUTTON", "TEXTAREA", "SELECT", "TEMPLATE", "NOSCRIPT"]);
  const STYLE_OK = ["color", "background-color", "text-align", "font-weight", "font-style", "font-size",
    "white-space", "padding-left", "padding-right", "margin-left", "vertical-align"];
  const SAFE_VAL = /^[#\w\s.,%()-]{1,40}$/;

  function copyNode(src, dst) {
    for (const n of Array.from(src.childNodes)) {
      if (n.nodeType === 3) { dst.appendChild(document.createTextNode(n.nodeValue)); continue; }
      if (n.nodeType !== 1 || DROP.has(n.tagName)) continue;
      if (!TAGS.has(n.tagName)) { copyNode(n, dst); continue; }
      const el = document.createElement(n.tagName === "FONT" ? "span" : n.tagName.toLowerCase());
      const al = (n.getAttribute("align") || "").toLowerCase();
      if (/^(left|right|center)$/.test(al)) el.style.textAlign = al;
      for (const k of ["colspan", "rowspan"]) {
        const v = n.getAttribute(k);
        if (v && /^\d{1,2}$/.test(v)) el.setAttribute(k, v);
      }
      const fc = n.tagName === "FONT" && n.getAttribute("color");
      if (fc && SAFE_VAL.test(fc) && !/url|expression/i.test(fc)) el.style.color = fc;
      for (const prop of STYLE_OK) {
        const v = n.style && n.style.getPropertyValue(prop);
        if (v && SAFE_VAL.test(v) && !/url|expression/i.test(v)) el.style.setProperty(prop, v);
      }
      copyNode(n, el);
      dst.appendChild(el);
    }
  }

  function safeHtml(h) {
    const text = String(h || "");
    const out = document.createElement("div");
    if (!/<[a-zA-Z!\/][^>]*>/.test(text) && !/&[a-zA-Z#]\w*;/.test(text)) {
      // runs of spaces stay as the desktop spaces them ("Executed $0.00
      //   Pending..." ran together on the web, chief's buyer test Dec 16)
      text.split("\n").forEach((line, i) => { if (i) out.appendChild(document.createElement("br"));
        if (/[ \t]{2,}|\t/.test(line)) {
          const sp = document.createElement("span");
          sp.style.whiteSpace = "pre-wrap";
          sp.textContent = line;
          out.appendChild(sp);
        } else out.appendChild(document.createTextNode(line)); });
      return out.innerHTML;
    }
    const doc = new DOMParser().parseFromString("<body>" + text, "text/html");
    copyNode(doc.body, out);
    return out.innerHTML;
  }

  // Dec 28: a calculator's own drawing (Stairs, quanticalc 0.6 state "svg").
  // It is parsed as an image (DOMParser runs nothing) and only drawing
  // elements and their geometry and paint attributes are kept: no scripts,
  // links, images, styles, event handlers or url() references.
  const SVG_OK = new Set(["svg", "g", "path", "line", "rect", "polyline", "polygon", "circle", "ellipse", "text", "tspan", "title"]);
  const SVG_ATTR = /^(viewBox|width|height|x|y|x1|y1|x2|y2|cx|cy|r|rx|ry|d|dx|dy|points|fill|fill-opacity|stroke|stroke-width|stroke-dasharray|stroke-linecap|stroke-linejoin|opacity|font-size|font-family|font-weight|text-anchor|dominant-baseline|transform|role|aria-label|xmlns)$/;
  function safeSvg(svg) {
    const out = [];
    for (const part of String(svg || "").split("</svg>").filter((p) => p.trim())) {
      const doc = new DOMParser().parseFromString(part + "</svg>", "image/svg+xml");
      const root = doc.documentElement;
      if (!root || root.nodeName !== "svg") continue;
      const clean = (n) => {
        for (const a of Array.from(n.attributes)) {
          if (!SVG_ATTR.test(a.name) || /url|javascript|data:|expression/i.test(a.value)) n.removeAttribute(a.name);
        }
        for (const c of Array.from(n.children)) {
          if (!SVG_OK.has(c.nodeName)) { c.remove(); continue; }
          clean(c);
        }
      };
      clean(root);
      out.push(document.importNode(root, true));
    }
    return out;
  }
  function drawSvg(svg) {
    const d = box && box.querySelector(".drawing");
    if (!d) return;
    d.textContent = "";
    const parts = safeSvg(svg);
    parts.forEach((el) => d.appendChild(el));
    d.hidden = !parts.length;
  }

  // Dec 28: the disclaimer (quanticalc engine/disclaimer.py, via
  // app/webapi.py calc_disclaimer): one wording with the desktop
  let terms = null;
  function loadTerms() {
    if (!terms) terms = window.QSPy.call("calc_disclaimer", {}).catch(() => null);
    return terms;
  }
  async function drawDisc() {
    const t = await loadTerms();
    const p = box && box.querySelector(".disc");
    if (!p || !t) return;
    p.textContent = t.short + " ";
    const b = document.createElement("button");
    b.type = "button"; b.textContent = "Disclaimer";
    b.addEventListener("click", showTerms);
    p.appendChild(b);
  }
  async function showTerms() {
    const t = await loadTerms();
    if (!t || !box) return;
    const panel = document.createElement("div");
    panel.className = "ask";
    const wrap = document.createElement("div");
    wrap.className = "q";
    const h = document.createElement("b");
    h.textContent = t.title;
    const body = document.createElement("div");
    body.className = "terms";
    t.full.forEach((para, i) => {
      const el = document.createElement("p");
      if (i === t.full.length - 1) { const s = document.createElement("strong"); s.textContent = para; el.appendChild(s); }
      else el.textContent = para;
      body.appendChild(el);
    });
    const bar = document.createElement("div");
    bar.className = "b";
    const ok = document.createElement("button");
    ok.type = "button"; ok.textContent = "OK";
    ok.addEventListener("click", () => panel.remove());
    bar.appendChild(ok);
    wrap.append(h, body, bar);
    panel.appendChild(wrap);
    box.querySelector(".box").appendChild(panel);
    ok.focus();
  }

  function say(t, note) {
    const m = box && box.querySelector(".msg");
    if (m) { m.textContent = t || ""; m.classList.toggle("note", !!(note && t)); }
  }

  // a question the dialog asked (a name, yes or no...), in the window
  function askPerson(q) {
    return new Promise((resolve) => {
      const panel = document.createElement("div");
      panel.className = "ask";
      const wrap = document.createElement("div");
      wrap.className = "q";
      const t = document.createElement("b");
      t.textContent = q.title || "QuantiSheet";
      const lab = document.createElement("div");
      lab.textContent = q.label || "";
      wrap.append(t, lab);
      let inp = null;
      if (q.kind === "text" || q.kind === "number") {
        inp = document.createElement("input");
        if (q.kind === "number") { inp.type = "number"; inp.step = q.decimals ? String(Math.pow(10, -q.decimals)) : "1"; }
        inp.value = q.value === undefined || q.value === null ? "" : String(q.value);
      } else if (q.kind === "textarea") {
        inp = document.createElement("textarea"); inp.value = q.value || "";
      } else if (q.kind === "file") {
        inp = document.createElement("input");
        inp.type = "file";
        const exts = (String(q.filter || "").match(/\*\.[A-Za-z0-9]+/g) || []).map((x) => x.slice(1));
        if (exts.length) inp.accept = exts.join(",");
      } else if (q.kind === "item") {
        inp = document.createElement("select");
        (q.options || []).forEach((o, i) => inp.add(new Option(o, String(i))));
        inp.value = String(q.value || 0);
      }
      if (inp) wrap.appendChild(inp);
      const bar = document.createElement("div");
      bar.className = "b";
      const yes = document.createElement("button"); yes.type = "button"; yes.className = "go";
      const no = document.createElement("button"); no.type = "button";
      yes.textContent = q.kind === "yesno" ? "Yes" : "OK";
      no.textContent = q.kind === "yesno" ? "No" : "Cancel";
      bar.append(no, yes);
      wrap.appendChild(bar);
      panel.appendChild(wrap);
      box.querySelector(".box").style.position = "relative";
      box.querySelector(".box").appendChild(panel);
      const done = (v) => { panel.remove(); resolve(v); };
      yes.addEventListener("click", () => q.kind === "file" ? (inp.files && inp.files[0]
        ? done({ file: inp.files[0] }) : null) : done(q.kind === "yesno" ? true :
        q.kind === "item" ? Number(inp.value) : q.kind === "number" ? Number(inp.value) : inp.value));
      no.addEventListener("click", () => done(q.kind === "yesno" ? false : null));
      if (inp) { inp.focus(); inp.addEventListener("keydown", (e) => { if (e.key === "Enter" && q.kind !== "textarea") yes.click(); }); }
    });
  }

  // one engine call at a time, in the order they were asked for: a tap
  // made while the last one is still working waits its turn (it used to be
  // dropped, so a quick second tap seemed to do nothing)
  let queue = Promise.resolve();
  function run(fn) {
    const job = queue.then(async () => {
      busy = true;
      try { return await fn(); }
      catch (e) { console.error("calculators:", e, e && e.trace); say("That didn't work: " + (e && e.message)); return null; }
      finally { busy = false; }
    });
    queue = job.catch(() => null);
    return job;
  }

  function draw(st) {
    const sel = box.querySelector(".head select");
    if (sel.dataset.n !== String(st.tabs.length)) {
      sel.innerHTML = "";
      st.tabs.forEach((t, i) => sel.add(new Option(t, String(i))));
      // Dec 15: the calculators that are their own windows (the desktop's
      // More Calculators); Sheathing and Traced Grades need a PDF open
      const g = document.createElement("optgroup");
      g.label = "More calculators";
      for (const [v, t] of MORE) g.appendChild(new Option(t, v));
      sel.appendChild(g);
      sel.dataset.n = String(st.tabs.length);
    }
    sel.value = String(st.tab);
    box.dataset.page = st.page === "home" ? "home" : "calc";
    box.querySelectorAll(".head .units button").forEach((b) => b.classList.toggle("on", b.dataset.u === st.units));
    if (st.page === "home") { drawHome(st); return; }
    box.querySelector(".res").innerHTML = safeHtml(st.result);
    drawSvg(st.svg);
    box.dataset.text = st.text || "";
    const add = box.querySelector("[data-x=add]");
    add.disabled = !st.can_add || !hasJob;
    const why = box.querySelector(".bar .why");
    why.textContent = !st.can_add ? (st.tab === CONVERTER ? "" : "Add to Estimate puts these on the open job's estimate - this one is a check, so Copy Results.")
      : hasJob ? "" : "Open a job's PDF to add these to its estimate. Copy Results works without one.";
    const chips = box.querySelector(".chips");
    chips.innerHTML = "";
    for (const i of st.chips || []) {
      const b = document.createElement("button");
      b.type = "button"; b.textContent = st.tabs[i];
      if (i === st.tab) b.className = "on";
      b.addEventListener("click", () => goTab(i));
      chips.appendChild(b);
    }
    const rowsBox = box.querySelector(".rows");
    if (st.tabs[st.tab] === "Calculator") { drawPad(rowsBox); return; }
    rowsBox.classList.remove("pad");
    box.querySelector(".res").style.display = "";
    drawRows(rowsBox, st.rows, set);
  }

  // ---- Dec 19: the Calculator card - a regular and a scientific
  // calculator. The keys are drawn here; every press goes to the shared
  // engine's Keypad (quanticalc/engine/keypad.py), as on the desktop.
  let padMode = "basic";
  try { padMode = localStorage.getItem("qsPadMode") || "basic"; } catch (e) { /* private mode */ }
  function drawPad(rowsBox) {
    rowsBox.classList.add("pad");
    const res = box.querySelector(".res");
    res.innerHTML = ""; res.style.display = "none";
    drawSvg("");
    box.querySelector(".bar .why").textContent = "";
    padOpen(rowsBox);
  }
  function padKeys(div, rows, labels, cls) {
    div.className = "keys " + cls;
    for (const row of rows) for (const k of row) {
      const b = document.createElement("button");
      b.type = "button"; b.textContent = labels[k] || k;
      if (k === "=") b.className = "eq"; else if ("÷×−+".includes(k) && k.length === 1) b.className = "op";
      b.addEventListener("click", () => padPress(k));
      div.appendChild(b);
    }
  }
  function padState(rowsBox, p) {
    if (!rowsBox.querySelector(".scr")) {
      rowsBox.innerHTML = "";
      const bar = document.createElement("div");
      const seg = document.createElement("span"); seg.className = "seg";
      for (const [m, t] of [["basic", "Basic"], ["sci", "Scientific"], ["ftin", "Feet-Inch"]]) {
        const b = document.createElement("button"); b.type = "button"; b.textContent = t; b.dataset.mode = m;
        b.addEventListener("click", () => { padMode = m; try { localStorage.setItem("qsPadMode", m); } catch (e) { /* private */ } padOpen(rowsBox); });
        seg.appendChild(b);
      }
      const ang = document.createElement("span"); ang.className = "seg ang";
      for (const a of ["deg", "rad"]) {
        const b = document.createElement("button"); b.type = "button"; b.textContent = a === "deg" ? "Deg" : "Rad"; b.dataset.k = a;
        b.addEventListener("click", () => padPress(a));
        ang.appendChild(b);
      }
      // Feet-Inch answers round to this fraction of an inch
      const den = document.createElement("select"); den.className = "den"; den.setAttribute("aria-label", "Round to");
      for (const d of [2, 4, 8, 16, 32, 64]) { const o = document.createElement("option"); o.value = "1/" + d; o.textContent = "1/" + d + "\u2033"; den.appendChild(o); }
      den.value = "1/16";
      den.addEventListener("change", () => padPress(den.value));
      bar.append(seg, ang, den);
      const scr = document.createElement("div"); scr.className = "scr";
      const inp = document.createElement("input"); inp.setAttribute("aria-label", "Expression"); inp.placeholder = "0";
      inp.addEventListener("input", () => run(async () => { const q = await window.QSPy.call(padFn("set"), { expr: inp.value }); padShow(rowsBox, q); return q; }));
      inp.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); padPress("="); } });
      const v = document.createElement("div"); v.className = "v";
      const lines = document.createElement("div"); lines.className = "ln";
      scr.append(inp, v, lines);
      const sci = document.createElement("div"); padKeys(sci, p.sci || [], p.labels || {}, "s");
      const basic = document.createElement("div"); padKeys(basic, p.basic || [], p.labels || {}, "b");
      const ft = document.createElement("div"); ft.className = "keys f";
      rowsBox.append(bar, scr, sci, basic, ft);
    }
    if (p.ftin && !rowsBox.querySelector(".keys.f button")) padKeys(rowsBox.querySelector(".keys.f"), p.ftin, p.ftlabels, "f");
    if (p.basic && !rowsBox.querySelector(".keys.b button")) {
      padKeys(rowsBox.querySelector(".keys.s"), p.sci, p.labels, "s");
      padKeys(rowsBox.querySelector(".keys.b"), p.basic, p.labels, "b");
    }
    padShow(rowsBox, p);
  }
  const padFn = (n) => (padMode === "ftin" ? "calc_ftin_" : "calc_keypad_") + n;
  function padOpen(rowsBox) {
    run(async () => { const p = await window.QSPy.call(padFn("open"), {}); padState(rowsBox, p); return p; });
  }
  let lastPad = null;
  function padShow(rowsBox, p) {
    lastPad = p;
    rowsBox.querySelectorAll(".seg [data-mode]").forEach((b) => b.classList.toggle("on", b.dataset.mode === padMode));
    rowsBox.querySelectorAll(".seg [data-k]").forEach((b) => b.classList.toggle("on", b.dataset.k === p.angle));
    const ft = padMode === "ftin";
    rowsBox.querySelector(".ang").style.display = padMode === "sci" ? "" : "none";
    rowsBox.querySelector(".keys.s").style.display = padMode === "sci" ? "" : "none";
    rowsBox.querySelector(".keys.b").style.display = ft ? "none" : "";
    rowsBox.querySelector(".keys.f").style.display = ft ? "" : "none";
    const den = rowsBox.querySelector(".den");
    den.style.display = ft ? "" : "none";
    if (ft && p.denom) den.value = "1/" + p.denom;
    rowsBox.querySelector(".scr input").placeholder = ft ? "12\u2032 6-3/8\u2033" : "0";
    rowsBox.querySelector(".scr .ln").textContent = (ft && !p.error && p.lines) ? p.lines.join("  \u00b7  ") : "";
    const inp = rowsBox.querySelector(".scr input");
    if (document.activeElement !== inp || p.pressed) inp.value = p.expr === "0" ? "" : p.expr;
    const v = rowsBox.querySelector(".scr .v");
    v.className = "v";
    if (p.error) {
      if (p.pressed === "=") { v.textContent = p.error; v.classList.add("err"); } else { v.textContent = "…"; v.classList.add("prev"); }
    } else {
      v.textContent = p.value;
      if (!p.done && p.expr !== "0") v.classList.add("prev");
    }
    box.dataset.text = p.text || "";
  }
  function padPress(k) {
    const rowsBox = box.querySelector(".rows");
    return run(async () => { const p = await window.QSPy.call(padFn("press"), { key: k }); padShow(rowsBox, p); return p; });
  }

  const CONVERTER = 19;
  let hasJob = false, lastState = null;

  function goTab(i) {
    return run(async () => { const st = await window.QSPy.call("calc_tab", { tab: Number(i) }); draw(st); say(""); return st; });
  }

  // the card home: a search box and one card per kind of work
  // (app/calchome.py, the desktop's own list)
  function drawHome(st, more) {
    lastState = st;
    const home = box.querySelector(".home");
    const q = home.querySelector("input.find");
    const grid = home.querySelector(".grid");
    const moreCard = (st.cards || []).find((c) => c.key === "more");
    const moreSvg = moreCard ? moreCard.svg : "";
    const words = (q.value || "").toLowerCase().split(/\s+/).filter(Boolean);
    const list = more ? MORE.map(([v, t]) => ({ key: v, title: t.replace(/….*$/, ""),
      subtitle: /PDF/.test(t) ? "Needs a PDF open" : "Days, workdays, time", more: v }))
      .concat([{ key: "back", title: "All calculators", subtitle: "Back to the cards", back: true }])
      : st.cards.filter((c) => words.every((w) => (c.title + " " + c.subtitle + " " + c.words).toLowerCase().includes(w)));
    grid.innerHTML = "";
    for (const c of list) {
      const b = document.createElement("button");
      b.type = "button"; b.className = "card"; b.dataset.key = c.key;
      b.setAttribute("aria-label", c.title + ": " + c.subtitle);
      const ic = document.createElement("span"); ic.className = "ic";
      // the line icon (app/calchome.py's own SVG, parsed as an image, no script)
      const art = c.svg || moreSvg;
      if (art) {
        const doc = new DOMParser().parseFromString(art, "image/svg+xml");
        if (doc.documentElement && doc.documentElement.nodeName === "svg") ic.appendChild(document.importNode(doc.documentElement, true));
      }
      const t = document.createElement("span"); t.className = "tx";
      const tb = document.createElement("b"); tb.textContent = c.title;
      const sub = document.createElement("span"); sub.className = "sub"; sub.textContent = c.subtitle;
      t.append(tb, sub);
      const go = document.createElement("span"); go.className = "go"; go.textContent = "\u203A";
      b.append(ic, t, go);
      b.addEventListener("click", () => {
        if (c.back) return drawHome(st);
        if (c.more) return pickMore(c.more);
        if (c.tab === null || c.tab === undefined) return drawHome(st, true);
        return goTab(c.tab);
      });
      grid.appendChild(b);
    }
    if (!list.length) {
      const n = document.createElement("div"); n.className = "none";
      n.textContent = "No calculator matches - try tile, stucco, rebar or convert.";
      grid.appendChild(n);
    }
  }

  function pickMore(v) {
    const name = v.slice(2);
    if (name === "grades")
      return window.QSPy.ensure(["numpy"]).then(() => openDialog("grades")).catch((err) => console.error("grades:", err));
    return openDialog(name);
  }

  function savedUnits() {
    try { return localStorage.getItem("qsCalcUnits") === "metric" ? "metric" : "imperial"; } catch (e) { return "imperial"; }
  }

  function setUnits(u) {
    try { localStorage.setItem("qsCalcUnits", u); } catch (e) { /* private mode */ }
    return run(async () => { const st = await window.QSPy.call("calc_units", { units: u }); draw(st); return st; });
  }

  // a desktop form's rows (app/webqt.py form()) drawn as page fields;
  // set(id, value) is told of each change
  function drawRows(rows, list, set) {
    const focus = document.activeElement && document.activeElement.dataset.id;
    rows.innerHTML = "";
    const full = (el) => { el.classList.add("full"); rows.appendChild(el); };
    for (const r of list) {
      if (r.kind === "label" || r.kind === "note") {
        const d = document.createElement("div");
        d.className = r.kind === "label" && /<b>/.test(r.text || "") ? "out" : "";
        // (a desktop form label carries its own colon: "Contract sum:")
        d.innerHTML = safeHtml((r.label ? r.label.replace(/:\s*$/, "") + ": " : "") + (r.text || ""));
        full(d);
        continue;
      }
      if (r.kind === "tabs") {
        const d = document.createElement("div");
        d.className = "tabs";
        r.options.forEach((o, i) => {
          const b = document.createElement("button");
          b.type = "button"; b.textContent = o;
          if (i === r.value) b.className = "on";
          b.addEventListener("click", () => set(r.id, i));
          d.appendChild(b);
        });
        full(d);
        continue;
      }
      if (r.kind === "group") {
        const h = document.createElement("div");
        h.className = "grp";
        if (r.check) {
          const c = document.createElement("input");
          c.type = "checkbox"; c.checked = !!r.value; c.dataset.id = String(r.id);
          c.addEventListener("change", () => set(r.id, c.checked));
          const l = document.createElement("label");
          l.append(c, document.createTextNode(" " + r.label));
          h.appendChild(l);
        } else h.textContent = r.label;
        full(h);
        continue;
      }
      if (r.kind === "table") {
        const wrap = document.createElement("div");
        wrap.className = "tbl";
        const t = document.createElement("table");
        if (r.heads && r.heads.length) {
          const tr = document.createElement("tr");
          for (const h of r.heads) { const th = document.createElement("th"); th.textContent = h; tr.appendChild(th); }
          t.appendChild(tr);
        }
        r.rows.forEach((cells, ri) => {
          const tr = document.createElement("tr");
          tr.dataset.i = String(ri);
          if (ri === r.current) tr.className = "cur";
          // a tap anywhere on the row (on a phone, the row's card) picks it
          tr.addEventListener("click", (e) => { if (!e.target.closest("input,select,button")) set(r.id, { r: ri, c: 0 }); });
          cells.forEach((cell, ci) => {
            const td = document.createElement("td");
            td.dataset.h = (r.heads && r.heads[ci]) || "";
            if (cell.widget) {
              const sub = document.createElement("div");
              sub.className = "rows sub";
              drawRows(sub, [Object.assign({}, cell.widget, { label: "" })], set);
              td.appendChild(sub.lastChild || sub);
            } else if (cell.edit) {
              const inp = document.createElement("input");
              inp.value = cell.text;
              inp.dataset.k = r.id + ":" + ri + ":" + ci;
              inp.dataset.orig = cell.text;
              inp.addEventListener("change", () => set(r.id, { r: ri, c: ci, text: inp.value }));
              td.appendChild(inp);
            } else {
              td.textContent = cell.text;
            }
            tr.appendChild(td);
          });
          t.appendChild(tr);
        });
        wrap.appendChild(t);
        full(wrap);
        continue;
      }
      if (r.kind === "tree") {
        // a tree (the assemblies and their parts): rows indented by level;
        // a tap picks a row, an editable cell is a field
        const wrap = document.createElement("div");
        wrap.className = "tbl";
        const t = document.createElement("table");
        if (r.heads && r.heads.length) {
          const tr = document.createElement("tr");
          for (const h of r.heads) { const th = document.createElement("th"); th.textContent = h; tr.appendChild(th); }
          t.appendChild(tr);
        }
        r.rows.forEach((row, i) => {
          const tr = document.createElement("tr");
          tr.dataset.i = String(i);
          if (i === r.current) tr.className = "cur";
          // a tap anywhere on the row picks it (on a phone the row runs
          // off the side)
          tr.addEventListener("click", (e) => { if (!e.target.closest("input")) set(r.id, { i, c: 0 }); });
          row.cells.forEach((cell, ci) => {
            const td = document.createElement("td");
            td.dataset.h = (r.heads && r.heads[ci]) || "";
            if (ci === 0) td.style.paddingLeft = (6 + 16 * row.depth) + "px";
            if (cell.edit) {
              const inp = document.createElement("input");
              inp.value = cell.text;
              inp.dataset.k = r.id + ":" + i + ":" + ci;
              inp.dataset.orig = cell.text;
              inp.addEventListener("change", () => set(r.id, { i, c: ci, text: inp.value }));
              td.appendChild(inp);
            } else {
              td.textContent = cell.text;
            }
            tr.appendChild(td);
          });
          t.appendChild(tr);
        });
        wrap.appendChild(t);
        full(wrap);
        continue;
      }
      if (r.kind === "list") {
        const wrap = document.createElement("div");
        wrap.className = "tbl lst";
        r.options.forEach((o, i) => {
          const d = document.createElement("div");
          d.textContent = o;
          d.dataset.i = String(i);
          d.className = i === r.value ? "cur" : "";
          d.addEventListener("click", () => set(r.id, { row: i }));
          wrap.appendChild(d);
        });
        full(wrap);
        continue;
      }
      const lab = document.createElement("label");
      lab.textContent = r.label || "";
      let el;
      if (r.kind === "choice") {
        el = document.createElement("select");
        r.options.forEach((o, i) => el.add(new Option(o, String(i))));
        el.value = String(r.value);
        el.addEventListener("change", () => set(r.id, Number(el.value)));
      } else if (r.kind === "combo") {
        // type a new one or pick from the list
        el = document.createElement("input");
        el.value = r.value || ""; el.placeholder = r.placeholder || "";
        const dl = document.createElement("datalist");
        dl.id = "qsdl" + r.id;
        for (const o of r.options || []) dl.appendChild(new Option(o));
        el.setAttribute("list", dl.id);
        el.addEventListener("change", () => set(r.id, el.value));
        rows.appendChild(dl);
      } else if (r.kind === "number") {
        el = document.createElement("input");
        el.type = "number"; el.inputMode = "decimal";
        el.step = r.decimals ? String(Math.pow(10, -r.decimals)) : "1";
        el.min = String(r.min); el.max = String(r.max);
        el.value = String(r.value);
        el.addEventListener("change", () => set(r.id, el.value));
      } else if (r.kind === "date" || r.kind === "time") {
        el = document.createElement("input");
        el.type = r.kind; el.value = r.value || "";
        el.addEventListener("change", () => el.value && set(r.id, el.value));
      } else if (r.kind === "textarea" || r.kind === "text") {
        el = document.createElement(r.kind === "textarea" ? "textarea" : "input");
        el.value = r.value || ""; el.placeholder = r.placeholder || "";
        el.addEventListener("change", () => set(r.id, el.value));
      } else if (r.kind === "check") {
        el = document.createElement("input");
        el.type = "checkbox"; el.checked = !!r.value;
        el.addEventListener("change", () => set(r.id, el.checked));
        const l = document.createElement("label");
        l.className = "chk";
        el.dataset.id = String(r.id);
        el.disabled = r.enabled === false;
        l.append(el, document.createTextNode(" " + (r.text || r.label || "")));
        full(l);
        continue;
      } else if (r.kind === "button") {
        el = document.createElement("button");
        el.type = "button"; el.textContent = r.text;
        el.addEventListener("click", () => set(r.id, true));
      } else continue;
      el.dataset.id = String(r.id);
      el.disabled = r.enabled === false;
      if (r.tip) el.title = r.tip;
      let cell = el;
      if (r.kind === "number" && r.suffix) {
        cell = document.createElement("div");
        cell.className = "num";
        const sp = document.createElement("span");
        sp.textContent = r.suffix.trim();
        cell.append(el, sp);
      }
      if (r.kind === "button" && !r.label) {
        // buttons in a row share one bar that wraps (finger-sized on a
        // phone), instead of one grid row each
        let bar = rows.lastElementChild;
        if (!bar || !bar.classList.contains("btns")) {
          bar = document.createElement("div");
          bar.className = "btns full";
          rows.appendChild(bar);
        }
        bar.appendChild(cell);
      } else rows.append(lab, cell);
    }
    if (focus) { const f = rows.querySelector("[data-id='" + focus + "']"); if (f) f.focus(); }
  }

  function set(id, value) {
    return run(async () => { const st = await window.QSPy.call("calc_set", { id, value }); draw(st); say(""); return st; });
  }

  async function jobBytes() {
    const app = window.PDFViewerApplication;
    if (!app.pdfDocument) return null;
    const got = window.QSJobs ? await window.QSJobs.jobBytes(app) : { bytes: await app.pdfDocument.saveDocument() };
    return got.bytes;
  }

  async function addToEstimate() {
    return run(async () => {
      const bytes = await jobBytes();
      if (!bytes) { say("Open a PDF first."); return null; }
      say("Adding to the estimate…");
      const st = await window.QSPy.call("calc_add", { path: JOB, out: NEXT }, { [JOB]: bytes });
      const next = await window.QSPy.readFile(NEXT);
      if (window.QSEdit && window.QSEdit.reloadBytes) await window.QSEdit.reloadBytes(next);
      draw(st);
      say("Added " + st.ids.length + " line(s) to the estimate - price them there. Save Job keeps them.");
      if (window.QSEstimate && document.getElementById("qsEst")) window.QSEstimate.refresh();
      return st;
    });
  }

  async function copy() {
    let t = box.dataset.text || (box.querySelector(".res") || {}).textContent || "";
    // copied results end with the short disclaimer, as on the desktop (Dec 28)
    const d = await loadTerms();
    if (t.trim() && d && d.short && !box.dataset.dialog) t = t.replace(/\s+$/, "") + "\n\n" + d.short;
    try { await navigator.clipboard.writeText(t); say("Copied."); }
    catch (e) { say(t); }
  }

  const MORE = [["d:datecalc", "Date and Time Calculators…"], ["d:sheathing", "Wood Sheathing Helper… (PDF)"],
                ["d:grades", "Earthwork From Traced Grades… (PDF)"]];

  async function open(tab) {
    css();
    if (box) box.remove();
    box = document.createElement("div");
    box.id = "qsCalc";
    const home = tab === undefined || tab === null || tab === "home";
    box.dataset.page = home ? "home" : "calc";
    box.innerHTML = "<div class='box'><div class='head'><button class='back' type='button'>\u2039 All calculators</button>" +
      "<b>Calculators</b><select title='Switch calculator'></select>" +
      "<span class='units' role='group' aria-label='Units'><button type='button' data-u='imperial'>Imperial</button>" +
      "<button type='button' data-u='metric'>Metric</button></span></div>" +
      "<div class='home'><div class='hello'>Choose one. The answer appears as you type - no PDF needed.</div>" +
      "<input class='find' type='search' placeholder='Search  -  tile, stucco, rebar, convert' aria-label='Search calculators'>" +
      "<div class='grid'></div></div>" +
      "<div class='chips'></div><div class='res'>Loading…</div><div class='drawing' hidden></div><p class='disc'></p><div class='msg'></div><div class='rows'></div><div class='bar'>" +
      "<button data-x='copy'>Copy Results</button><button data-x='add'>Add to Estimate</button>" +
      "<span style='flex:1'></span><button data-x='close' class='go'>Close</button><span class='why'></span></div></div>";
    document.body.appendChild(box);
    box.querySelector(".head .back").addEventListener("click", () =>
      run(async () => { const st = await window.QSPy.call("calc_home", {}); draw(st); say(""); return st; }));
    box.querySelectorAll(".head .units button").forEach((b) => b.addEventListener("click", () => setUnits(b.dataset.u)));
    box.querySelector(".home input.find").addEventListener("input", () => lastState && drawHome(lastState));
    box.querySelector("[data-x=close]").addEventListener("click", () => { box.remove(); box = null; });
    box.querySelector("[data-x=copy]").addEventListener("click", copy);
    box.querySelector("[data-x=add]").addEventListener("click", addToEstimate);
    box.querySelector(".head select").addEventListener("change", (e) => {
      const v = e.target.value;
      if (v.startsWith("d:")) {
        const name = v.slice(2);
        if (name === "grades")
          return window.QSPy.ensure(["numpy"]).then(() => openDialog("grades"))
            .catch((err) => console.error("grades:", err));
        return openDialog(name);
      }
      return run(async () => { const st = await window.QSPy.call("calc_tab", { tab: Number(v) }); draw(st); say(""); return st; });
    });
    return run(async () => {
      await window.QSPy.ready(say);
      const bytes = await jobBytes();
      const args = { units: savedUnits() };
      if (!home) args.tab = Number(tab) || 0;
      const files = {};
      hasJob = !!bytes;
      if (bytes) { args.path = JOB; files[JOB] = bytes; }
      const st = await window.QSPy.call("calc_open", args, files);
      draw(st);
      drawDisc();
      say(bytes ? "From takeoff fills the sizes from this job's takeoff." : "");
      return st;
    });
  }

  // ---- the desktop's other dialogs (app/webapi.py DIALOGS) ----------------
  const TITLES = { datecalc: "Date and Time Calculators", sheathing: "Wood Sheathing Helper",
                   bidbuild: "Bid Build-up", placeholders: "Placeholders & Allowances",
                   escalation: "Escalation to Buy Date", model: "Model Estimate", quicksf: "Quick $/SF Estimate", export: "Export My Estimate", costpick: "Add From Cost Book",
                   submittal: "Bid Submittal Checklist", bidtabs: "Bid Tabs", location: "Location Factors",
                   labor: "Labor Rates & Crews", costbooks: "Cost Books", priceimport: "Import Your Own Price List", billing: "Billing",
                   proposal: "Create Proposal", heavy: "Civil Estimate", assemblies: "Assemblies", audit: "Measurement Audit",
                   specmfrs: "Manufacturers in Specs", buyqty: "Buy Quantities", revlog: "Revision Log", bidterms: "Find Bid Terms", projanalysis: "Project Analysis",
                   svc_calendar: "Dispatch Calendar", svc_techday: "Technician Day",
                   svc_messages: "Reminders & Reviews", svc_online: "Online Booking & Payments",
                   regional: "Regional Cost Database",
                   // Dec 29 (gaps 11, 12, 17, 19, 20, 21)
                   linesources: "Line Sources & Assumptions", ranges: "Low / Expected / High",
                   scopesweep: "Scope Sweep", supplyby: "Who Supplies It?", billreview: "Bill Review",
                   laborhours: "Labor Hours",
                   jobwalk: "Job Walk Memo to Good / Better / Best",
                   // Dec 29 (gap 27)
                   rfq: "Supplier Quote Requests", swap: "Swap a Product (Value Engineering)" };

  function download(bytes, name, type) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([bytes], { type }));
    a.download = name;
    document.body.appendChild(a);
    a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 4000);
  }

  let lastRows = [];
  // every row of the window, nested groups and tabs too
  function flatRows(rows, out) {
    for (const r of rows || []) {
      out.push(r);
      if (r.rows) flatRows(r.rows, out);
      if (r.tabs) for (const t of r.tabs) flatRows(t.rows, out);
    }
    return out;
  }

  // Technician Day (Dec 12): Clock in / Clock out carry
  // this phone's location. Asked only on the press; a phone that says no
  // (or has no GPS) clocks in without one.
  function phoneFix() {
    return new Promise((resolve) => {
      if (!navigator.geolocation) { resolve(""); return; }
      navigator.geolocation.getCurrentPosition(
        (p) => resolve(p.coords.latitude.toFixed(6) + ", " + p.coords.longitude.toFixed(6) + ", " +
                       Math.round(p.coords.accuracy || 0)),
        () => resolve(""), { enableHighAccuracy: true, timeout: 15000, maximumAge: 60000 });
    });
  }

  function dlgDraw(st) {
    lastRows = flatRows(st.rows, []);
    box.dataset.text = st.text || "";
    if (box.dataset.dialog === "svc_workorder" && !box.querySelector("[data-x=mail]")) {
      const m = document.createElement("button");
      m.type = "button"; m.dataset.x = "mail"; m.textContent = "Email invoice to office…";
      m.addEventListener("click", () => run(emailInvoice));
      box.querySelector(".bar").prepend(m);
    }
    // Project Analysis (Dec 22): the summary through the person's own Cloud
    // AI key, and Send to Bid Board onto the page's own Bid Board
    if (box.dataset.dialog === "projanalysis" && !st.depth && !box.querySelector("[data-x=paai]")) {
      const bar = box.querySelector(".bar");
      if (window.QSBidBoard && window.QSBidBoard.addFrom) {
        const b = document.createElement("button");
        b.type = "button"; b.dataset.x = "paboard"; b.textContent = "Send to Bid Board";
        b.title = "A new Bid Board entry filled from these answers: check it, then Save";
        b.addEventListener("click", () => run(async () => {
          const got = await window.QSPy.call("pa_board", {});
          const a = window.PDFViewerApplication;
          const name = a && (a._docFilename || (a._title || "").replace(/ - .*$/, ""));
          if (name && !got.item.source) got.item.source = name;
          box.remove(); box = null;
          await window.QSBidBoard.addFrom(got.item, got.found.length
            ? "Filled from the specifications: " + got.found.join(", ").replace(/_/g, " ") + ". Check it, then Save."
            : "Nothing in the specifications filled the Bid Board's boxes. Type them, then Save.");
        }));
        bar.prepend(b);
      }
      if (window.QSAI) {
        const b = document.createElement("button");
        b.type = "button"; b.dataset.x = "paai"; b.textContent = "Summarize with AI";
        b.title = "A 3 to 5 sentence scope summary from the first pages, with your own Cloud AI key (AI Connection)";
        b.addEventListener("click", () => run(async () => {
          const st2 = await window.QSAI.run((n, a) => window.QSPy.call(n, a), "pa_ai_prompt", "pa_ai_finish", {}, say);
          if (st2) { say(""); return dlgAfter(st2); }
          return null;
        }));
        bar.prepend(b);
      }
    }
    if (st.title) box.querySelector(".head b").textContent = st.title.replace(/&&/g, "&");
    // the dialog's own Close / OK / Cancel live in its rows; the window's
    // bar keeps Copy Results only when the dialog has text to copy
    box.querySelector("[data-x=copy]").hidden = !st.text;

    // A table cell being typed in when the window is redrawn (the answer
    // to the cell before it, Dec 16: a pay application's figure landed in
    // the wrong cell in a buyer's test) keeps its typing, its place and
    // the focus; its own change still saves it when the person leaves it.
    const a = document.activeElement;
    const held = a && a.dataset && a.dataset.k && box.contains(a)
      ? { k: a.dataset.k, v: a.value, typed: a.value !== a.dataset.orig,
          s: a.selectionStart, e: a.selectionEnd } : null;
    drawRows(box.querySelector(".rows"), st.rows, dlgSet);
    // the window's bar has Close: the dialog's own plain Close (the
    // desktop's button box) isn't shown a second time (chief's buyer
    // test, Dec 16: two Close buttons)
    // (only the window's own dialog: a dialog it opened goes back to it
    // with its Close)
    if (!st.depth) {
      for (const b of box.querySelectorAll(".rows button")) {
        if (b.textContent.replace(/&/g, "").trim() === "Close") b.hidden = true;
      }
    }
    if (held) {
      const again = box.querySelector("input[data-k='" + held.k + "']");
      if (again) {
        if (held.typed) again.value = held.v;
        again.focus();
        try { again.setSelectionRange(held.s, held.e); } catch (e) { /* not a text box */ }
      }
    }
  }

  async function takeDownloads(st) {
    for (const d of st.downloads || []) {
      download(await window.QSPy.readFile(d.path), d.name, d.type);
      say("Saved " + d.name + ".");
    }
  }

  // links a window opened (a text or email filled in, directions in Maps;
  // app/webqt.py LINKS): a phone opens its own Messages, Mail or Maps. A
  // browser that blocks the new tab gets the link to tap in the window.
  function openLinks(st) {
    const links = (st.links || []).filter((u) => /^(https?|mailto|sms|tel):/i.test(u));
    if (!links.length) return;
    const m = box && box.querySelector(".msg");
    for (const u of links) {
      let ok = false;
      if (/^https?:/i.test(u)) { try { ok = !!window.open(u, "_blank", "noopener"); } catch (e) { ok = false; } }
      else { try { window.location.href = u; ok = true; } catch (e) { ok = false; } }
      if (m) {
        const a = document.createElement("a");
        a.href = u; a.target = /^https?:/i.test(u) ? "_blank" : "_self"; a.rel = "noopener";
        a.textContent = /^sms:/i.test(u) ? "Open the text in Messages" : /^mailto:/i.test(u) ? "Open the email"
          : /^tel:/i.test(u) ? "Call" : (ok ? "Open the link again" : "Open the link");
        a.style.cssText = "display:inline-block;margin:6px 10px 0 0;font-weight:600";
        m.appendChild(document.createElement("br"));
        m.appendChild(a);
      }
    }
  }

  async function dlgAfter(st, last) {
    await takeDownloads(st);
    if (st.notes && st.notes.length) say(st.notes.map((n) => n.text || n.title).join("\n\n"), true);
    openLinks(st);
    if (st.ask) {
      // the dialog asked something: ask the person here; the engine runs
      // the same change again with the answer
      dlgDraw(st);
      const ans = await askPerson(st.ask);
      if (ans && ans.file) {
        // a file the dialog asked for: put it beside the job for the engine
        const name = "upload-" + String(ans.file.name).replace(/[^\w.\- ]+/g, "_").slice(-80);
        const bytes = new Uint8Array(await ans.file.arrayBuffer());
        return dlgAfter(await window.QSPy.call("dlg_answer", { value: "/job/" + name }, { ["/job/" + name]: bytes }), last);
      }
      return dlgAfter(await window.QSPy.call("dlg_answer", { value: ans }), last);
    }
    // a change in the job's data (a line added, markups saved) goes into
    // the job; the dialog's own Close or OK closes the window
    const saveIt = st.changed && st.changed.length && box.dataset.job === "1";
    return (saveIt ? (async () => {
      const bytes = await jobBytes();
      const got = await window.QSPy.call("dlg_save", { path: JOB, out: NEXT }, { [JOB]: bytes });
      const next = await window.QSPy.readFile(NEXT);
      if (window.QSEdit && window.QSEdit.reloadBytes) await window.QSEdit.reloadBytes(next);
      if (!(st.notes && st.notes.length)) say("Saved into the job. Save Job keeps it.");
      if (window.QSEstimate && document.getElementById("qsEst")) window.QSEstimate.refresh();
      // what the change itself said still stands after the save: Take Off
      // that also added the assembly to the job measures right away
      return Object.assign({}, got, { take_off: got.take_off || st.take_off, closed: got.closed || st.closed });
    })() : Promise.resolve(st)).then((s2) => {
      if (s2.take_off && window.QSTakeoff && window.QSTakeoff.takeWith) {
        // Assemblies' Take Off: measure on the page with the assembly's name
        box.remove(); box = null;
        const est = document.getElementById("qsEst");
        if (est) est.remove();
        window.QSTakeoff.takeWith(s2.take_off.name, s2.take_off.measure);
        return s2;
      }
      if (s2.show && window.QSEstimate && window.QSEstimate.showRects) {
        // Labor Hours' Show on Sheet: the page goes to the markups
        box.remove(); box = null;
        const est = document.getElementById("qsEst");
        if (est) est.remove();
        window.QSEstimate.showRects(s2.show);
        return s2;
      }
      if (s2.closed) { box.remove(); box = null; return s2; }
      dlgDraw(s2);
      return s2;
    });
  }

  // Dec 16 (a buyer's test: a change order's OK click was lost): typing a
  // figure and then pressing OK saves the figure as the box loses focus,
  // and the window is drawn again with that answer - between the press
  // and the release - so the release lands on a new OK button and the
  // browser drops the click. A press on a dialog button whose button was
  // redrawn before the release clicks the redrawn one.
  function keepClicks(root) {
    let down = null;
    root.addEventListener("pointerdown", (e) => {
      const b = e.target.closest && e.target.closest("button[data-id]");
      down = b && root.contains(b) ? { el: b, id: b.dataset.id } : null;
    }, true);
    document.addEventListener("pointerup", () => {
      const d = down;
      down = null;
      if (!d || d.el.isConnected || !root.isConnected) return;
      setTimeout(() => {
        const again = root.querySelector("button[data-id='" + d.id + "']");
        if (again && !again.disabled) again.click();
      }, 0);
    }, true);
  }

  function dlgSet(id, value) {
    return run(async () => {
      say("");
      const row = lastRows.find((r) => r.id === id);
      if (box && box.dataset.dialog === "svc_techday" && row && row.kind === "button" && /^Clock (in|out)$/.test(row.text || "")) {
        const where = lastRows.find((r) => /this phone's location/.test(r.placeholder || ""));
        if (where) {
          say("Getting this phone's location…");
          const fix = await phoneFix();
          await window.QSPy.call("dlg_set", { id: where.id, value: fix });
          say(fix ? "" : "No location from this phone: clocking without it.");
        }
      }
      const st = await window.QSPy.call("dlg_set", { id, value });
      return dlgAfter(st, { id, value });
    });
  }

  async function openDialog(name, tab) {
    css();
    if (box) box.remove();
    box = document.createElement("div");
    box.id = "qsCalc";
    box.dataset.dialog = name;
    box.innerHTML = "<div class='box'><div class='head'><b></b></div><div class='msg'></div><div class='rows'></div>" +
      "<div class='bar'><button data-x='copy'>Copy Results</button><span style='flex:1'></span>" +
      "<button data-x='close' class='go'>Close</button></div></div>";
    box.querySelector(".head b").textContent = TITLES[name] || name;
    document.body.appendChild(box);
    box.querySelector("[data-x=close]").addEventListener("click", () => { box.remove(); box = null; });
    box.querySelector("[data-x=copy]").addEventListener("click", copy);
    keepClicks(box);
    return run(async () => {
      await window.QSPy.ready(say);
      const bytes = await jobBytes();
      const args = { name };
      if (tab !== undefined) args.tab = tab;
      const files = {};
      if (bytes) { args.path = JOB; files[JOB] = bytes; box.dataset.job = "1"; }
      const st = await window.QSPy.call("dlg_open", args, files);
      return dlgAfter(st);
    });
  }

  // ---- email an invoice to the office ---------------------------------------
  // Where the device has a share menu (iPhone, Android, Windows Edge or
  // Chrome) the invoice PDF goes to it, attached, and the tech picks Mail,
  // Outlook or Gmail - the office address is copied, ready to paste in To.
  // Elsewhere the PDF downloads and an email to the office opens, filled
  // in. Nothing goes through a server; the email is the tech's own.
  async function emailInvoice() {
    if (!box) return null;
    const host = box.querySelector(".box");
    host.style.position = "relative";
    const old = host.querySelector(".ask");
    if (old) old.remove();
    const panel = document.createElement("div");
    panel.className = "ask mail";
    panel.innerHTML = "<div class='q'><b>Email invoice to office</b>" +
      "<label class='lbl'>Office email<input type='email' data-x='office' autocomplete='email' placeholder='office@yourcompany.com'></label>" +
      "<div class='list'></div><div data-x='note'></div>" +
      "<div class='b'><button type='button' data-x='cancel'>Close</button><button type='button' class='go' data-x='send' disabled>Get it ready</button></div></div>";
    host.appendChild(panel);
    const q = (sel) => panel.querySelector(sel);
    const note = (t) => { q("[data-x=note]").textContent = t || ""; };
    q("[data-x=cancel]").addEventListener("click", () => panel.remove());
    let picked = null, ready = null;
    const got = await window.QSPy.call("svc_invoices", {});
    q("[data-x=office]").value = got.office || "";
    q("[data-x=office]").addEventListener("change", async (e) => {
      try { await window.QSPy.call("svc_office", { email: e.target.value }); note("Office address saved."); }
      catch (err) { note(err.message); }
    });
    const list = q(".list");
    if (!got.invoices.length) note("No invoices yet: close a work order with Close and invoice first.");
    got.invoices.slice(0, 30).forEach((inv, i) => {
      const d = document.createElement("button");
      d.type = "button";
      d.className = "inv";
      d.textContent = inv.number + " - " + inv.customer + " - " + inv.total + (inv.emailed ? "  (emailed " + inv.emailed + ")" : "");
      d.addEventListener("click", () => {
        list.querySelectorAll(".inv").forEach((x) => x.classList.remove("on"));
        d.classList.add("on");
        picked = inv; ready = null;
        q("[data-x=send]").textContent = "Get it ready";
        q("[data-x=send]").disabled = false;
        note("");
      });
      list.appendChild(d);
      if (i === 0) d.click();
    });
    q("[data-x=send]").addEventListener("click", async () => {
      const office = q("[data-x=office]").value.trim();
      if (!picked) return;
      if (!ready) {
        // step 1: make the PDF (a share menu has to open straight from a tap)
        if (office) { try { await window.QSPy.call("svc_office", { email: office }); } catch (err) { note(err.message); return; } }
        note("Making the invoice PDF…");
        const pdf = await window.QSPy.call("svc_invoice_pdf", { id: picked.id });
        const bytes = await window.QSPy.readFile(pdf.path);
        ready = { pdf, file: new File([bytes], pdf.name, { type: "application/pdf" }) };
        const share = navigator.canShare && navigator.canShare({ files: [ready.file] });
        q("[data-x=send]").textContent = share ? "Send…" : "Open email";
        note(share ? "Tap Send, pick your email app" + (office ? ", and paste " + office + " in To." : ".")
                   : "The PDF downloads and an email to the office opens: attach the PDF and send.");
        return;
      }
      // step 2, straight from the tap
      const { pdf, file } = ready;
      const done = () => window.QSPy.call("svc_invoice_emailed", { id: picked.id })
        .then(() => note("Marked as emailed to the office.")).catch(() => null);
      if (navigator.canShare && navigator.canShare({ files: [file] })) {
        if (office && navigator.clipboard) navigator.clipboard.writeText(office).catch(() => null);
        navigator.share({ files: [file], title: pdf.subject, text: pdf.body })
          .then(done).catch((e) => { if (e && e.name !== "AbortError") note("Couldn't share: " + e.message); });
      } else {
        download(await window.QSPy.readFile(pdf.path), pdf.name, "application/pdf");
        const to = office ? encodeURIComponent(office) : "";
        location.href = "mailto:" + to + "?subject=" + encodeURIComponent(pdf.subject) +
          "&body=" + encodeURIComponent(pdf.body + "\n(" + pdf.name + " was saved to your downloads: attach it.)");
        done();
      }
    });
    return got;
  }

  // ---- the service desk (the desktop's Service menu) -----------------------
  async function openService() {
    css();
    if (box) box.remove();
    box = document.createElement("div");
    box.id = "qsCalc";
    box.dataset.service = "1";
    box.innerHTML = "<div class='box'><div class='head'><b>Service</b></div><div class='msg'></div>" +
      "<div class='rows svc'></div><div class='bar'><span style='flex:1'></span>" +
      "<button data-x='close' class='go'>Close</button></div></div>";
    document.body.appendChild(box);
    box.querySelector("[data-x=close]").addEventListener("click", () => { box.remove(); box = null; });
    return run(async () => {
      await window.QSPy.ready(say);
      const got = await window.QSPy.call("svc_list", {});
      const rows = box.querySelector(".rows");
      for (const t of got.tools) {
        const b = document.createElement("button");
        b.type = "button"; b.textContent = t.label; b.dataset.tool = t.name;
        b.addEventListener("click", () => openDialog(t.name));
        rows.appendChild(b);
      }
      // Custom Forms (Dec 12): pour logs, toolbox talks, permits - no PDF needed
      const cf = document.createElement("button");
      cf.type = "button"; cf.dataset.tool = "fieldforms"; cf.textContent = "Custom Forms";
      cf.addEventListener("click", () => openDialog("fieldforms"));
      rows.appendChild(cf);
      // Client Selections (Dec 12): finishes against allowances, client approval
      const cs = document.createElement("button");
      cs.type = "button"; cs.dataset.tool = "selections"; cs.textContent = "Client Selections";
      cs.addEventListener("click", () => openDialog("selections"));
      rows.appendChild(cs);
      const m = document.createElement("button");
      m.type = "button"; m.dataset.tool = "mail"; m.textContent = "Email invoice to office";
      m.addEventListener("click", () => run(emailInvoice));
      rows.appendChild(m);
      say("Your service records are kept in this browser on this device.");
      return got;
    });
  }

  async function serviceTools() {
    try { return (await window.QSPy.call("svc_list", {})).tools; } catch (e) { return []; }
  }

  function startService() {
    css();
    const right = document.getElementById("toolbarViewerRight");
    const est = document.getElementById("qsWebEstimate");
    if (right && !document.getElementById("qsWebService")) {
      const b = document.createElement("button");
      b.id = "qsWebService"; b.type = "button"; b.textContent = "Service";
      b.title = "Work orders, agreements, refrigerant log and the other service tools";
      b.style.cssText = (est && est.style.cssText) || "margin:0 2px;padding:0 10px;height:28px;border:1px solid #0e6a60;" +
        "border-radius:4px;background:#fff;color:#0e6a60;font:600 13px system-ui,sans-serif;cursor:pointer";
      b.addEventListener("click", openService);
      if (est && est.parentNode === right) est.after(b); else right.appendChild(b);
      const st = document.createElement("style");
      st.textContent = "@media (max-width: 1299px){#qsWebService{display:none!important}}";
      document.head.appendChild(st);
    }
    const est2 = document.getElementById("qsWebEstimate2");
    if (est2 && !document.getElementById("qsWebService2")) {
      const b2 = est2.cloneNode(false);
      b2.id = "qsWebService2"; b2.textContent = "Service";
      b2.title = "Work orders, agreements, refrigerant log and the other service tools";
      b2.addEventListener("click", openService);
      est2.after(b2);
      const st2 = document.createElement("style");
      st2.textContent = "@media (min-width: 1300px){#qsWebService2{display:none!important}}";
      document.head.appendChild(st2);
    }
  }

  // with the Estimate buttons (web-estimate.js adds them a moment after
  // the viewer starts), and only in a build with the engine
  document.addEventListener("webviewerloaded", () => {
    window.PDFViewerApplication.initializedPromise.then(() => {
      let tries = 0;
      const t = setInterval(() => {
        if (document.getElementById("qsWebEstimate") || ++tries > 40) { clearInterval(t); if (document.getElementById("qsWebEstimate")) startService(); }
      }, 250);
    }).catch((e) => console.error("service:", e));
  });

  window.QSCalc = { open, safeHtml, openDialog, TITLES, openService, serviceTools, emailInvoice };
})();
