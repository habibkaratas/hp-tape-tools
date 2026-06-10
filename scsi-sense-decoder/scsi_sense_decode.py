#!/usr/bin/env python3
"""
scsi_sense_decode.py - decode SCSI sense data into plain English.

Tape-focused (SSC), but works for any SCSI device. Takes a raw sense buffer
(fixed or descriptor format) OR a Key/ASC/ASCQ triple, and prints the sense
key, the additional-sense (ASC/ASCQ) text, the tape status bits
(FILEMARK / EOM / ILI), and a short interpretation.

Clean-room: sense key names and the ASC/ASCQ assignments are from the public
T10 SPC / SSC standards (the well-known additional-sense code list). No vendor
source is reproduced.

USAGE
  # raw sense bytes (hex; spaces / 0x / colons tolerated)
  python scsi_sense_decode.py 70 00 08 00 00 00 00 0a 00 00 00 00 00 05
  python scsi_sense_decode.py "7000030000000000310000"

  # just a Key/ASC/ASCQ triple (hex)
  python scsi_sense_decode.py --kcq 3/11/00
  python scsi_sense_decode.py --kcq 8/00/05

  # from stdin, JSON out
  echo 70 00 05 ... | python scsi_sense_decode.py --json
"""

import argparse
import json
import re
import sys

# --------------------------------------------------------------------------
# Sense keys (SPC)
# --------------------------------------------------------------------------

SENSE_KEYS = {
    0x0: ("NO SENSE", "No specific sense - often a filemark/EOM/ILI status."),
    0x1: ("RECOVERED ERROR", "Command succeeded after recovery (e.g. retries/ECC)."),
    0x2: ("NOT READY", "Logical unit not ready (no media, becoming ready, etc.)."),
    0x3: ("MEDIUM ERROR", "Unrecoverable error attributed to the medium/tape."),
    0x4: ("HARDWARE ERROR", "Unrecoverable hardware failure in the drive."),
    0x5: ("ILLEGAL REQUEST", "Bad CDB / parameter - host sent an invalid request."),
    0x6: ("UNIT ATTENTION", "State changed (media change, reset, params changed)."),
    0x7: ("DATA PROTECT", "Access to protected data was blocked (write-protect)."),
    0x8: ("BLANK CHECK", "Blank medium / End-Of-Data encountered."),
    0x9: ("VENDOR SPECIFIC", "Vendor-specific sense key."),
    0xA: ("COPY ABORTED", "EXTENDED COPY aborted."),
    0xB: ("ABORTED COMMAND", "Drive aborted the command; a retry may succeed."),
    0xC: ("EQUAL", "(obsolete)"),
    0xD: ("VOLUME OVERFLOW", "End of partition/medium reached with data remaining."),
    0xE: ("MISCOMPARE", "Verify/compare source vs medium mismatch."),
    0xF: ("COMPLETED", "Command completed (descriptor sense)."),
}

# --------------------------------------------------------------------------
# Additional Sense Codes (ASC/ASCQ) - curated from T10 SPC/SSC.
# Covers the common general codes plus the tape-relevant (SSC) ones.
# Unknown pairs fall back to a generic label.
# --------------------------------------------------------------------------

ASC_ASCQ = {
    (0x00, 0x00): "No additional sense information",
    (0x00, 0x01): "Filemark detected",
    (0x00, 0x02): "End-of-partition / medium (EOM) detected",
    (0x00, 0x03): "Setmark detected",
    (0x00, 0x04): "Beginning-of-partition / medium (BOM) detected",
    (0x00, 0x05): "End-of-data (EOD) detected",
    (0x00, 0x16): "Operation in progress",
    (0x00, 0x17): "Cleaning requested",
    (0x02, 0x00): "No seek complete",
    (0x03, 0x00): "Peripheral device write fault",
    (0x03, 0x02): "Excessive write errors",
    (0x04, 0x00): "Logical unit not ready, cause not reportable",
    (0x04, 0x01): "Logical unit not ready, becoming ready",
    (0x04, 0x02): "Logical unit not ready, initializing command required",
    (0x04, 0x03): "Logical unit not ready, manual intervention required",
    (0x04, 0x12): "Logical unit not ready, offline",
    (0x04, 0x1c): "Logical unit not ready, additional power use not yet granted",
    (0x05, 0x00): "Logical unit does not respond to selection",
    (0x08, 0x00): "Logical unit communication failure",
    (0x09, 0x00): "Track following error",
    (0x0a, 0x00): "Error log overflow",
    (0x0b, 0x00): "Warning",
    (0x0b, 0x01): "Warning - specified temperature exceeded",
    (0x0c, 0x00): "Write error",
    (0x0c, 0x09): "Write error - loss of streaming",
    (0x11, 0x00): "Unrecovered read error",
    (0x11, 0x12): "Auxiliary memory read error",
    (0x14, 0x00): "Recorded entity not found",
    (0x14, 0x01): "Record not found",
    (0x14, 0x02): "Filemark or setmark not found",
    (0x14, 0x03): "End-of-data (EOD) not found",
    (0x14, 0x04): "Block sequence error",
    (0x15, 0x00): "Random positioning error",
    (0x15, 0x01): "Mechanical positioning error",
    (0x17, 0x00): "Recovered data with no error correction applied",
    (0x18, 0x00): "Recovered data with error correction applied",
    (0x1a, 0x00): "Parameter list length error",
    (0x20, 0x00): "Invalid command operation code",
    (0x21, 0x00): "Logical block address out of range",
    (0x24, 0x00): "Invalid field in CDB",
    (0x25, 0x00): "Logical unit not supported",
    (0x26, 0x00): "Invalid field in parameter list",
    (0x26, 0x01): "Parameter not supported",
    (0x26, 0x02): "Parameter value invalid",
    (0x27, 0x00): "Write protected",
    (0x27, 0x80): "Write protected - WORM medium overwrite attempted",
    (0x28, 0x00): "Not ready to ready transition (medium may have changed)",
    (0x28, 0x01): "Import or export element accessed",
    (0x29, 0x00): "Power on, reset, or bus device reset occurred",
    (0x29, 0x01): "Power on occurred",
    (0x29, 0x02): "SCSI bus reset occurred",
    (0x29, 0x03): "Bus device reset function occurred",
    (0x29, 0x04): "Device internal reset",
    (0x2a, 0x00): "Parameters changed",
    (0x2a, 0x01): "Mode parameters changed",
    (0x2a, 0x02): "Log parameters changed",
    (0x2c, 0x00): "Command sequence error",
    (0x2e, 0x00): "Insufficient time for operation",
    (0x30, 0x00): "Incompatible medium installed",
    (0x30, 0x01): "Cannot read medium - unknown format",
    (0x30, 0x02): "Cannot read medium - incompatible format",
    (0x30, 0x03): "Cleaning cartridge installed",
    (0x30, 0x07): "Cleaning failure",
    (0x30, 0x0d): "Medium error / WORM medium - integrity check",
    (0x31, 0x00): "Medium format corrupted",
    (0x31, 0x01): "Format command failed",
    (0x33, 0x00): "Tape length error",
    (0x3a, 0x00): "Medium not present",
    (0x3a, 0x01): "Medium not present - tray closed",
    (0x3a, 0x02): "Medium not present - tray open",
    (0x3a, 0x04): "Medium not present - medium auxiliary memory accessible",
    (0x3b, 0x00): "Sequential positioning error",
    (0x3b, 0x08): "Reposition error",
    (0x3b, 0x0c): "Position past beginning of medium",
    (0x3b, 0x0d): "Medium destination element full",
    (0x3b, 0x0e): "Medium source element empty",
    (0x3d, 0x00): "Invalid bits in IDENTIFY message",
    (0x3e, 0x00): "Logical unit has not self-configured yet",
    (0x3f, 0x00): "Target operating conditions have changed",
    (0x3f, 0x01): "Microcode has been changed",
    (0x40, 0x00): "Diagnostic failure",
    (0x44, 0x00): "Internal target failure",
    (0x4b, 0x00): "Data phase error",
    (0x4e, 0x00): "Overlapped commands attempted",
    (0x50, 0x00): "Write append error",
    (0x51, 0x00): "Erase failure",
    (0x52, 0x00): "Cartridge fault",
    (0x53, 0x00): "Media load or eject failed",
    (0x53, 0x02): "Medium removal prevented",
    (0x53, 0x04): "Medium thread or unthread failure",
    (0x5a, 0x00): "Operator request or state change input",
    (0x5a, 0x01): "Operator medium removal request",
    (0x5d, 0x00): "Failure prediction threshold exceeded (SMART)",
    (0x5d, 0xff): "Failure prediction threshold exceeded (false)",
    (0x82, 0x82): "Drive requires cleaning (vendor-specific)",
}

# Extra hint lines for specific situations that matter for recovery.
HINTS = {
    (0x8, 0x00, 0x05): "EOD reached: the drive sees end-of-data here. Data physically "
                       "past this point needs special handling (see data-recovery notes).",
    (0x8, 0x00, 0x00): "Blank medium / EOD: nothing more to read at the logical level.",
    (0x3, 0x14, 0x03): "EOD marker not found - directory/EOD may be damaged; recovery candidate.",
    (0x3, 0x31, 0x00): "Medium format corrupted - partial recovery may still be possible.",
    (0x7, 0x27, 0x00): "Write-protected: reads are fine; this only blocks writes. Good for recovery.",
}

# --------------------------------------------------------------------------

def hexbytes(tokens):
    text = " ".join(tokens)
    return [int(h, 16) for h in re.findall(r"[0-9A-Fa-f]{2}", re.sub(r"0x", "", text))]

def decode_buffer(b):
    out = {"raw_len": len(b)}
    if not b:
        out["error"] = "empty sense buffer"
        return out
    rc = b[0] & 0x7F
    out["response_code"] = f"0x{rc:02x}"
    if rc in (0x72, 0x73):                       # descriptor format
        out["format"] = "descriptor"
        out["deferred"] = (rc == 0x73)
        key = b[1] & 0x0F if len(b) > 1 else 0
        asc = b[2] if len(b) > 2 else 0
        ascq = b[3] if len(b) > 3 else 0
        fm = eom = ili = False
    elif rc in (0x70, 0x71):                      # fixed format
        out["format"] = "fixed"
        out["deferred"] = (rc == 0x71)
        b2 = b[2] if len(b) > 2 else 0
        key = b2 & 0x0F
        fm = bool(b2 & 0x80)
        eom = bool(b2 & 0x40)
        ili = bool(b2 & 0x20)
        asc = b[12] if len(b) > 12 else 0
        ascq = b[13] if len(b) > 13 else 0
        if len(b) >= 7 and (b[0] & 0x80):         # VALID bit -> information field
            out["information"] = int.from_bytes(bytes(b[3:7]), "big")
        if len(b) >= 12:
            out["command_specific"] = int.from_bytes(bytes(b[8:12]), "big")
        if len(b) >= 15:
            out["fru_code"] = b[14]
    else:
        out["format"] = "unknown"
        key = asc = ascq = 0
        fm = eom = ili = False

    kname, kdesc = SENSE_KEYS.get(key, ("?", ""))
    out["sense_key"] = f"0x{key:x}"
    out["sense_key_name"] = kname
    out["sense_key_desc"] = kdesc
    out["asc"] = f"0x{asc:02x}"
    out["ascq"] = f"0x{ascq:02x}"
    out["asc_ascq_text"] = ASC_ASCQ.get((asc, ascq)) or _asc_fallback(asc, ascq)
    out["tape_status"] = {"filemark": fm, "eom": eom, "ili": ili}
    hint = HINTS.get((key, asc, ascq))
    if hint:
        out["hint"] = hint
    return out

def _asc_fallback(asc, ascq):
    # If the ASC alone is known via an ascq==0 entry, note that.
    base = ASC_ASCQ.get((asc, 0x00))
    if base:
        return f"{base} (qualifier 0x{ascq:02x})"
    return f"Unknown additional sense (ASC 0x{asc:02x}, ASCQ 0x{ascq:02x})"

def decode_kcq(s):
    parts = re.split(r"[/:, ]+", s.strip())
    vals = [int(p, 16) for p in parts if p]
    key = vals[0] if len(vals) > 0 else 0
    asc = vals[1] if len(vals) > 1 else 0
    ascq = vals[2] if len(vals) > 2 else 0
    # Build a minimal fixed-format buffer and reuse the decoder.
    buf = [0x70, 0x00, key & 0x0F] + [0] * 9 + [asc, ascq]
    return decode_buffer(buf)

# --------------------------------------------------------------------------

def pretty(out):
    if "error" in out:
        return f"error: {out['error']}"
    L = []
    L.append(f"Format        : {out['format']} (response 0x{int(out['response_code'],16):02x}"
             + (", deferred" if out.get("deferred") else "") + ")")
    L.append(f"Sense key     : {out['sense_key']}  {out['sense_key_name']}")
    if out["sense_key_desc"]:
        L.append(f"                {out['sense_key_desc']}")
    L.append(f"ASC/ASCQ      : {out['asc']}/{out['ascq']}  {out['asc_ascq_text']}")
    ts = out["tape_status"]
    flags = [n for n, v in (("FILEMARK", ts["filemark"]), ("EOM", ts["eom"]), ("ILI", ts["ili"])) if v]
    if flags:
        L.append(f"Tape status   : {', '.join(flags)}")
    if "information" in out:
        L.append(f"Information    : {out['information']} (0x{out['information']:x})")
    if "fru_code" in out and out["fru_code"]:
        L.append(f"FRU code      : 0x{out['fru_code']:02x}")
    if "hint" in out:
        L.append(f"\n  > {out['hint']}")
    return "\n".join(L)

def main():
    ap = argparse.ArgumentParser(description="Decode SCSI sense data (tape-focused).")
    ap.add_argument("bytes", nargs="*", help="sense bytes in hex")
    ap.add_argument("--kcq", help="decode a Key/ASC/ASCQ triple in hex, e.g. 3/11/00")
    ap.add_argument("--json", action="store_true", help="emit JSON")
    args = ap.parse_args()

    if args.kcq:
        out = decode_kcq(args.kcq)
    else:
        tokens = args.bytes if args.bytes else sys.stdin.read().split()
        out = decode_buffer(hexbytes(tokens))

    print(json.dumps(out, indent=2) if args.json else pretty(out))
    return 0

if __name__ == "__main__":
    sys.exit(main())
