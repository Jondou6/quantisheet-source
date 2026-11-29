"""Builds a small, valid compound file shaped like a saved Outlook email
(.msg) with attachments, for tests. Made-up content only."""
import struct

END, FREE, FATSECT = 0xFFFFFFFE, 0xFFFFFFFF, 0xFFFFFFFD
SEC, MINI, CUTOFF = 512, 64, 4096


def build(attachments, unicode_names=True, extra_top=()):
    """attachments: [(long name, short name, bytes or None)]."""
    entries = [{"name": "Root Entry", "type": 5, "kids": []}]

    def add(parent, name, kind, data=None):
        entries.append({"name": name, "type": kind, "kids": [],
                        "data": data})
        entries[parent]["kids"].append(len(entries) - 1)
        return len(entries) - 1

    add(0, "__properties_version1.0", 2, b"\0" * 32)
    add(0, "__substg1.0_0037001F", 2, "Made-up subject".encode("utf-16-le"))
    for name, data in extra_top:
        add(0, name, 2, data)
    for n, (long_name, short_name, data) in enumerate(attachments):
        st = add(0, f"__attach_version1.0_#{n:08X}", 1)
        if unicode_names:
            add(st, "__substg1.0_3707001F", 2,
                long_name.encode("utf-16-le"))
            add(st, "__substg1.0_3704001F", 2,
                short_name.encode("utf-16-le"))
        else:
            add(st, "__substg1.0_3704001E", 2, short_name.encode("cp1252"))
        if data is not None:
            add(st, "__substg1.0_37010102", 2, data)
        else:                           # an attached email: a storage
            add(st, "__substg1.0_3701000D", 1)
    # children as a chain: child -> first, then right -> next
    for e in entries:
        e.update(left=FREE, right=FREE, child=FREE, start=END, size=0)
    for e in entries:
        k = e["kids"]
        if k:
            e["child"] = k[0]
            for a, b in zip(k, k[1:]):
                entries[a]["right"] = b
    # small streams into the mini stream
    mini, minifat = b"", []
    for e in entries:
        d = e.get("data")
        if e["type"] == 2 and d is not None and len(d) < CUTOFF:
            e["size"] = len(d)
            if d:
                first = len(minifat)
                n = -(-len(d) // MINI)
                minifat += list(range(first + 1, first + n)) + [END]
                mini += d + b"\0" * (n * MINI - len(d))
                e["start"] = first
    sectors, fat = [], []

    def put(data):
        first = len(sectors)
        n = max(1, -(-len(data) // SEC))
        for i in range(n):
            sectors.append(data[i * SEC:(i + 1) * SEC].ljust(SEC, b"\0"))
            fat.append(first + i + 1 if i + 1 < n else END)
        return first

    n_dir = -(-len(entries) // 4)
    dir_start = len(sectors)
    for i in range(n_dir):
        sectors.append(None)
        fat.append(dir_start + i + 1 if i + 1 < n_dir else END)
    mf = struct.pack(f"<{len(minifat)}I", *minifat)
    mf += struct.pack("<I", FREE) * (-len(minifat) % (SEC // 4))
    minifat_start = put(mf) if minifat else END
    n_minifat = -(-len(mf) // SEC) if minifat else 0
    if mini:
        entries[0]["start"] = put(mini)
        entries[0]["size"] = len(mini)
    for e in entries:
        d = e.get("data")
        if e["type"] == 2 and d is not None and len(d) >= CUTOFF:
            e["start"], e["size"] = put(d), len(d)
    # the FAT's own sectors
    n_fat = 1
    while (len(sectors) + n_fat) > n_fat * (SEC // 4):
        n_fat += 1
    fat_start = len(sectors)
    for i in range(n_fat):
        sectors.append(None)
        fat.append(FATSECT)
    fat += [FREE] * (n_fat * (SEC // 4) - len(fat))
    raw = struct.pack(f"<{len(fat)}I", *fat)
    for i in range(n_fat):
        sectors[fat_start + i] = raw[i * SEC:(i + 1) * SEC]
    d = b""
    for e in entries:
        name = (e["name"] + "\0").encode("utf-16-le")
        d += name.ljust(64, b"\0") + struct.pack(
            "<HBBIII", len(name), e["type"], 1, e["left"], e["right"],
            e["child"]) + b"\0" * 36 + struct.pack("<IQ", e["start"],
                                                   e["size"])
    d = d.ljust(n_dir * SEC, b"\0")
    for i in range(n_dir):
        sectors[dir_start + i] = d[i * SEC:(i + 1) * SEC]
    assert n_fat <= 109
    head = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 16 + struct.pack(
        "<HHHHH", 0x3E, 3, 0xFFFE, 9, 6) + b"\0" * 6 + struct.pack(
        "<IIIIIIIII", 0, n_fat, dir_start, 0, CUTOFF, minifat_start,
        n_minifat, END, 0)
    difat = [fat_start + i for i in range(n_fat)]
    head += struct.pack("<109I", *(difat + [FREE] * (109 - n_fat)))
    assert len(head) == 512
    return head + b"".join(sectors)
