"""AI Takeoff on the iPhone, iPad and Android apps: the plan before it
draws, its questions, undo by step, sheet and count checks, the second
pass and the measuring rules (Dec 29 2026, gaps 8, 13, 14, 15). The same
logic as the desktop (takeoff_ask.py, sheet_check.py, two_pass.py,
measure_rules.py), reached through webapi.call like the rest of
webapi_auto.py. Store apps only, never the public web files.

    auto_ai_plan      {path, pages, sheet_seconds?}
        the ticked sheets taken off but nothing written: the plan (one
        row per sheet and kind), the questions (each with a picture of
        the space and its outline) and what is held back over the
        person's own takeoff
    auto_ai_draw      {path, out, chosen, answers}
        the ticked rows written, each as its own step; answers: [{i,
        answer ("keep" | "name" | "skip" | "edit"), name?}]
    auto_ai_undo_step {path, out, key}   one step taken off again
    auto_ai_second    {path}             second pass and disagreements
    auto_ai_rules     {}                 the measuring rules
    auto_ai_rule_set  {rule, value}      change one with a choice

On a phone or tablet the questions are answered on the list before
drawing (the window can't stop half-way through one call), with a
picture of each space; its outline can be fixed after with Edit.
"""
import base64
import logging
import time

from . import webapi_auto as wa

log = logging.getLogger(__name__)
_S = wa._S


def _thumb(doc, mark, zoom=1.5):
    """(png base64, outline points in the picture) for a space."""
    import fitz
    p, _k, pl = mark
    page = doc[p]
    pts = [fitz.Point(x, y) * page.rotation_matrix
           for x, y in pl.get("pts") or ()]
    if not pts:
        return None, []
    r = fitz.Rect(pts[0], pts[0])
    for q in pts[1:]:
        r |= q
    pad = max(r.width, r.height) * 0.4 + 20
    clip = (r + (-pad, -pad, pad, pad)) & page.rect
    try:
        pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), clip=clip,
                              annots=False, alpha=False)
    except Exception:                                    # noqa: BLE001
        return None, []
    img = base64.b64encode(pix.tobytes("png")).decode()
    out = [[round((q.x - clip.x0) * zoom, 1),
            round((q.y - clip.y0) * zoom, 1)] for q in pts]
    return img, out


def _plan_row(s):
    return {"key": s["key"], "page": s["page"], "sheet": s["sheet"],
            "kind": s["kind"], "title": s["title"], "what": s["what"],
            "n": s["n"], "unsure": s["unsure"]}


def auto_ai_plan(path, pages=None, sheet_seconds=None, standard=None):
    """Take off the ticked sheets and show what was found; nothing is
    written yet."""
    import fitz
    from . import aitakeoff as ait, measure_rules, takeoff_ask
    doc = wa._job(path)
    _use_standard(doc, standard)
    rows = _S.get("ai_rows")
    if not rows or _S.get("ai_pages") != doc.page_count:
        rows = ait.plan_set(doc)
        _S["ai_rows"] = rows
        _S["ai_pages"] = doc.page_count
    want = set(wa._pages(doc, pages))
    rows = [dict(r, engines=r["engines"] if r["page"] in want else [])
            for r in rows]
    if not any(r["engines"] for r in rows):
        raise ValueError("Tick at least one sheet to take off.")
    work = fitz.open("pdf", doc.tobytes())
    ait.strip_ai_marks(work)
    t0 = time.time()

    def step(k, n, text):
        return wa.tick(f"{text} (step {min(k, n)} of {n})")
    try:
        res = ait.run(work, rows, step, sheet_time_limit=sheet_seconds)
    finally:
        work.close()
    try:
        measure_rules.stamp(res, doc)
    except Exception:                                     # noqa: BLE001
        log.warning("measuring rules not stamped", exc_info=True)
    prep = prepare(doc, res)
    try:
        new, held = takeoff_ask.guard_own(doc, prep["new"])
    except ImportError:             # no shapely in this copy: not checked
        log.info("own-takeoff guard needs shapely", exc_info=True)
        new, held = prep["new"], []
    steps = takeoff_ask.plan(new, rows)
    qs = takeoff_ask.questions(steps)
    try:                    # a possible cost on each question (gap 8)
        from . import qcost
        qcost.price_questions(doc, qs)
    except Exception:                                     # noqa: BLE001
        log.info("question costs", exc_info=True)
    _S["ai_pending"] = {"rows": rows, "res": res, "steps": steps,
                        "questions": qs, "held": held, "prep": prep,
                        "pages": doc.page_count}
    out_q = []
    for i, q in enumerate(qs):
        img, outline = _thumb(doc, q["mark"])
        out_q.append({"i": i, "sheet": q["sheet"], "page": q["page"],
                      "group": q["group"], "value": q["value"],
                      "unit": q["unit"], "why": q["why"], "img": img,
                      "outline": outline, "cost": q.get("cost")})
    return {"plan": [_plan_row(s) for s in steps], "questions": out_q,
            "held": takeoff_ask.held_text(held),
            "seconds": round(time.time() - t0, 1)}


def prepare(doc, res):
    """What the desktop does to a run's marks before drawing: names used
    before, zones, pencil (dashed with the AI badge), nothing already on
    the drawing again. {"scales", "new", "repeats", "renamed", "zdrop",
    "kept"}."""
    from . import aitakeoff as ait
    scales = [(p, "set_scale", {"ppu": ppu, "unit": unit, "name": label})
              for p, label, ppu, unit in res["scales"]]
    renamed = {}
    try:
        from . import name_memory
        renamed = name_memory.rename_marks(res["marks"])
        name_memory.rename_result(res, renamed)
    except Exception:                                     # noqa: BLE001
        log.debug("name memory not applied", exc_info=True)
    res["renamed"] = renamed
    zdrop = []
    try:
        from . import zones
        res["marks"], zdrop = zones.filter_marks(doc, res["marks"])
        zones.filter_result(doc, res, zdrop)
    except Exception:                                     # noqa: BLE001
        log.debug("zones not applied", exc_info=True)
    res["zoned_out"] = len(zdrop)
    drawn = ait.pencil(res["marks"])
    repeats = 0
    try:
        from . import rerun
        sp = rerun.split(doc, drawn)
        repeats = len(sp["previous"])
        drawn = sp["new"] + sp["other"]
    except Exception:                                     # noqa: BLE001
        log.debug("rerun split not applied", exc_info=True)
    new, dup = ait.skip_repeats(doc, drawn)
    kept = 0
    try:
        from . import rerun
        kept = len(rerun.carry_decisions(_S.get("ai_res"), res)["locked"])
    except Exception:                                     # noqa: BLE001
        log.debug("earlier decisions not carried", exc_info=True)
    return {"scales": scales, "new": new, "repeats": repeats + dup,
            "renamed": renamed, "zdrop": zdrop, "kept": kept}


def _apply_step(doc, marks):
    """Write marks; returns (how many, [op id]) so the step can be taken
    off again."""
    from . import annotate
    n, ids = 0, []
    for p, kind, payload in marks:
        op = annotate.new_op(kind, p, **payload)
        try:
            if annotate.apply_op(doc, op, fresh=True):
                n += 1
                ids.append((p, op["id"]))
        except Exception:                                 # noqa: BLE001
            log.exception("auto takeoff: %s on page %s not added", kind, p)
    return n, ids


def auto_ai_draw(path, out, chosen=None, answers=None):
    """Write the ticked rows of the plan, each as its own step, with the
    answers to the questions."""
    from . import ai_quantities, aitakeoff as ait, assemblies, \
        measure_rules, review_queue, sheet_check, takeoff_ask
    pend = _S.get("ai_pending")
    doc = wa._job(path)
    if not pend or pend["pages"] != doc.page_count:
        raise ValueError("Take off the sheets again first (2.).")
    steps, qs = pend["steps"], pend["questions"]
    keys = {s["key"] for s in steps}
    chosen = keys if chosen is None else {k for k in chosen if k in keys}
    for a in answers or []:
        if not isinstance(a, dict) or not isinstance(a.get("i"), int) or \
                not 0 <= a["i"] < len(qs):
            continue
        try:
            takeoff_ask.answer(qs[a["i"]], str(a.get("answer") or "keep"),
                               wa._name(a.get("name")))
        except ValueError:
            continue
    takeoff_ask.answer_rest(qs, "keep")
    prep, res, rows = pend["prep"], pend["res"], pend["rows"]
    n_sc, _ids = _apply_step(doc, prep["scales"])
    drawn_steps = []
    n = 0
    for (label, ms), s in zip(takeoff_ask.draw_list(steps, chosen, qs),
                              [s for s in steps if s["key"] in chosen]):
        k, ids = _apply_step(doc, ms)
        n += k
        drawn_steps.append({"key": s["key"], "label": label, "n": k,
                            "ids": ids})
    for a in res["assemblies"].values():
        assemblies.set_job_assembly(doc, a)
    took = [r["page"] for r in rows if r.get("engines")]
    stored = 0
    try:
        stored = ai_quantities.store(doc, res, took)
    except Exception:                                     # noqa: BLE001
        log.warning("AI quantities not stored", exc_info=True)
    _S["ai_res"] = res
    _S["ai_took"] = took
    _S["ai_steps"] = {d["key"]: d for d in drawn_steps}
    _S.pop("ai_pending", None)
    unit = next((r["scale"][2] for r in rows if r["scale"]), "ft")
    extra = []
    try:
        extra += sheet_check.report(rows, res, doc)
    except Exception:                                     # noqa: BLE001
        log.warning("sheet check", exc_info=True)
    held = takeoff_ask.held_text(pend["held"])
    if held:
        extra.append(held)
    extra += measure_rules.summary_lines(res)
    try:
        measure_rules.write_linesources(doc, res)
    except Exception:                                     # noqa: BLE001
        log.info("line sources", exc_info=True)
    try:
        waiting = len(review_queue.build(doc, res))
    except Exception:                                     # noqa: BLE001
        waiting = 0
    stopped = "Stopped before the end." in res.get("problems", [])
    summary = ait.summary_text(rows, res, unit) + (
        "\n\n" + "\n".join(extra) if extra else "")
    return wa._save(doc, out, added=n, scales=n_sc,
                    repeats=prep["repeats"], stored=stored, stopped=stopped,
                    waiting=waiting, decisions_kept=prep["kept"],
                    zoned_out=len(prep["zdrop"]),
                    renamed=len(prep["renamed"]), held=len(pend["held"]),
                    skipped=sum(1 for q in qs if q["answer"] == "skip"),
                    summary=summary,
                    steps=[{k: v for k, v in d.items() if k != "ids"}
                           for d in drawn_steps])


def auto_ai_undo_step(path, out, key):
    """Take one drawn step off again (what it added that is still there;
    an item accepted since stays)."""
    from . import annotate
    st = (_S.get("ai_steps") or {}).get(key)
    if not st:
        raise ValueError("That step isn't on the drawing any more.")
    doc = wa._job(path)
    n = 0
    for p, oid in st["ids"]:
        if not 0 <= p < doc.page_count:
            continue
        for a in annotate.iter_annots(doc[p]):
            if annotate.tag_of(a) == oid:
                if annotate.origin(doc, a) == "ai-pending":
                    if annotate.apply_op(doc, annotate.new_op(
                            "delete_annot", p, target=oid)):
                        n += 1
                break
    _S["ai_steps"].pop(key, None)
    return wa._save(doc, out, removed=n, label=st["label"])


def auto_ai_second(path):
    """The second pass on the sheets the last run traced rooms on, and
    the disagreements; they also go into the review list."""
    import fitz
    from . import two_pass
    res = _S.get("ai_res")
    rows = _S.get("ai_rows")
    if not res or not rows:
        raise ValueError("Run AI Takeoff first (2.).")
    doc = wa._job(path)
    took = set(_S.get("ai_took") or ())
    rows = [dict(r, engines=r["engines"] if r["page"] in took else [])
            for r in rows]
    work = fitz.open("pdf", doc.tobytes())
    err = None
    try:
        from . import aitakeoff as ait
        ait.strip_ai_marks(work)
        res_b = two_pass.second_pass(
            work, rows, lambda k, n, t: wa.tick(f"Second pass: {t}"))
    except Exception as e:                               # noqa: BLE001
        log.warning("second pass", exc_info=True)
        res_b, err = None, str(e)
    finally:
        work.close()
    sheets = {r["page"]: r.get("number") or f"page {r['page'] + 1}"
              for r in rows}
    cmp_ = two_pass.compare(res, res_b, sheets=sheets)
    try:                    # a possible cost on each (gap 8 extras)
        from . import qcost
        qcost.price_differ(doc, cmp_["differ"])
    except Exception:                                     # noqa: BLE001
        log.info("disagreement costs", exc_info=True)
    added = two_pass.to_review(res, cmp_["differ"])
    return {"agree": cmp_["agree"], "added": added, "error": err,
            "differ": [{k: d[k] for k in ("kind", "sheet", "page", "item",
                                          "quote", "a", "a_from", "b",
                                          "b_from",
                                          "unit", "off", "question")}
                       | {"cost": d.get("cost")}
                       for d in cmp_["differ"]],
            "lines": two_pass.summary_lines(cmp_)}


def _use_standard(doc, standard):
    """The browser keeps the job's measurement standard with its takeoff
    (gap 31); it is set on the job read here so the run stamps it."""
    from . import measure_standards as ms
    if standard in ms.ids() and ms.get(doc) != standard:
        ms.set(doc, standard)


def auto_ai_rules(path=None, standard=None):
    from . import measure_rules as mr, measure_standards as ms
    cur = standard if standard in ms.ids() else "none"
    if cur == "none" and path:         # a job set on a computer
        try:
            import fitz
            with fitz.open(path) as d:
                cur = ms.get(d)
        except Exception:                                # noqa: BLE001
            cur = "none"
    return {"rules": [{"id": r["id"], "title": r["title"],
                       "text": mr.text(r["id"]),
                       "choices": [{"value": v, "text": w}
                                   for v, w in r.get("choices") or ()],
                       "current": mr.current(r["id"])}
                      for r in mr.RULES],
            "standard": cur,
            "standards": [{"id": s["id"], "name": s["name"],
                           "partial": bool(s["partial"]),
                           "lines": ms.describe(s["id"])[1:]}
                          for s in ms.STANDARDS]}


def auto_ai_rule_set(rule, value, path=None):
    from . import measure_rules as mr
    return {"text": mr.set_choice(rule, value)}


def auto_ai_jobs(path, pages=None, cfg=None):
    """The AI job queue's tickets for the ticked sheets (gaps 41, 37):
    each job's sheets, rules, checker and stop rules, and the stop it
    would make before running (no sheets for it)."""
    from . import ai_queue, aitakeoff as ait
    doc = wa._job(path, [])
    rows = _S.get("ai_rows")
    if not rows or _S.get("ai_pages") != doc.page_count:
        rows = ait.plan_set(doc)
        _S["ai_rows"] = rows
        _S["ai_pages"] = doc.page_count
    want = set(wa._pages(doc, pages))
    rows = [dict(r, engines=r["engines"] if r["page"] in want else [])
            for r in rows]
    base = ai_queue.default_cfg()
    for k, v in (cfg or {}).items():
        if k in base and isinstance(v, dict):
            try:
                base[k]["limit"] = min(100.0, max(1.0, float(
                    v.get("limit", base[k]["limit"]))))
            except (TypeError, ValueError):
                pass
            base[k]["on"] = bool(v.get("on", True))
            base[k]["stop_missing"] = bool(v.get("stop_missing", True))
    out = []
    for j in ai_queue.JOBS:
        t = ai_queue.ticket(j["id"], rows, base)
        out.append({"id": j["id"], "title": j["title"],
                    "sheets": t["sheets"], "text": ai_queue.ticket_text(t),
                    "on": base[j["id"]]["on"], "limit": t["limit"],
                    "stop_missing": t["stop_missing"],
                    "missing": ai_queue.missing(t)})
    return {"jobs": out}


CALLS = {"auto_ai_jobs": auto_ai_jobs, "auto_ai_plan": auto_ai_plan, "auto_ai_draw": auto_ai_draw,
         "auto_ai_undo_step": auto_ai_undo_step,
         "auto_ai_second": auto_ai_second, "auto_ai_rules": auto_ai_rules,
         "auto_ai_rule_set": auto_ai_rule_set}
