"""One-click assemblies on the web (web-assembly.js; Dec 28): the same
oneclick_assembly.py the desktop runs, on the job the page hands over.

    assembly_preview(path, name, mtype, assembly="", waste=None)
    -> {"choices": [names], "assembly": name, "preview": {...}}

The page applies the choice itself (QSTakeoff.priceAs puts the takeoff
group's marks under the assembly's name), so Undo on the page takes it
back; a changed waste comes back in "props" for assembly_keep."""
from . import annotate, oneclick_assembly as oc, webapi


def _refs(doc, name, mtype):
    return [(it["page"], it["ref"]) for it in annotate.takeoff_items(doc)
            if it["group"] == name and it["type"] == mtype]


def assembly_preview(path, name, mtype, assembly="", waste=None):
    doc = webapi._open(path)
    try:
        opts = [a["name"] for a in oc.choices(doc, mtype)]
        pick = assembly if assembly in opts else oc.best(doc, mtype, name)
        refs = _refs(doc, name, mtype)
        a = oc._all(doc).get(pick) or {}
        props = a.get("props") or {}
        try:
            w = None if waste in (None, "") else float(waste)
        except (TypeError, ValueError):
            w = None
        tried = {"Waste": w} if w is not None and "Waste" in props else None
        p = oc.preview(doc, refs, pick, tried) if pick and refs else None
        return {"choices": opts, "assembly": pick or "", "preview": p,
                "waste": (w if tried else props.get("Waste")),
                "saved_waste": props.get("Waste"),
                "has_waste": "Waste" in props, "measurements": len(refs)}
    finally:
        doc.close()


def assembly_keep(path, out, assembly, waste):
    """Save a changed waste into the job's copy of the assembly."""
    doc = webapi._open(path)
    try:
        oc.keep_props(doc, assembly, {"Waste": float(waste)})
        return webapi._save(doc, out)
    finally:
        doc.close()


CALLS = {"assembly_preview": assembly_preview,
         "assembly_keep": assembly_keep}
