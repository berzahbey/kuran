#!/bin/bash
# Türkçe meal ses denemesi — dedplay sunucusunda çalıştırın:
#   bash calistir.sh                 (tüm motorlar)
#   bash calistir.sh piper xtts      (yalnız seçilenler)
# Seslendirme yalnız erkek sesiyle yapılır. Beğendiğiniz bir erkek sesiyle XTTS denemesi için bu klasöre 6-15 sn'lik temiz bir "referans.wav" koyun.
# Örnekler uygulamada: Ayarlar > Sesler > "Türkçe ses denemeleri"
cd "$(dirname "$0")"
VERI="${VERI:-/DATA/AppData/kuran-calisma/veri}"
CIKTI="$VERI/ses/deneme"; mkdir -p "$CIKTI" "$VERI/ses/hf-onbellek"
[ -f meal.json ] || curl -sfL -o meal.json https://raw.githubusercontent.com/berzahbey/kuran/main/mealler/zahir.json
MOTORLAR="${*:-chatterbox pocket xtts}"   # önceki tur: piper edge mms freya
for M in $MOTORLAR; do
  echo "=== $M ==="; BAS=$(date +%s)
  docker run --rm -v "$PWD":/is -v "$CIKTI":/cikti -v "$VERI/ses/hf-onbellek":/root/.cache \
    -e CIKTI=/cikti python:3.11-slim bash /is/motor.sh "$M" || echo "!!! $M başarısız"
  echo "    $(( $(date +%s) - BAS )) sn"
done
ls -la "$CIKTI"
