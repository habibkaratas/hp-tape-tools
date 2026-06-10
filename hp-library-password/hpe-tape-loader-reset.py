#!/usr/bin/env python3
# HP/HPE Tape Autoloader/Library gecici parola ureteci
# (HP L&TT temppass.pl ile birebir uyumlu surum)
#
# Kullanim:
#   python hpe-tape-loader-reset.py            -> asagidaki sabitleri kullanir
#   python hpe-tape-loader-reset.py YYYY MM DD HH
#
# Parola yalnizca panelden okudugun GECERLI tarih+saat icin ve o saat
# boyunca gecerlidir (dakika kullanilmaz).

import sys


def generate_password(yy: int, mm: int, dd: int, hh: int) -> str:
    # --- Cekirdek (temppass.pl ile ayni): agirlikli toplam * 123 ---
    c = (hh * 1001 + dd * 101 + mm + yy) * 123

    # Tasma fallback'i
    if c > 99999999:
        return "44122333"

    # --- Hane sikistirma: tum basamaklari 1..4 araligina cek ---
    def squash(d: int) -> int:
        if d == 0 or d == 9:
            return 1
        if d > 4:
            return d - 4
        return d

    p = "".join(str(squash(int(ch))) for ch in str(c))

    # --- Her zaman 8 haneye '1' ile soldan doldur ---
    if len(p) < 8:
        p = "1" * (8 - len(p)) + p

    return p


def main() -> None:
    args = sys.argv[1:]
    if len(args) == 4:
        yy, mm, dd, hh = (int(a) for a in args)
    else:
        yy, mm, dd, hh = (
            2022,  # Yil  (YYYY)
            12,    # Ay   (1-12)
            11,    # Gun  (1-31)
            19,    # Saat (0-23, panelden okunan, dakikasiz)
        )
    print(generate_password(yy, mm, dd, hh))


if __name__ == "__main__":
    main()
