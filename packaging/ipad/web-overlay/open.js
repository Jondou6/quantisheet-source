// Where Team Chat's buttons land (open.html; app/chatpost.py makes the
// links). The item - job, Project Center tool, record id and number, or a
// PDF's file name and page - is in location.hash, never sent anywhere.
// On a computer this opens QuantiSheet with quantisheet://item?... (the
// same words; app/weblink.py item_from checks them there). Nothing here
// fetches or stores anything.
(function () {
  "use strict";
  const KEYS = ["job", "tool", "id", "no", "file", "page", "sheet", "do"];
  const WORDS = { rfi: "RFI", submittal: "Submittal", punch: "Punch item", daily: "Daily log",
                  event: "Change event", home: "Project Center", pdf: "Drawing" };
  const DO = { answer: "Answer RFI", respond: "Record Response", review: "Review Punch Item" };
  const q = new URLSearchParams((location.hash || "").replace(/^#/, ""));
  const item = {};
  for (const k of KEYS) {
    const v = (q.get(k) || "").slice(0, 300);
    if (v) item[k] = v;
  }
  const $ = (id) => document.getElementById(id);
  const facts = $("qsFacts");
  function fact(label, value) {
    if (!value) return;
    const dt = document.createElement("dt"); dt.textContent = label;
    const dd = document.createElement("dd"); dd.textContent = value;
    facts.appendChild(dt); facts.appendChild(dd);
  }
  if (!item.tool) {
    $("qsTitle").textContent = "Nothing to open";
    $("qsSub").textContent = "This link has no item in it.";
    $("qsSub").className = "sub bad";
    $("qsApp").style.display = "none";
    return;
  }
  const what = WORDS[item.tool] || item.tool;
  $("qsTitle").textContent = (DO[item.do] || ("Open " + what)) + (item.no ? " " + item.no : "");
  $("qsSub").textContent = item.job ? "Job: " + item.job : "From a Team Chat post.";
  fact("Job", item.job);
  fact(what, item.no);
  fact("File", item.file);
  fact("Sheet", item.sheet);
  fact("Page", item.page);
  const link = "quantisheet://item?" + new URLSearchParams(item).toString();
  $("qsApp").href = link;
  // a computer: try QuantiSheet straight away (a phone can't have it)
  const phone = /iPhone|iPad|Android/i.test(navigator.userAgent) ||
    (navigator.maxTouchPoints > 1 && /Macintosh/.test(navigator.userAgent));
  if (!phone) {
    setTimeout(() => { location.href = link; }, 150);
    $("qsNote").textContent = "QuantiSheet should open now. If it doesn't, click Open in QuantiSheet " +
      "(QuantiSheet for Windows or Linux opens these links; it finds the job among its recent Project Center projects).";
  }
})();
