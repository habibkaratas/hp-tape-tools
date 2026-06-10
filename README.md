# hp-tape-tools

Small, dependency-free tools for working with HP/HPE tape hardware — written
for **owners and administrators recovering access to and data from their own
equipment**.

Two independent tools, each in its own folder:

| Tool | Folder | What it does |
|------|--------|--------------|
| **LTO-CM decoder** | [`lto-cm-decoder/`](lto-cm-decoder/) | Decode an LTO Cartridge Memory (LTO-CM / MAM) dump: cartridge identity, media maker, **EOD position**, usage & health counters. |
| **SCSI sense decoder** | [`scsi-sense-decoder/`](scsi-sense-decoder/) | Turn a raw SCSI sense buffer (or Key/ASC/ASCQ triple) into plain English: sense key, ASC/ASCQ text, tape FILEMARK/EOM/ILI bits, recovery hints. |
| **Library temp-password** | [`hp-library-password/`](hp-library-password/) | Regenerate the time-based front-panel service password for HP libraries / autoloaders when the admin password is lost. |

## Why

Tape gear long outlives its vendor tooling. Admin passwords get lost, drives
get retired, and tapes show up years later that you need to read. These tools
cover two of the recurring problems: **getting back into a locked library
front panel**, and **understanding what a cartridge actually contains** (down
to where its End-Of-Data marker sits, which matters for data recovery).

## Install

Nothing to install.

- LTO-CM decoder: **Python 3.7+** (standard library only)
- Library password: **Python 3** *or* **Node.js** (pick either)

## Quick start

```bash
# Decode a Cartridge Memory dump you read from your drive
python lto-cm-decoder/lto_cm_decode.py mytape.cm

# Or try it on a synthetic sample (no tape required)
python lto-cm-decoder/examples/make_sample_cm.py
python lto-cm-decoder/lto_cm_decode.py sample.cm

# Decode a SCSI sense buffer (or a Key/ASC/ASCQ triple)
python scsi-sense-decoder/scsi_sense_decode.py --kcq 8/00/05

# Generate a library front-panel temp password for a given date/hour
python hp-library-password/hpe-tape-loader-reset.py 2022 1 1 0
node   hp-library-password/hpe-tape-loader-reset.js  2022 1 1 0
```

## Scope & intent

- Use these on **hardware you own or administer**. The library password
  routine is the documented vendor recovery path for a lost administrative
  password; it only restores front-panel access on equipment you control.
- The LTO-CM decoder only reads/decodes a dump **you** obtained from **your**
  cartridge. It does not touch or modify tape contents.

## Clean-room note

The on-media / page layouts here follow public standards (T10 SSC, the LTO-CM
page structure, ECMA tape specs). No vendor source code is reproduced; the
algorithms were re-implemented from the wire/format definitions.

## License

[MIT](LICENSE).
