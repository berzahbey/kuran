#!/bin/bash
# Ahmet Deniz'in seslendirdiği Hamdi Döndüren meali (hasenat.net; ticari olmayan kişisel kullanım, kopyalama ve dağıtım serbest)
# M4B'sini bölümlerinden (sure sure) ayırır: veri/ses/ahmetdeniz/001.m4a … 114.m4a. Yeniden kodlamaz, kalite aynı kalır.
#   bash bol.sh                                   (Ahmet Deniz, varsayılan M4B yolu)
#   bash bol.sh "/yol/Kuran Meali.m4b"
#   bash bol.sh "/yol/Kuran Turkce Meal.m4b" zahir   (bizim mealin makine sesi; Kitap Okuma'nın M4B'si)
#   ZORLA=1 bash bol.sh "/yol/X.m4b" zahir           (var olan sure dosyalarının üzerine yazar — yeni seslendirme)
#   bash bol.sh "/yol/X.m4b" zahir 22,23,35          (yalnız bu sureleri içeren kısa kayıt: 1. bölüm → 22. sure …; üzerine yazar)
KAYNAK="${1:-/DATA/Media/Music/Sesli Kitap/Kuran turkce meal/Kuran Meali.m4b}"
HEDEF="${VERI:-/DATA/AppData/kuran-calisma/veri}/ses/${2:-ahmetdeniz}"
[ -f "$KAYNAK" ] || { echo "M4B bulunamadı: $KAYNAK"; exit 1; }
mkdir -p "$HEDEF"
docker run --rm --entrypoint bash -e A="$(basename "$KAYNAK")" -e L="${3:-}" -e Z="${ZORLA:-}" \
  -v "$(dirname "$KAYNAK")":/d:ro -v "$HEDEF":/o linuxserver/ffmpeg -c '
  n=$(ffprobe -v quiet -show_entries chapter=start_time -of csv=p=0 "/d/$A" | wc -l)
  echo "M4B içinde $n bölüm var"
  IFS=, read -ra LS <<< "$L"
  if [ ${#LS[@]} -gt 0 ] && [ ${#LS[@]} -ne $n ]; then echo "Bölüm sayısı ($n) verilen sure sayısıyla (${#LS[@]}) aynı değil"; exit 1; fi
  i=0
  ffprobe -v quiet -show_entries chapter=start_time,end_time -of csv=p=0 "/d/$A" | while IFS=, read b e; do
    i=$((i+1))
    if [ ${#LS[@]} -gt 0 ]; then s=$(printf %03d ${LS[$((i-1))]}); else s=$(printf %03d $i); fi
    if [ -s /o/$s.m4a ] && [ -z "$Z" ] && [ ${#LS[@]} -eq 0 ]; then continue; fi
    rm -f /o/$s.json
    ffmpeg -nostdin -v error -ss "$b" -to "$e" -i "/d/$A" -map 0:a:0 -map_chapters -1 -map_metadata -1 \
      -c copy -movflags +faststart /o/$s.m4a.part.m4a && mv /o/$s.m4a.part.m4a /o/$s.m4a && echo "  $s tamam"
  done'
echo "Klasörde $(ls "$HEDEF"/*.m4a 2>/dev/null | wc -l) sure dosyası var: $HEDEF"
