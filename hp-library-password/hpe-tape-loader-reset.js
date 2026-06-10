// HP/HPE Tape Autoloader/Library geçici parola üreteci
// (HP L&TT temppass.pl ile birebir uyumlu sürüm)
//
// Kullanım:
//   node hpe-tape-loader-reset.js            -> aşağıdaki sabitleri kullanır
//   node hpe-tape-loader-reset.js YYYY MM DD HH
//
// Parola yalnızca, panelden okuduğun GEÇERLİ tarih+saat için ve o saat
// boyunca geçerlidir (dakika kullanılmaz).

function generatePassword(yy, mm, dd, hh) {
  // --- Çekirdek (temppass.pl ile aynı): ağırlıklı toplam * 123 ---
  const c = (hh * 1001 + dd * 101 + mm + yy) * 123;

  // Taşma fallback'i
  if (c > 99999999) return "44122333";

  // --- Hane sıkıştırma: tüm basamakları 1..4 aralığına çek ---
  let p = String(c)
    .split("")
    .map(Number)
    .map(d => (d === 0 || d === 9) ? 1 : (d > 4 ? d - 4 : d))
    .join("");

  // --- DÜZELTME: her zaman 8 haneye '1' ile soldan doldur ---
  // (eski sürüm yalnızca tek '1' ekliyordu; c 6 haneliyken -> 7 hane kalıp
  //  temppass'ten 1 hane eksik çıkıyordu)
  if (p.length < 8) p = "1".repeat(8 - p.length) + p;

  return p;
}

// --- Girdi: CLI argümanları varsa onları, yoksa sabitleri kullan ---
const args = process.argv.slice(2).map(Number);
const [yy, mm, dd, hh] = args.length === 4
  ? args
  : [
      2022, // Yıl  (YYYY)
      12,   // Ay   (1-12)
      11,   // Gün  (1-31)
      19,   // Saat (0-23, panelden okunan, dakikasız)
    ];

console.log(generatePassword(yy, mm, dd, hh));
