#!/bin/bash
# Bir meal M4B'sini bölümlerinden (sure sure) ayırır: veri/ses/<k>/001.m4a … 114.m4a. Yeniden kodlamaz, kalite aynı kalır.
# Bölümler başlıklarından sureye eşlenir ("Bakara Sûresi" → 002); "İçindekiler" gibi sure olmayan bölümler atlanır.
# Başlıklar sure adı değilse sırayla eşlenir (115 bölüm varsa ilki içindekiler sayılıp atlanır).
#   bash bol.sh                                   (Ahmet Deniz / Hamdi Döndüren meali, hasenat.net; varsayılan M4B yolu)
#   bash bol.sh "/yol/Kuran Turkce Meal.m4b" zahir   (bizim mealin seslendirmesi; Kitap Okuma'nın M4B'si)
#   ZORLA=1 bash bol.sh "/yol/X.m4b" zahir           (var olan sure dosyalarının üzerine yazar — yeni seslendirme)
#   bash bol.sh "/yol/X.m4b" zahir 22,23,35          (yalnız bu sureleri içeren kısa kayıt: sure bölümleri sırayla 22, 23, 35; üzerine yazar)
# Bölmeden sonra ayet zamanlaması için: bash zamanla.sh <k>
KAYNAK="${1:-/DATA/Media/Music/Sesli Kitap/Kuran turkce meal/Kuran Meali.m4b}"
K="${2:-ahmetdeniz}"
HEDEF="${VERI:-/DATA/AppData/kuran-calisma/veri}/ses/$K"
[ -f "$KAYNAK" ] || { echo "M4B bulunamadı: $KAYNAK"; exit 1; }
mkdir -p "$HEDEF"
D=(-v "$(dirname "$KAYNAK")":/d:ro -v "$HEDEF":/o)
docker run --rm --entrypoint ffprobe "${D[@]}" linuxserver/ffmpeg -v quiet -show_chapters -of json "/d/$(basename "$KAYNAK")" > "$HEDEF/.bolumler.json" \
  || { echo "Bölümler okunamadı"; exit 1; }
docker exec -i -e K="$K" -e L="${3:-}" kuran-calisma python3 - <<'PY' || exit 1
import json, os, re, sys, unicodedata
sys.path.insert(0, "/uygulama"); from app.veri import SURE_ADLARI
kl = os.path.join("/veri/ses", os.environ["K"]); L = [int(x) for x in os.environ.get("L", "").split(",") if x.strip()]
b = json.load(open(os.path.join(kl, ".bolumler.json"))).get("chapters", [])
def n(x):
    x = unicodedata.normalize("NFKD", x.lower().replace("ı", "i").replace("İ", "i")); x = "".join(c for c in x if not unicodedata.combining(c))
    x = re.sub(r"^bolum[_\s]*\d+[_\s]*", "", x.replace("_", " ")).strip()   # Kitap Okuma: Bolum_002_Bakara_Sûresi
    x = re.sub(r"s[uü]res[iı]\b|^\s*\d+[.)\-:\s]*", "", x); return re.sub(r"[^a-z]", "", x)
AD = {n(a): i + 1 for i, a in enumerate(SURE_ADLARI)}
print(f"M4B içinde {len(b)} bölüm var")
es = []
for i, c in enumerate(b):
    t = (c.get("tags") or {}).get("title", ""); s = AD.get(n(t))
    es.append([float(c["start_time"]), float(c["end_time"]), s, t])
if L:
    sur = [e for e in es if e[2] or not re.search(r"(?i)i̇?çindekiler|contents", e[3])]
    if len(sur) != len(L): print(f"Sure bölümü sayısı ({len(sur)}) verilen sure sayısıyla ({len(L)}) aynı değil"); sys.exit(1)
    for e, s in zip(sur, L): e[2] = s
elif sum(1 for e in es if e[2]) < len(es) // 2:   # başlıklar sure adı değil: sırayla
    print("Bölüm başlıkları sure adı değil, sırayla eşleniyor")
    if len(es) == 115: print(f"  1. bölüm ({es[0][3] or 'adsız'}) içindekiler sayıldı, atlanıyor"); es[0][2] = None; k = es[1:]
    else: k = es
    for i, e in enumerate(k): e[2] = i + 1
sat = []
for bs, sn, s, t in es:
    if not s: print(f"  atlandı: {t or 'adsız bölüm'} ({round(sn - bs)} sn)"); continue
    sat.append(f"{bs},{sn},{s:03d}")
eksik = sorted(set(range(1, 115)) - {int(x.split(',')[2]) for x in sat}) if not L else []
if eksik: print("Eşlenemeyen sureler:", eksik)
f = [e for e in es if e[2] == 1]
if f and f[0][1] - f[0][0] > 150: print(f"Uyarı: Fâtiha bölümü {round(f[0][1]-f[0][0])} sn — başında başka bir şey (içindekiler?) okunuyor olabilir")
open(os.path.join(kl, ".bolumler.txt"), "w").write("\n".join(sat) + "\n")
PY
docker run --rm --entrypoint bash -e A="$(basename "$KAYNAK")" -e L="${3:-}" -e Z="${ZORLA:-}" "${D[@]}" linuxserver/ffmpeg -c '
  while IFS=, read b e s; do
    [ -n "$s" ] || continue
    if [ -s /o/$s.m4a ] && [ -z "$Z" ] && [ -z "$L" ]; then continue; fi
    rm -f /o/$s.json
    ffmpeg -nostdin -v error -ss "$b" -to "$e" -i "/d/$A" -map 0:a:0 -map_chapters -1 -map_metadata -1 \
      -c copy -movflags +faststart /o/$s.m4a.part.m4a && mv /o/$s.m4a.part.m4a /o/$s.m4a && echo "  $s tamam"
  done < /o/.bolumler.txt'
rm -f "$HEDEF/.bolumler.json" "$HEDEF/.bolumler.txt"
echo "Klasörde $(ls "$HEDEF"/[0-9][0-9][0-9].m4a 2>/dev/null | wc -l) sure dosyası var: $HEDEF"
