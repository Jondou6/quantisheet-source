"""Send punch items to the subs who must fix them, free and without an
account, and see when they opened them and what they did (Dec 12, Jon's
yes, done local-first).

Two ways, both from Project > Punch List > Send to Subs:

1. A link on your own relay (the same hub that bid invitations and
   signature requests use, app/collab/hub.py). Each sub gets a private
   link (/punch.html?t=...) to a page with their items: where each one is
   on the plan, its photos and voice notes. They tap Done, add a note and
   a photo of the fix. The hub notes when they first and last opened the
   link and when they looked at each item - the read receipts - and Check
   Replies brings all of it back into the job PDF's punch list. Needs the
   relay (Live Collaboration's own, or a hosted one).

2. A packet file (.html), with nothing to set up: one file per sub that
   opens in any web browser on a computer or an Android phone, carrying
   the same plan snippets, photos and voice notes. They tick Done, add a
   note and photos, and Send Back makes a small reply file (.qspunch)
   that their phone's share sheet or their email sends you; Import Reply
   reads it into the punch list. The reply says when they opened the
   packet and which items they looked at. On an iPhone, a file opened
   from Mail shows in a preview that doesn't run the page's buttons: the
   items, plan snippets and photos still show, and each item has an
   "Email about this item" link instead.

Every packet sent is kept in the punch list's data ("packets"), so the
list can show, per item, whether the sub has seen it.
"""
import base64
import datetime as _dt
import hashlib
import html
import json
import logging
import re
import secrets

from . import fieldpins, qa

log = logging.getLogger(__name__)

KIND = "quantisheet-punch-reply"
EXT = ".qspunch"
PHOTO_SIDE_PACKET = 1280          # photos in a packet (keeps it emailable)
MAX_PACKET = 24 * 1024 * 1024     # the HTML file
MAX_REPLY = 40 * 1024 * 1024
MAX_REPLY_PHOTOS = 6              # per item


class PacketError(ValueError):
    pass


def _now():
    return _dt.datetime.now().isoformat(timespec="minutes")


def _local(iso):
    """The hub's UTC time as this computer's local time, to the
    minute ("" stays "")."""
    if not iso:
        return ""
    try:
        t = _dt.datetime.fromisoformat(str(iso))
    except ValueError:
        return str(iso)[:16]
    if t.tzinfo is not None:
        t = t.astimezone().replace(tzinfo=None)
    return t.isoformat(timespec="minutes")


def _b64(data):
    return base64.b64encode(data).decode("ascii")


def items_for(doc, assignee="", ids=None):
    """The open punch items (open or rejected back to open, and ready
    for review) for one sub, or the ones named."""
    out = []
    for p in qa.read(doc)["punch"]:
        if ids:
            if p["id"] in ids:
                out.append(p)
            continue
        if p["status"] not in ("open", "ready"):
            continue
        if assignee and (p.get("assignee") or "").strip().lower() != \
                assignee.strip().lower():
            continue
        out.append(p)
    return out


def subs(doc):
    """[(assignee, open items)] for the Send to Subs list."""
    n = {}
    for p in qa.read(doc)["punch"]:
        if p["status"] in ("open", "ready") and (p.get("assignee") or
                                                 "").strip():
            k = p["assignee"].strip()
            n[k] = n.get(k, 0) + 1
    return sorted(n.items(), key=lambda kv: kv[0].lower())


def plan_png(doc, p, w=360, h=220, zoom=1.6):
    """The plan around the item's pin, as PNG bytes (the pin shows), or
    None when the item isn't on the drawing."""
    import fitz
    pno = p.get("page")
    if not isinstance(pno, int) or not 0 <= pno < doc.page_count:
        return None
    page = doc[pno]
    pt = None
    if p.get("ref"):
        try:
            from . import annotate
            found = annotate.find_annots(page, p["ref"])
            if found:
                r = found[0].rect          # displayed coordinates
                pt = fitz.Point(r.x0 + 8, r.y0 + 8)
        except Exception:                                 # noqa: BLE001
            pt = None
    if pt is None:
        pt = page.rect.tl + (page.rect.br - page.rect.tl) * 0.5
    clip = fitz.Rect(pt.x - w / 2, pt.y - h / 2, pt.x + w / 2, pt.y + h / 2)
    clip = clip & page.rect
    if clip.is_empty:
        return None
    try:
        return page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), clip=clip,
                               annots=True).tobytes("png")
    except Exception:                                     # noqa: BLE001
        log.debug("plan snippet not drawn", exc_info=True)
        return None


def _packet_items(doc, items):
    """The items as a packet carries them: fields, the plan snippet,
    photos (smaller) and voice notes, as bytes."""
    names = qa._sheet_names(doc)
    out = []
    for p in items:
        photos = []
        for ref in p.get("photos") or []:
            try:
                raw = fieldpins.get_media(doc, ref["sha"])
                small, mime, _w, _h = fieldpins.shrink_photo(
                    raw, PHOTO_SIDE_PACKET, 78)
                photos.append({"mime": mime, "data": small})
            except Exception:                             # noqa: BLE001
                log.debug("photo left out of the packet", exc_info=True)
        voice = []
        for ref in p.get("voice") or []:
            try:
                voice.append({"mime": ref.get("mime") or "audio/mp4",
                              "secs": ref.get("secs") or 0,
                              "text": ref.get("text") or "",
                              "data": fieldpins.get_media(doc, ref["sha"])})
            except Exception:                             # noqa: BLE001
                log.debug("voice note left out of the packet", exc_info=True)
        pg = p.get("page")
        out.append({
            "id": p["id"], "description": p.get("description", ""),
            "location": p.get("location", ""), "trade": p.get("trade", ""),
            "due": p.get("due", ""), "priority": p.get("priority", ""),
            "status": qa.STATUS_LABEL.get(p["status"], p["status"]),
            "sheet": names.get(pg) or ("" if pg is None else
                                       f"Page {pg + 1}"),
            "plan": plan_png(doc, p), "photos": photos, "voice": voice})
    return out


def _record(doc, packet):
    data = qa.read(doc)
    data.setdefault("packets", []).append(packet)
    qa.write(doc, data)


def packets(doc):
    return list(qa.read(doc).get("packets") or [])


# ---- 2. the packet file --------------------------------------------------------

def make(doc, out, assignee="", gc="", gc_email="", project="", ids=None,
         token=None, lang="en"):
    """Write one sub's packet (.html) to `out`, in English, Spanish (lang
    "es", Dec 21) or French ("fr", Dec 22). Returns {"out", "items",
    "token", "bytes"}."""
    items = items_for(doc, assignee, ids)
    if not items:
        raise PacketError(f"{assignee or 'This sub'} has no open punch "
                          "items.")
    token = token or secrets.token_urlsafe(12)
    body = render_html(_packet_items(doc, items), token=token,
                       sub=assignee, gc=gc, gc_email=gc_email,
                       project=project, lang=lang)
    raw = body.encode("utf-8")
    if len(raw) > MAX_PACKET:
        raise PacketError("That packet would be over 24 MB (too many "
                          "photos or voice notes for an email). Send fewer "
                          "items at a time.")
    with open(out, "wb") as f:
        f.write(raw)
    _record(doc, {"token": token, "sub": assignee, "via": "file",
                  "lang": lang if lang in WORDS else "en",
                  "items": [p["id"] for p in items], "sent": _now(),
                  "opened": "", "viewed": {}, "replied": ""})
    return {"out": out, "items": len(items), "token": token,
            "bytes": len(raw)}

# The packet's own words (Dec 21: Spanish for Spanish-speaking crews; Dec
# 22: French, for Canada). The
# sub reads the packet, so it is in the language picked when it is made,
# whatever language QuantiSheet's screens are in.
WORDS = {
    "en": {
        "html": "en", "title": "Punch list", "for": "Punch list for {sub}",
        "you": "you", "items1": "{n} item from {gc}",
        "itemsN": "{n} items from {gc}", "the_gc": "the general contractor",
        "how": "Tick each item when it's fixed, add a note or a photo, then "
               "tap <b>Send Back</b> at the bottom. Your answers stay on this "
               "device until you send them; no account is needed.",
        "nojs": "To answer, open this file in a web browser (Chrome, Edge, "
                "Safari on a computer), or use the Email about this item "
                "links.",
        "due": "due {d}", "where": "Where it is on the plan",
        "done": "Done - ready for the GC to check",
        "note": "Note for the GC (what you did, or why it isn't done yet)",
        "addph": "Add a photo of the fix", "email": "Email about this item",
        "send": "Send Back", "about": "About {id}: {d}",
        "ask": "Done? Yes / Not yet\nNote:\n",
        "status": {},
        "priority": {"low": "Low", "high": "High", "safety": "Safety"},
        "keep": "This browser can't keep your answers if you close the page "
                "- send them back before you close it.",
        "six": "Six photos per item at most.",
        "badpic": "That picture couldn't be read.",
        "reply": "Punch list reply", "from": "Punch list reply from {sub} "
                                             "for {project}",
        "us": "us", "sent": "Sent. Thank you.",
        "saved": "Saved {name}. Attach it to an email{to} - that is your "
                 "reply.", "to": " to {email}",
        "mailsub": "Punch list reply - {project}",
        "mailbody": "Our punch list reply is attached ({name}).",
    },
    "es": {
        "html": "es", "title": "Lista de pendientes",
        "for": "Lista de pendientes para {sub}", "you": "usted",
        "items1": "{n} pendiente de {gc}", "itemsN": "{n} pendientes de {gc}",
        "the_gc": "el contratista general",
        "how": "Marque cada pendiente cuando esté arreglado, agregue una nota "
               "o una foto y luego toque <b>Enviar respuesta</b> abajo. Sus "
               "respuestas se quedan en este dispositivo hasta que las "
               "envíe; no necesita cuenta.",
        "nojs": "Para responder, abra este archivo en un navegador web "
                "(Chrome, Edge, Safari en una computadora), o use los "
                "enlaces Escribir sobre este pendiente.",
        "due": "vence {d}", "where": "Dónde está en el plano",
        "done": "Listo: el contratista general puede revisarlo",
        "note": "Nota para el contratista general (qué hizo, o por qué "
                "todavía no está listo)",
        "addph": "Agregar una foto del arreglo",
        "email": "Escribir sobre este pendiente",
        "send": "Enviar respuesta", "about": "Sobre {id}: {d}",
        "ask": "¿Listo? Sí / Todavía no\nNota:\n",
        "status": {"open": "abierto", "ready": "listo para revisar",
                   "ready for review": "listo para revisar",
                   "closed": "cerrado", "void": "anulado"},
        "priority": {"low": "Baja", "high": "Alta", "safety": "Seguridad"},
        "keep": "Este navegador no puede guardar sus respuestas si cierra la "
                "página: envíelas antes de cerrarla.",
        "six": "Seis fotos por pendiente como máximo.",
        "badpic": "No se pudo leer esa imagen.",
        "reply": "Respuesta a la lista de pendientes",
        "from": "Respuesta a la lista de pendientes de {sub} para {project}",
        "us": "nosotros", "sent": "Enviado. Gracias.",
        "saved": "Se guardó {name}. Adjúntelo a un correo{to}: esa es su "
                 "respuesta.", "to": " para {email}",
        "mailsub": "Respuesta a la lista de pendientes - {project}",
        "mailbody": "Adjuntamos nuestra respuesta a la lista de pendientes "
                    "({name}).",
    },
    "fr": {
        "html": "fr", "title": "Liste de déficiences",
        "for": "Liste de déficiences pour {sub}", "you": "vous",
        "items1": "{n} déficience de {gc}", "itemsN": "{n} déficiences de {gc}",
        "the_gc": "l'entrepreneur général",
        "how": "Cochez chaque déficience une fois corrigée, ajoutez une note "
               "ou une photo, puis touchez <b>Renvoyer</b> en bas. Vos "
               "réponses restent sur cet appareil jusqu'à leur envoi; aucun "
               "compte n'est nécessaire.",
        "nojs": "Pour répondre, ouvrez ce fichier dans un navigateur Web "
                "(Chrome, Edge, Safari sur un ordinateur), ou utilisez les "
                "liens Écrire au sujet de cette déficience.",
        "due": "échéance {d}", "where": "Où elle se trouve sur le plan",
        "done": "Terminé : prêt pour la vérification de l'entrepreneur "
                "général",
        "note": "Note pour l'entrepreneur général (ce que vous avez fait, ou "
                "pourquoi ce n'est pas encore terminé)",
        "addph": "Ajouter une photo de la correction",
        "email": "Écrire au sujet de cette déficience",
        "send": "Renvoyer", "about": "Au sujet de {id} : {d}",
        "ask": "Terminé? Oui / Pas encore\nNote :\n",
        "status": {"open": "ouverte", "ready": "prête pour vérification",
                   "ready for review": "prête pour vérification",
                   "closed": "fermée", "void": "annulée"},
        "priority": {"low": "Basse", "high": "Élevée", "safety": "Sécurité"},
        "keep": "Ce navigateur ne peut pas garder vos réponses si vous fermez "
                "la page : renvoyez-les avant de la fermer.",
        "six": "Six photos par déficience au maximum.",
        "badpic": "Cette image n'a pas pu être lue.",
        "reply": "Réponse à la liste de déficiences",
        "from": "Réponse à la liste de déficiences de {sub} pour {project}",
        "us": "nous", "sent": "Envoyé. Merci.",
        "saved": "{name} enregistré. Joignez-le à un courriel{to} : c'est "
                 "votre réponse.", "to": " à {email}",
        "mailsub": "Réponse à la liste de déficiences - {project}",
        "mailbody": "Notre réponse à la liste de déficiences est jointe "
                    "({name}).",
    },
}
PACKET_LANGS = (("en", "English"), ("es", "Español"), ("fr", "Français"))


def words(lang):
    return WORDS.get(lang if lang in WORDS else "en")


def _data_url(mime, data):
    return f"data:{mime};base64,{_b64(data)}"


_CSS = """
:root{--bg:#f4f5f7;--card:#fff;--text:#16181d;--muted:#5f6470;--line:#e2e4e9;--accent:#b3261e;--ok:#12865a}
@media (prefers-color-scheme:dark){:root{--bg:#1b1c1f;--card:#232428;--text:#e8e9ec;--muted:#9a9da6;--line:#3a3c43;--accent:#f2665c;--ok:#3fb27f}}
*{box-sizing:border-box}body{margin:0;font:16px/1.45 -apple-system,'Segoe UI',Roboto,sans-serif;background:var(--bg);color:var(--text)}
main{max-width:760px;margin:0 auto;padding:18px 14px 90px}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px 18px;margin-bottom:14px}
h1{font-size:22px;margin:0 0 4px}.muted{color:var(--muted)}
.item h2{font-size:18px;margin:0 0 6px}.tag{display:inline-block;border:1px solid currentColor;border-radius:10px;padding:0 8px;font-size:12px;font-weight:600;margin-left:6px}
.facts{display:flex;flex-wrap:wrap;gap:6px 16px;font-size:14px;color:var(--muted);margin:4px 0 8px}
img.plan{width:100%;border:1px solid var(--line);border-radius:10px;display:block;margin:6px 0}
.photos{display:flex;gap:8px;flex-wrap:wrap;margin:6px 0}.photos img{width:31%;min-width:96px;border-radius:8px;border:1px solid var(--line)}
audio{width:100%;margin:4px 0}.vt{font-size:14px;color:var(--muted);margin:0 0 6px}
.done{display:flex;gap:10px;align-items:center;font-weight:600;margin-top:10px;font-size:17px}
.done input{width:26px;height:26px}
textarea{width:100%;font:inherit;color:var(--text);background:var(--card);border:1px solid var(--line);border-radius:10px;padding:9px 11px;min-height:64px;margin-top:8px}
.btn{display:inline-block;border:1px solid var(--line);border-radius:10px;padding:9px 14px;font:600 15px inherit;background:var(--card);color:var(--text);cursor:pointer;margin-top:8px;text-decoration:none}
.mine{display:flex;gap:6px;flex-wrap:wrap;margin-top:6px}.mine img{width:84px;height:84px;object-fit:cover;border-radius:8px}
.bar{position:fixed;left:0;right:0;bottom:0;background:var(--card);border-top:1px solid var(--line);padding:10px 14px;display:flex;gap:10px;align-items:center;justify-content:center}
.bar .send{border:0;border-radius:12px;padding:12px 22px;font:600 17px inherit;background:var(--accent);color:#fff;cursor:pointer}
.js{display:none}body.hasjs .js{display:block}body.hasjs .nojs{display:none}
.ok{color:var(--ok)}
"""

_JS = r"""
(function(){
"use strict";
document.body.classList.add("hasjs");
var P = JSON.parse(document.getElementById("qsPacket").textContent);
var T = P.t || {};
function fmt(t, o){ return String(t || "").replace(/\{(\w+)\}/g, function(_m, k){ return o[k] == null ? "" : o[k]; }); }
var KEY = "qsPunch:" + P.token;
var S = {};
try { S = JSON.parse(localStorage.getItem(KEY) || "{}"); } catch (e) { S = {}; }
S.items = S.items || {}; S.viewed = S.viewed || {};
var now = function(){ var d = new Date(); return new Date(d - d.getTimezoneOffset()*60000).toISOString().slice(0,16); };
if (!S.opened) S.opened = now();
S.last = now();
function keep(){ try { localStorage.setItem(KEY, JSON.stringify(S)); } catch (e) { msg(T.keep); } }
function msg(t){ var m = document.getElementById("msg"); if (m) m.textContent = t; }
keep();
// an item counts as looked at once half of it has been on screen
if ("IntersectionObserver" in window) {
  var io = new IntersectionObserver(function(es){ es.forEach(function(e){
    if (e.isIntersecting && !S.viewed[e.target.dataset.id]) { S.viewed[e.target.dataset.id] = now(); keep(); }
  }); }, {threshold: 0.5});
  document.querySelectorAll(".item").forEach(function(el){ io.observe(el); });
}
function st(id){ return S.items[id] || (S.items[id] = {done:false, note:"", photos:[]}); }
function shrink(file){ return new Promise(function(ok, bad){
  var img = new Image(), url = URL.createObjectURL(file);
  img.onload = function(){ var k = Math.min(1, 1280/Math.max(img.width, img.height));
    var c = document.createElement("canvas"); c.width = Math.round(img.width*k); c.height = Math.round(img.height*k);
    c.getContext("2d").drawImage(img, 0, 0, c.width, c.height); URL.revokeObjectURL(url); ok(c.toDataURL("image/jpeg", 0.8)); };
  img.onerror = function(){ URL.revokeObjectURL(url); bad(new Error(T.badpic)); };
  img.src = url; }); }
function draw(id){
  var box = document.querySelector('.item[data-id="'+id+'"]'), s = st(id);
  box.querySelector(".donebox").checked = !!s.done;
  box.querySelector("textarea").value = s.note || "";
  // built as elements, and only our own JPEG data: a value planted in
  // this browser's storage can't add markup (Dec 12 audit)
  var mine = box.querySelector(".mine"); mine.textContent = "";
  s.photos.forEach(function(u){ if (typeof u === "string" && u.indexOf("data:image/jpeg;base64,") === 0) {
    var im = document.createElement("img"); im.alt = ""; im.src = u; mine.appendChild(im); } });
}
document.querySelectorAll(".item").forEach(function(box){
  var id = box.dataset.id;
  box.querySelector(".donebox").onchange = function(e){ st(id).done = e.target.checked; st(id).at = now(); keep(); };
  box.querySelector("textarea").oninput = function(e){ st(id).note = e.target.value; st(id).at = now(); keep(); };
  var inp = box.querySelector("input[type=file]");
  box.querySelector(".addph").onclick = function(){ inp.click(); };
  inp.onchange = async function(){
    for (var i = 0; i < inp.files.length; i++) {
      if (st(id).photos.length >= 6) { msg(T.six); break; }
      try { st(id).photos.push(await shrink(inp.files[i])); } catch (e) { msg(e.message); }
    }
    st(id).at = now(); inp.value = ""; keep(); draw(id);
  };
  draw(id);
});
document.getElementById("send").onclick = async function(){
  var reply = {kind: "quantisheet-punch-reply", v: 1, token: P.token, sub: P.sub, project: P.project,
               opened: S.opened, last: now(), viewed: S.viewed, items: S.items};
  var name = "Punch reply - " + (P.sub || "sub").replace(/[^A-Za-z0-9 ._-]+/g, "_") + " - " + now().slice(0,10) + ".qspunch";
  var blob = new Blob([JSON.stringify(reply)], {type: "application/octet-stream"});
  var file = null; try { file = new File([blob], name, {type: "application/octet-stream"}); } catch (e) { file = null; }
  if (file && navigator.canShare && navigator.canShare({files: [file]})) {
    try { await navigator.share({files: [file], title: T.reply, text: fmt(T.from, {sub: P.sub || T.us, project: P.project})}); msg(T.sent); return; }
    catch (e) { if (e && e.name === "AbortError") return; }
  }
  var a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = name;
  document.body.appendChild(a); a.click(); a.remove();
  msg(fmt(T.saved, {name: name, to: P.gc_email ? fmt(T.to, {email: P.gc_email}) : ""}));
  if (P.gc_email) setTimeout(function(){ location.href = "mailto:" + encodeURIComponent(P.gc_email) +
    "?subject=" + encodeURIComponent(fmt(T.mailsub, {project: P.project})) +
    "&body=" + encodeURIComponent(fmt(T.mailbody, {name: name})); }, 600);
};
})();
"""


def render_html(items, token, sub="", gc="", gc_email="", project="",
                lang="en"):
    """The packet page: plain HTML that shows everything with no script
    (an iPhone's preview), and a script that adds Done, notes, photos
    and Send Back where scripts run. lang: en, es or fr."""
    e = html.escape
    w = words(lang)
    js_words = {k: v for k, v in w.items() if isinstance(v, str)}
    meta = {"token": token, "sub": sub, "gc": gc, "gc_email": gc_email,
            "project": project, "items": [p["id"] for p in items],
            "lang": w["html"], "t": js_words}
    parts = []
    for p in items:
        pr = (p["priority"] or "")
        facts = [x for x in (p["sheet"], p["location"], p["trade"],
                             w["due"].format(d=p["due"]) if p["due"] else "",
                             w["priority"].get(pr, pr.title())
                             if pr not in ("", "normal") else "")
                 if x]
        mail = ""
        if gc_email:
            mail = ("mailto:" + e(gc_email) + "?subject=" +
                    e(_q(f"{p['id']} {p['description'][:60]} - {project}")) +
                    "&body=" + e(_q(w["about"].format(id=p["id"],
                                                      d=p["description"])
                                    + "\n\n" + w["ask"])))
        voice = "".join(
            f'<audio controls preload="none" src="{_data_url(v["mime"], v["data"])}"></audio>'
            + (f'<p class="vt">{e(v["text"])}</p>' if v.get("text") else "")
            for v in p["voice"])
        status = w["status"].get(str(p["status"]).lower(), p["status"])
        parts.append(f"""
<div class="card item" data-id="{e(p['id'])}">
 <h2>{e(p['id'])} · {e(p['description'])}<span class="tag">{e(status)}</span></h2>
 <div class="facts">{''.join(f'<span>{e(x)}</span>' for x in facts)}</div>
 {f'<img class="plan" alt="{e(w["where"])}" src="{_data_url("image/png", p["plan"])}">' if p.get('plan') else ''}
 {('<div class="photos">' + ''.join(f'<img alt="" src="{_data_url(ph["mime"], ph["data"])}">' for ph in p['photos']) + '</div>') if p['photos'] else ''}
 {voice}
 <div class="js">
  <label class="done"><input type="checkbox" class="donebox"> {e(w["done"])}</label>
  <textarea placeholder="{e(w["note"])}"></textarea>
  <button type="button" class="btn addph">{e(w["addph"])}</button><input type="file" accept="image/*" capture="environment" multiple hidden>
  <div class="mine"></div>
 </div>
 {f'<a class="btn nojs" href="{mail}">{e(w["email"])}</a>' if mail else ''}
</div>""")
    n = len(items)
    count = (w["items1"] if n == 1 else w["itemsN"]).format(
        n=n, gc=e(gc or w["the_gc"]))
    return f"""<!doctype html>
<html lang="{w['html']}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(w['title'])} - {e(sub)} - {e(project)}</title>
<style>{_CSS}</style></head>
<body><main>
<div class="card"><div class="muted">{e(project)}</div>
<h1>{e(w['for'].format(sub=sub or w['you']))}</h1>
<div class="muted">{count}{(' · ' + e(gc_email)) if gc_email else ''}</div>
<p class="js">{w['how']}</p>
<p class="nojs muted">{e(w['nojs'])}</p>
</div>
{''.join(parts)}
<div class="card muted" id="msg" role="status"></div>
</main>
<div class="bar js"><button type="button" class="send" id="send">{e(w['send'])}</button></div>
<script type="application/json" id="qsPacket">{_json_script(meta)}</script>
<script>{_JS}</script>
</body></html>"""


def _q(s):
    from urllib.parse import quote
    return quote(s, safe="")


def _json_script(obj):
    return json.dumps(obj).replace("<", "\\u003c").replace(">", "\\u003e")


# ---- replies -------------------------------------------------------------------

def _packet(data, token):
    for pk in data.get("packets") or []:
        if pk.get("token") == token:
            return pk
    return None


def _photo_bytes(u):
    if not isinstance(u, str) or not u.startswith("data:image/"):
        return None
    try:
        return base64.b64decode(u.split(",", 1)[1])
    except Exception:                                     # noqa: BLE001
        return None


def take_reply(doc, raw):
    """Read a sub's reply (.qspunch) into the punch list: each item's
    note and photos are added as the sub's reply, an item the sub says
    is done goes to Ready for review, and when they opened the packet and
    looked at each item is kept. Returns {"items", "done", "photos",
    "sub"}."""
    if isinstance(raw, (bytes, bytearray)):
        if len(raw) > MAX_REPLY:
            raise PacketError("That reply file is too big.")
        try:
            raw = json.loads(bytes(raw).decode("utf-8"))
        except ValueError:
            raise PacketError("That isn't a punch list reply file.")
    if not isinstance(raw, dict) or raw.get("kind") != KIND:
        raise PacketError("That isn't a punch list reply file.")
    data = qa.read(doc)
    pk = _packet(data, str(raw.get("token") or ""))
    if pk is None:
        raise PacketError("That reply is for a punch packet that wasn't "
                          "sent from this PDF.")
    return _apply(doc, pk["token"], raw, via="file")


def _apply(doc, token, raw, via):
    """Apply a reply ({"opened", "last", "viewed", "items"}) from packet
    `token`."""
    data = qa.read(doc)
    pk = _packet(data, token)
    sub = pk.get("sub") or raw.get("sub") or "Sub"
    allowed = set(pk.get("items") or [])
    if raw.get("opened") and not pk.get("opened"):
        pk["opened"] = str(raw["opened"])[:16]
    if raw.get("last"):
        pk["last"] = str(raw["last"])[:16]
    seen = pk.setdefault("viewed", {})
    for k, v in (raw.get("viewed") or {}).items():
        if k in allowed and v and not seen.get(k):
            seen[k] = str(v)[:16]
    qa.write(doc, data)
    n = done = photos = 0
    for pid, ans in (raw.get("items") or {}).items():
        if pid not in allowed or not isinstance(ans, dict):
            continue
        note = str(ans.get("note") or "").strip()[:4000]
        is_done = bool(ans.get("done"))
        pics = [b for b in (_photo_bytes(u) for u in
                            (ans.get("photos") or [])[:MAX_REPLY_PHOTOS])
                if b]
        if not (note or is_done or pics):
            continue
        at = str(ans.get("at") or raw.get("last") or _now())[:16]
        rid = hashlib.sha1(json.dumps([token, pid, at, note, is_done,
                                       len(pics)]).encode()).hexdigest()[:16]
        refs = []
        for b in pics:
            try:
                refs.append(fieldpins.photo_ref(doc, b, "fix.jpg", sub))
            except fieldpins.FieldPinError:
                log.info("a reply photo couldn't be read")
        d = qa.read(doc)
        p = qa._punch(d, pid)
        have = p.setdefault("replies", [])
        if any(r.get("rid") == rid for r in have):
            continue
        have.append({"rid": rid, "at": at, "who": sub, "done": is_done,
                     "note": note, "photos": refs, "via": via})
        qa._hist(p, f"reply from {sub}" + (" (done)" if is_done else ""),
                 note, by=sub)
        qa.write(doc, d)
        n += 1
        photos += len(refs)
        if is_done and p["status"] == "open":
            qa.set_status(doc, pid, "ready", f"{sub} says it's done" +
                          (f": {note}" if note else ""), by=sub)
            done += 1
    d = qa.read(doc)
    pk = _packet(d, token)
    if n:
        pk["replied"] = _now()
    qa.write(doc, d)
    return {"items": n, "done": done, "photos": photos, "sub": sub}


def seen_text(doc, pid):
    """"Seen Dec 12 9:41" / "Sent, not opened" / "" for an item, from the
    packets it went out in."""
    best = None
    sent = False
    for pk in packets(doc):
        if pid not in (pk.get("items") or []):
            continue
        sent = True
        v = (pk.get("viewed") or {}).get(pid)
        if v and (best is None or v < best):
            best = v
    if best:
        try:
            t = _dt.datetime.fromisoformat(best)
            return "Seen " + t.strftime("%b %d %I:%M %p").replace(" 0", " ")
        except ValueError:
            return "Seen " + best
    return "Sent, not opened" if sent else ""


# ---- 1. a link on your own relay -------------------------------------------------

def post_to_hub(doc, client, assignee="", gc="", gc_email="", project="",
                ids=None, lang="en"):
    """Put one sub's items on the relay's hub as a no-login link. Returns
    {"token", "link", "items"} (link is the page's path; the caller adds
    the relay's web address)."""
    items = items_for(doc, assignee, ids)
    if not items:
        raise PacketError(f"{assignee or 'This sub'} has no open punch "
                          "items.")
    rows = []
    for p in _packet_items(doc, items):
        rows.append({k: p[k] for k in ("id", "description", "location",
                                       "trade", "due", "priority", "status",
                                       "sheet")} |
                    {"plan": _b64(p["plan"]) if p.get("plan") else "",
                     "photos": [_b64(x["data"]) for x in p["photos"]],
                     "voice": [{"mime": v["mime"], "secs": v["secs"],
                                "text": v["text"], "data": _b64(v["data"])}
                               for v in p["voice"]]})
    got = client.call("pk.post", sub=assignee, gc=gc, gc_email=gc_email,
                      project=project, items=rows)
    link = got.get("link", "")
    if lang in ("es", "fr") and link:    # the page's words in Spanish/French
        link += ("&" if "?" in link else "?") + "lang=" + lang
    _record(doc, {"token": got["token"], "sub": assignee, "via": "relay",
                  "lang": lang if lang in WORDS else "en",
                  "items": [p["id"] for p in items], "sent": _now(),
                  "link": link, "opened": "", "viewed": {},
                  "replied": ""})
    return {"token": got["token"], "link": link, "items": len(items)}


def check_hub(doc, client):
    """Bring the relay's read receipts and replies into the punch list.
    Returns {"packets", "items", "done", "photos", "opened"}."""
    toks = [pk["token"] for pk in packets(doc) if pk.get("via") == "relay"]
    if not toks:
        return {"packets": 0, "items": 0, "done": 0, "photos": 0,
                "opened": 0}
    got = client.call("pk.status", tokens=toks)
    tot = {"packets": 0, "items": 0, "done": 0, "photos": 0, "opened": 0}
    for st in got.get("packets") or []:
        tok = st.get("token")
        if tok not in toks:
            continue
        tot["packets"] += 1
        if st.get("opened"):
            tot["opened"] += 1
        items = {}
        mine = _packet(qa.read(doc), tok) or {}
        got_at = mine.get("got") or {}
        for pid, ans in (st.get("responses") or {}).items():
            if got_at.get(pid) == ans.get("at"):
                continue                 # already brought in
            got_at[pid] = ans.get("at")
            pics = []
            for sha in (ans.get("photos") or [])[:MAX_REPLY_PHOTOS]:
                if not re.fullmatch(r"[0-9a-f]{64}", str(sha)):
                    continue
                try:
                    b = base64.b64decode(client.call(
                        "pk.media", token=tok, sha=sha)["data"])
                    pics.append("data:image/jpeg;base64," + _b64(b))
                except Exception:                         # noqa: BLE001
                    log.info("reply photo %s not fetched", sha[:8])
            items[pid] = {"done": ans.get("done"), "note": ans.get("note"),
                          "at": _local(ans.get("at")), "photos": pics}
        r = _apply(doc, tok, {"opened": _local(st.get("opened")),
                              "last": _local(st.get("last")),
                              "viewed": {k: _local(v) for k, v in
                                         (st.get("viewed") or {}).items()},
                              "items": items}, via="relay")
        for k in ("items", "done", "photos"):
            tot[k] += r[k]
        d = qa.read(doc)
        pk = _packet(d, tok)
        pk["got"] = got_at
        qa.write(doc, d)
    return tot
