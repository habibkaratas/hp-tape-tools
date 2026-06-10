# SCSI sense decoder

Turn raw SCSI sense data into plain English. Tape-focused (SSC) but works for
any SCSI device. Pure Python 3, no dependencies.

When a tape command fails, the drive returns a **sense buffer**: a sense key
plus an ASC/ASCQ (Additional Sense Code / Qualifier) pair, and — for tapes —
the FILEMARK / EOM / ILI status bits. This tool decodes all of it.

## Usage

```bash
# Raw sense bytes (hex; spaces / 0x / colons are tolerated)
python scsi_sense_decode.py 70 00 08 00 00 00 00 0a 00 00 00 00 00 05
python scsi_sense_decode.py "7000030000000000000000003100"

# Just a Key/ASC/ASCQ triple (hex)
python scsi_sense_decode.py --kcq 3/11/00
python scsi_sense_decode.py --kcq 8/00/05

# From stdin, JSON output
echo "70 00 05 ..." | python scsi_sense_decode.py --json
```

## Example

```
$ python scsi_sense_decode.py --kcq 8/00/05
Format        : fixed (response 0x70)
Sense key     : 0x8  BLANK CHECK
                Blank medium / End-Of-Data encountered.
ASC/ASCQ      : 0x00/0x05  End-of-data (EOD) detected

  > EOD reached: the drive sees end-of-data here. Data physically past this
    point needs special handling (see data-recovery notes).
```

## What it decodes

- **Response code** 0x70/0x71 (fixed) and 0x72/0x73 (descriptor), deferred flag
- **Sense key** 0x0–0xF with name and a one-line meaning
- **ASC/ASCQ** text from a curated T10 SPC/SSC table (general + tape codes);
  unknown pairs fall back to a labelled `ASC/ASCQ` value
- **Tape status bits**: FILEMARK, EOM, ILI
- **Information** / command-specific / FRU fields (fixed format)
- **Recovery hints** for the situations that matter (EOD, corrupted format,
  EOD-not-found, write-protect)

## Why it's handy

Reading sense data by hand is tedious and error-prone. This makes drive
errors legible at a glance — and it's the natural companion to the recovery
work: `8/00/05` is EOD, `3/xx` is a medium error, `7/27/00` is write-protect
(reads still fine). 

## Clean-room note

Sense key names and the ASC/ASCQ assignments come from the public T10 SPC/SSC
standards (the well-known additional-sense-code list). No vendor source is
reproduced.
