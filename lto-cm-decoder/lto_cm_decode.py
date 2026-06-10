#!/usr/bin/env python3
"""
lto_cm_decode.py — LTO Cartridge Memory (LTO-CM / MAM) decoder

Decodes a raw LTO Cartridge Memory dump into human-readable form:
cartridge identity, media manufacturer, EOD position (per partition),
tape usage / health counters, and the page table.

Clean-room implementation. Field layout follows the public LTO-CM /
ECMA / T10 SSC structure; no vendor source is reproduced.

INPUT
  A CM image, either:
    * raw binary (>= 4096 bytes), or
    * a hex text dump (whitespace / "0x" / ':' / line numbers tolerated)

  Get a CM dump on Linux with:
    sg_read_attr --raw /dev/nst0 ...        (MAM), or a vendor CM read.
  L&TT, mt-st tooling, or a custom READ ATTRIBUTE / Read-CM also work.

USAGE
  python lto_cm_decode.py mytape.cm
  python lto_cm_decode.py --hex dump.txt
  python lto_cm_decode.py mytape.cm --json
"""

import argparse
import json
import re
import sys

# --------------------------------------------------------------------------
# Big-endian primitives (LTO-CM is big-endian throughout)
# --------------------------------------------------------------------------

def u8(b, off):
    return b[off] if 0 <= off < len(b) else 0

def be16(b, off):
    return int.from_bytes(b[off:off + 2], "big") if off + 2 <= len(b) else 0

def be32(b, off):
    return int.from_bytes(b[off:off + 4], "big") if off + 4 <= len(b) else 0

def be64(b, off):
    return int.from_bytes(b[off:off + 8], "big") if off + 8 <= len(b) else 0

def ascii(b, off, length):
    raw = b[off:off + length]
    return raw.decode("ascii", "replace").rstrip(" \x00").strip()

# --------------------------------------------------------------------------
# Input loading
# --------------------------------------------------------------------------

def load_image(path, force_hex):
    with open(path, "rb") as f:
        data = f.read()
    if not force_hex:
        # Heuristic: if it already looks like a binary CM, use it directly.
        if len(data) >= 0x1000 and any(x > 0x7e for x in data[:64]):
            return data
    # Treat as hex text.
    text = data.decode("latin-1")
    hexs = re.findall(r"[0-9A-Fa-f]{2}", re.sub(r"0x", "", text))
    if hexs and not force_hex and len(data) >= 0x1000 and len(hexs) < 0x800:
        # Looked binary after all.
        return data
    return bytes(int(h, 16) for h in hexs)

# --------------------------------------------------------------------------
# Header / page table
# --------------------------------------------------------------------------

CM_SIZE_KB = {0x04: 4, 0x08: 8, 0x10: 16, 0x20: 32}

def validate_header(cm):
    problems = []
    if len(cm) < 0x1000:
        problems.append(f"too small ({len(cm)} bytes, need >= 4096)")
        return False, problems
    chk = u8(cm, 0) ^ u8(cm, 1) ^ u8(cm, 2) ^ u8(cm, 3)
    if chk != u8(cm, 4):
        problems.append(f"header checksum mismatch (byte4=0x{u8(cm,4):02x}, computed=0x{chk:02x})")
    if u8(cm, 5) not in CM_SIZE_KB:
        problems.append(f"unexpected CM size byte 0x{u8(cm,5):02x}")
    return (len(problems) == 0), problems

def walk_page_table(cm):
    """Return {page_id(int): {'version','offset','length','type'}}."""
    pages = {}
    off = 36                # start of the protected page table
    unprot = False
    guard = 0
    while off < 400 and guard < 512:
        guard += 1
        pid = be16(cm, off) & 0xFFF
        if pid == 0xFFF:                       # End Of Page Table
            if not unprot:
                unprot = True
                off = be16(cm, off + 2)        # jump to unprotected table
                if off == 0 or off >= len(cm):
                    break
                continue
            break
        if pid in (0xFFC, 0xFFE):              # empty / pad
            off += 4
            continue
        page_off = be16(cm, off + 2)
        pages[pid] = {
            "version": (u8(cm, off) >> 4) & 0x0F,
            "offset": page_off,
            "length": be16(cm, page_off + 2),
            "type": "unprotected" if unprot else "protected",
        }
        off += 4
    return pages

def page_bytes(cm, pages, pid):
    p = pages.get(pid)
    if not p:
        return None
    o, n = p["offset"], p["length"]
    if o <= 0 or n <= 0 or o + n > len(cm):
        return None
    return cm[o:o + n]

# --------------------------------------------------------------------------
# Page decoders
# --------------------------------------------------------------------------

def decode_format(ctype):
    if (ctype >> 15) & 1:
        return "Cleaning Tape"
    if ctype == 0x01:
        base = "LTO-1"
    elif ctype == 0x02:
        base = "LTO-2"
    else:
        gen = ctype & 0xFF
        base = f"LTO-{gen}" if 3 <= gen <= 10 else f"Unknown(0x{ctype:04x})"
    if (ctype >> 13) & 1:
        base += " WORM"
    if (ctype >> 14) & 1:
        base += " PREM"           # premium media (e.g. LTO-8 Type M)
    return base

def decode_particle(particles):
    pt = {0: "MP", 1: "BaFe", 2: "SrFe"}.get(particles & 0x0F, "Unknown")
    sub = {1: "SPALTAN", 2: "PEN", 3: "ARAMID"}.get((particles >> 4) & 0x0F, "Unknown")
    return pt, sub

def decode_cartridge_mfg(buf):
    ctype = be16(buf, 22)
    fmt = decode_format(ctype)
    pt, sub = decode_particle(u8(buf, 42))
    d = {
        "tape_vendor": ascii(buf, 4, 8),
        "cartridge_sn": ascii(buf, 12, 10),
        "cartridge_type_raw": f"0x{ctype:04x}",
        "format": fmt,
        "mfg_date": ascii(buf, 24, 8),                 # YYYYMMDD
        "tape_length_m": be16(buf, 32) * 0.25,          # 0.25 m increments
        "media_code": ascii(buf, 46, 2),
        "particle_type": pt,
        "substrate_type": sub,
    }
    return d, fmt

def decode_media_mfg(buf):
    return {
        "media_mfg_date": ascii(buf, 4, 8),
        "media_vendor": ascii(buf, 12, 8),
    }

def decode_eod(buf):
    return {
        "dataset": be32(buf, 24),
        "wrap_number": be32(buf, 28),
        "validity": be16(buf, 32),         # 1 = valid EOD written
        "physical_position": be32(buf, 36),
    }

# Usage-page field offset tables (depend on generation).
USAGE_OFF_NEW = [32, 36, 44, 52, 56, 60, 62, 64, 66, 80]   # LTO-5 and newer
USAGE_OFF_OLD = [24, 28, 36, 44, 48, 52, 54, 56, 58]       # LTO-1..4

def decode_usage(cm, pages, fmt):
    new_gen = any(g in fmt for g in ("LTO-5", "LTO-6", "LTO-7", "LTO-8", "LTO-9", "LTO-10"))
    off = USAGE_OFF_NEW if new_gen else USAGE_OFF_OLD
    sn_len = 16 if new_gen else 10
    mech = pages.get(0x106)
    page_len = pages.get(0x108, {}).get("length", 0x40) or 0x40

    snaps = []
    for idx in range(4):
        p = pages.get(0x108 + idx)
        if not p:
            continue
        o = p["offset"]
        buf = cm[o:o + page_len]
        if mech:                                    # append mech-related sub-page
            mo = mech["offset"] + 12 + 64 * idx
            buf += cm[mo:mo + 64]
        thread = be32(buf, off[0])
        sn = ascii(buf, 12, sn_len)
        if len(sn) > 10:                            # IBM-based drives carry 2 leading chars
            sn = sn[-10:]
        snap = {
            "drive_sn": sn,
            "thread_count": thread,
            "datasets_written": be64(buf, off[1]),
            "datasets_read": be64(buf, off[2]),
            "write_retries": be32(buf, off[3]),
            "read_retries": be32(buf, off[4]),
            "unrecovered_writes": be16(buf, off[5]),
            "unrecovered_reads": be16(buf, off[6]),
            "suspended_writes": be16(buf, off[7]),
            "fatal_suspended_writes": be16(buf, off[8]),
        }
        snaps.append(snap)
    # The page with the highest thread count is the most recent lifetime snapshot.
    snaps.sort(key=lambda s: s["thread_count"], reverse=True)
    return snaps

# --------------------------------------------------------------------------
# Top-level decode
# --------------------------------------------------------------------------

def decode(cm):
    out = {"cm_size_bytes": len(cm)}
    ok, problems = validate_header(cm)
    out["header_valid"] = ok
    out["header_problems"] = problems
    out["cm_size_kb_field"] = CM_SIZE_KB.get(u8(cm, 5), None)

    pages = walk_page_table(cm)
    out["pages"] = {
        f"0x{pid:03x}": {k: p[k] for k in ("version", "offset", "length", "type")}
        for pid, p in sorted(pages.items())
    }

    fmt = "Unknown"
    b = page_bytes(cm, pages, 0x001)
    if b:
        out["cartridge"], fmt = decode_cartridge_mfg(b)

    b = page_bytes(cm, pages, 0x002)
    if b:
        out["media"] = decode_media_mfg(b)

    eod = {}
    for part, pid in enumerate((0x104, 0x10e, 0x10f, 0x110)):
        b = page_bytes(cm, pages, pid)
        if b:
            eod[f"partition{part}"] = decode_eod(b)
    if eod:
        out["eod"] = eod

    sb = page_bytes(cm, pages, 0x105)
    if sb:
        out["status"] = {"thread_count": be32(sb, 12)}

    snaps = decode_usage(cm, pages, fmt)
    if snaps:
        out["usage"] = snaps
    return out

# --------------------------------------------------------------------------
# Pretty printing
# --------------------------------------------------------------------------

def hr(title):
    return f"\n=== {title} " + "=" * max(0, 56 - len(title))

def pretty(out):
    L = []
    L.append(f"CM size: {out['cm_size_bytes']} bytes "
             f"(size field: {out.get('cm_size_kb_field')} KB)")
    L.append("Header valid: " + ("YES" if out["header_valid"] else "NO"))
    for p in out["header_problems"]:
        L.append(f"  ! {p}")

    c = out.get("cartridge")
    if c:
        L.append(hr("Cartridge"))
        L.append(f"  Format         : {c['format']}")
        L.append(f"  Serial number  : {c['cartridge_sn']}")
        L.append(f"  Tape vendor    : {c['tape_vendor']}")
        L.append(f"  Mfg date       : {c['mfg_date']}")
        L.append(f"  Tape length    : {c['tape_length_m']:.1f} m")
        L.append(f"  Media code     : {c['media_code']}")
        L.append(f"  Particle/subst : {c['particle_type']} / {c['substrate_type']}")
        L.append(f"  Type (raw)     : {c['cartridge_type_raw']}")

    m = out.get("media")
    if m:
        L.append(hr("Media manufacturer"))
        L.append(f"  Media vendor   : {m['media_vendor']}")
        L.append(f"  Media mfg date : {m['media_mfg_date']}")

    eod = out.get("eod")
    if eod:
        L.append(hr("End Of Data (per partition)"))
        for part, e in eod.items():
            valid = "valid" if e["validity"] == 1 else f"INVALID({e['validity']})"
            L.append(f"  {part}: wrap={e['wrap_number']}  dataset={e['dataset']}  "
                     f"phys_pos={e['physical_position']}  [{valid}]")
        L.append("  (recovery: low/early EOD wrap + data on later wraps => data may survive past EOD)")

    u = out.get("usage")
    if u:
        L.append(hr("Usage / health  (most-recent drive first)"))
        for i, s in enumerate(u):
            tag = "  most-recent" if i == 0 else f"  snapshot {i}"
            L.append(f"{tag}: drive_sn={s['drive_sn'] or '-'}  loads(thread)={s['thread_count']}")
            L.append(f"      datasets written/read : {s['datasets_written']} / {s['datasets_read']}")
            L.append(f"      retries  write/read   : {s['write_retries']} / {s['read_retries']}")
            L.append(f"      UNRECOVERED w/r       : {s['unrecovered_writes']} / {s['unrecovered_reads']}")
            L.append(f"      suspended / fatal     : {s['suspended_writes']} / {s['fatal_suspended_writes']}")
            if i == 0 and (s["unrecovered_writes"] or s["unrecovered_reads"]):
                L.append("      ** unrecovered errors present — tape/drive health suspect **")

    L.append(hr("Page table"))
    for pid, p in out["pages"].items():
        L.append(f"  {pid}: off={p['offset']:5d} len={p['length']:4d} "
                 f"v{p['version']} ({p['type']})")
    return "\n".join(L)

# --------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description="Decode an LTO Cartridge Memory (LTO-CM/MAM) dump.")
    ap.add_argument("image", help="CM dump file (raw binary or hex text)")
    ap.add_argument("--hex", action="store_true", help="force hex-text input")
    ap.add_argument("--json", action="store_true", help="emit JSON instead of text")
    args = ap.parse_args()

    try:
        cm = load_image(args.image, args.hex)
    except OSError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2

    out = decode(cm)
    if args.json:
        print(json.dumps(out, indent=2))
    else:
        print(pretty(out))
    return 0 if out["header_valid"] else 1

if __name__ == "__main__":
    sys.exit(main())
