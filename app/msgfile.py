"""The attachments in a saved Outlook email (.msg), read directly (Nov
28). Classic Outlook saves and drags emails as .msg - a "compound file":
a little file system inside one file. This reads just enough of it to
list the attachments' names and bytes. No Outlook is needed and nothing
is run.

The file is somebody else's, so every size, count and link in it is
checked: a chain that loops or runs past the file ends the read, and
there are caps on how much is taken.
"""
import struct

MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
END, FREE = 0xFFFFFFFE, 0xFFFFFFFF
MAX_SECTORS = 4_000_000
MAX_ENTRIES = 20000
MAX_ATTACH = 100
MAX_ONE = 2 * 1024 ** 3


class BadFile(ValueError):
    pass


class Compound:
    """Read-only view of a compound file held in memory."""

    def __init__(self, data):
        if len(data) < 512 or data[:8] != MAGIC:
            raise BadFile("not a compound file")
        self.data = data
        (shift, mini_shift) = struct.unpack_from("<HH", data, 0x1E)
        if shift not in (9, 12) or mini_shift != 6:
            raise BadFile("unusual sector size")
        self.size = 1 << shift
        self.mini_size = 1 << mini_shift
        (n_fat, dir_start, _tx, self.cutoff, minifat_start, n_minifat,
         difat_start, n_difat) = struct.unpack_from("<IIIIIIII", data, 0x2C)
        difat = list(struct.unpack_from("<109I", data, 0x4C))
        seen, sec = 0, difat_start
        per = self.size // 4
        while sec not in (END, FREE) and seen < n_difat + 2:
            block = self._sector(sec)
            vals = struct.unpack_from(f"<{per}I", block)
            difat += vals[:-1]
            sec = vals[-1]
            seen += 1
        self.fat = []
        for s in difat:
            if s in (END, FREE):
                continue
            if len(self.fat) > MAX_SECTORS:
                raise BadFile("too large")
            self.fat += struct.unpack_from(f"<{per}I", self._sector(s))
        self.entries = self._directory(dir_start)
        if not self.entries or self.entries[0]["type"] != 5:
            raise BadFile("no root")
        root = self.entries[0]
        self.mini = self._chain(root["start"], root["size"]) \
            if root["size"] else b""
        raw = self._chain(minifat_start, None) if n_minifat else b""
        self.minifat = list(struct.unpack_from(f"<{len(raw) // 4}I", raw))

    def _sector(self, n):
        at = (n + 1) * self.size
        if n > MAX_SECTORS or at + self.size > len(self.data) + self.size:
            raise BadFile("sector outside the file")
        block = self.data[at:at + self.size]
        if len(block) < self.size:
            block += b"\0" * (self.size - len(block))
        return block

    def _chain(self, start, size):
        out, n, sec = [], 0, start
        limit = len(self.data) // self.size + 2
        while sec not in (END, FREE):
            if sec >= len(self.fat) or n > limit:
                raise BadFile("broken chain")
            out.append(self._sector(sec))
            sec = self.fat[sec]
            n += 1
        data = b"".join(out)
        return data if size is None else data[:size]

    def _mini_chain(self, start, size):
        out, n, sec = [], 0, start
        limit = len(self.mini) // self.mini_size + 2
        while sec not in (END, FREE):
            if sec >= len(self.minifat) or n > limit:
                raise BadFile("broken small chain")
            at = sec * self.mini_size
            out.append(self.mini[at:at + self.mini_size])
            sec = self.minifat[sec]
            n += 1
        return b"".join(out)[:size]

    def _directory(self, start):
        raw = self._chain(start, None)
        out = []
        for at in range(0, min(len(raw), MAX_ENTRIES * 128), 128):
            e = raw[at:at + 128]
            if len(e) < 128:
                break
            (nlen, kind) = struct.unpack_from("<HB", e, 64)
            (left, right, child) = struct.unpack_from("<III", e, 68)
            (first,) = struct.unpack_from("<I", e, 116)
            (size,) = struct.unpack_from("<Q", e, 120)
            if self.size == 512:
                size &= 0xFFFFFFFF
            name = e[:max(0, min(nlen, 64) - 2)].decode("utf-16-le",
                                                         "replace")
            out.append({"name": name, "type": kind, "left": left,
                        "right": right, "child": child, "start": first,
                        "size": size})
        return out

    def children(self, index):
        """The entries directly inside storage `index`: {name: index}."""
        out, stack, seen = {}, [self.entries[index]["child"]], set()
        while stack:
            i = stack.pop()
            if i == FREE or i >= len(self.entries) or i in seen:
                continue
            seen.add(i)
            if len(seen) > MAX_ENTRIES:
                break
            e = self.entries[i]
            out[e["name"]] = i
            stack += [e["left"], e["right"]]
        return out

    def read(self, index):
        e = self.entries[index]
        if e["type"] != 2:
            raise BadFile("not a stream")
        if e["size"] > MAX_ONE:
            raise BadFile("too large")
        if e["size"] < self.cutoff:
            return self._mini_chain(e["start"], e["size"])
        return self._chain(e["start"], e["size"])


def _text(cf, kids, tag):
    """A string property: Unicode (001F) first, then the old kind (001E)."""
    i = kids.get(f"__substg1.0_{tag}001F")
    if i is not None:
        return cf.read(i).decode("utf-16-le", "replace").rstrip("\0")
    i = kids.get(f"__substg1.0_{tag}001E")
    if i is not None:
        return cf.read(i).decode("cp1252", "replace").rstrip("\0")
    return ""


def attachments(data):
    """[(file name, bytes)] for the files attached to a .msg (its bytes).
    An email attached to the email is not looked into. Raises BadFile
    when it isn't a readable .msg."""
    try:
        cf = Compound(data)
        top = cf.children(0)
    except (struct.error, IndexError) as e:
        raise BadFile(str(e))
    out = []
    for name in sorted(top):
        if not name.startswith("__attach_version1.0_#") or \
                len(out) >= MAX_ATTACH:
            continue
        try:
            kids = cf.children(top[name])
            i = kids.get("__substg1.0_37010102")       # the file's bytes
            if i is None:
                continue                # an attached email or a link
            fname = _text(cf, kids, "3707") or _text(cf, kids, "3704")
            if fname:
                out.append((fname, cf.read(i)))
        except (BadFile, struct.error, IndexError):
            continue
    return out
