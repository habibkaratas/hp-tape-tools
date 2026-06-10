#!/usr/bin/env python3
"""
make_sample_cm.py — build a small, structurally valid synthetic LTO-CM image
so you can try the decoder without a real cartridge.

Writes ./sample.cm  (an LTO-7 tape with one EOD partition and one usage page).

This is a *test fixture*, not a real cartridge dump.
"""

cm = bytearray(4096)

def w16(o, v): cm[o:o + 2] = v.to_bytes(2, "big")
def w32(o, v): cm[o:o + 4] = v.to_bytes(4, "big")
def w64(o, v): cm[o:o + 8] = v.to_bytes(8, "big")
def wstr(o, s, n): cm[o:o + n] = s.encode("ascii")[:n].ljust(n, b" ")

# --- header: byte4 = XOR of bytes 0..3, byte5 = size in KB units ---
cm[0], cm[1], cm[2], cm[3] = 0xA5, 0x11, 0x22, 0x33
cm[4] = cm[0] ^ cm[1] ^ cm[2] ^ cm[3]
cm[5] = 0x04                                  # 4 KB

# --- page table: protected table @36, then unprotected table @56 ---
A, B, D, M, U = 256, 512, 768, 1024, 1280     # page byte offsets
w16(36, 0x001); w16(38, A)                    # cartridge mfg  (protected)
w16(40, 0x002); w16(42, B)                    # media mfg      (protected)
w16(44, 0xFFF); w16(46, 56)                   # EOPT -> unprotected table @56
w16(56, 0x104); w16(58, D)                    # EOD partition 0
w16(60, 0x106); w16(62, M)                    # mechanism related
w16(64, 0x108); w16(66, U)                    # usage page 1
w16(68, 0xFFF); w16(70, 0)                    # EOPT -> end

# --- 0x001 cartridge manufacturer ---
w16(A, 0x001); w16(A + 2, 64)
wstr(A + 4, "HP", 8)                           # tape vendor
wstr(A + 12, "ABC123XYZ0", 10)                 # serial number
w16(A + 22, 0x0007)                            # cartridge type -> LTO-7
wstr(A + 24, "20210715", 8)                    # mfg date (YYYYMMDD)
w16(A + 32, 3000)                              # tape length: 3000 * 0.25 = 750 m
cm[A + 42] = 0x01                              # particle type: BaFe
wstr(A + 46, "L7", 2)                          # media code

# --- 0x002 media manufacturer ---
w16(B, 0x002); w16(B + 2, 32)
wstr(B + 4, "20210601", 8)
wstr(B + 12, "FUJIFILM", 8)

# --- 0x104 EOD, partition 0 (deliberately low/early wrap) ---
w16(D, 0x104); w16(D + 2, 48)
w32(D + 24, 1500)                              # dataset
w32(D + 28, 3)                                 # wrap number
w16(D + 32, 1)                                 # validity = valid
w32(D + 36, 987654)                            # physical position

# --- 0x106 mechanism related (sub-pages get appended to usage pages) ---
w16(M, 0x106); w16(M + 2, 268)

# --- 0x108 usage page 1 (LTO-5+ field offsets) ---
w16(U, 0x108); w16(U + 2, 64)
wstr(U + 12, "DRIVE12345", 16)                 # drive serial
w32(U + 32, 42)                                # thread / load count
w64(U + 36, 1000)                              # datasets written
w64(U + 44, 500)                               # datasets read
w32(U + 52, 7)                                 # write retries
w32(U + 56, 3)                                 # read retries

with open("sample.cm", "wb") as f:
    f.write(cm)
print("wrote sample.cm (%d bytes)" % len(cm))
