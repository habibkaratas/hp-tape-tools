# LTO Cartridge Memory (LTO-CM / MAM) decoder

Every LTO cartridge carries a small passive EEPROM — the **Cartridge Memory
(LTO-CM)** — that the drive reads over an RF link. It records who made the
tape, the format/generation, how many times it has been loaded, how much data
has been written/read, error counters, and **where the End-Of-Data (EOD)
marker sits**.

This tool decodes a raw CM dump into something readable. Pure Python 3, no
dependencies.

## Getting a CM dump

The decoder works on a raw CM image (binary or hex text). Ways to obtain one:

- **Linux**, MAM via the standard SCSI tools:
  ```bash
  sg_read_attr /dev/nst0            # list MAM attributes
  ```
  (or a vendor "read cartridge memory" passthrough that returns the full CM)
- **HP L&TT** "support ticket" / device acquisition saves the CM.
- Any tool that issues `READ ATTRIBUTE` (0x8C) or a vendor Read-CM and dumps
  the bytes.

A full LTO-CM is 4 KB (LTO-1..3), 8/16 KB (LTO-4..8) or 32 KB (LTO-9+).

## Usage

```bash
python lto_cm_decode.py mytape.cm          # raw binary dump
python lto_cm_decode.py --hex dump.txt      # hex-text dump
python lto_cm_decode.py mytape.cm --json    # machine-readable
```

No tape handy? Generate a synthetic one:

```bash
python examples/make_sample_cm.py           # writes sample.cm
python lto_cm_decode.py sample.cm
```

## Example output

```
=== Cartridge ===============================================
  Format         : LTO-7
  Serial number  : ABC123XYZ0
  Tape vendor    : HP
  Mfg date       : 20210715
  Tape length    : 750.0 m
  Particle/subst : BaFe / Unknown

=== End Of Data (per partition) =============================
  partition0: wrap=3  dataset=1500  phys_pos=987654  [valid]
  (recovery: low/early EOD wrap + data on later wraps => data may survive past EOD)

=== Usage / health  (most-recent drive first) ===============
  most-recent: drive_sn=...  loads(thread)=42
      datasets written/read : 1000 / 500
      UNRECOVERED w/r       : 0 / 0
```

## What it decodes

- **Page table** — protected + unprotected page directory walk
- **Cartridge manufacturer page** (0x001) — vendor, serial, type → format
  (LTO-1..10, WORM, premium), mfg date, tape length, particle/substrate type
- **Media manufacturer page** (0x002) — media vendor + date
- **EOD pages** (0x104 / 0x10e / 0x10f / 0x110) — wrap, dataset, validity,
  physical position, for up to 4 partitions
- **Tape status page** (0x105) — thread count
- **Usage pages** (0x108–0x10b) — per-drive lifetime counters: loads,
  datasets written/read, write/read retries, **unrecovered** errors,
  suspended/fatal writes; sorted so the most-recent drive is first

## Recovery angle

The EOD section is the useful one when data was lost to a premature EOD (e.g.
a short append over older, longer data). If the EOD wrap number is low/early
while the tape directory shows data on later wraps, the older data is likely
still physically on the medium past the EOD marker.

## v1 limitations (PRs welcome)

- **Tape Directory** (0x103) full per-wrap decode (used/partial/guard wrap
  map, capacity-loss %) is not yet implemented — only the EOD-derived wrap is
  shown.
- **TapeAlert** flag bits in the status page are not yet named.
- Usage counters are shown as **cumulative lifetime** values, not per-load
  deltas.

## Field layout

Big-endian throughout. Offsets follow the public LTO-CM page structure /
T10 SSC. Clean-room — re-implemented from the format spec, not from any
vendor source.
