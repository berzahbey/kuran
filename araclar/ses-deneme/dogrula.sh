#!/bin/bash
# Seslendirme doğrulaması (Whisper) — dedplay sunucusunda:
#   bash dogrula.sh                         (bütün ayet parçaları)
#   bash dogrula.sh ton-3.8-flash-lite      (yalnız bu önekle başlayanlar)
# İlk çalıştırmada Whisper "medium" modeli iner (~1,5 GB), sonra önbellekten kullanılır.
cd "$(dirname "$0")"
VERI="${VERI:-/DATA/AppData/kuran-calisma/veri}"
PARCA="$VERI/ses/deneme/.ton-parca"
[ -f meal.json ] || curl -sfL -o meal.json https://raw.githubusercontent.com/berzahbey/kuran/main/mealler/zahir.json
mkdir -p "$VERI/ses/hf-onbellek"
docker run --rm -v "$PWD":/is -v "$PARCA":/parca:ro -v "$VERI/ses/hf-onbellek":/root/.cache \
  -e WHISPER_MODEL -e DOGRULA_ESIK python:3.11-slim \
  bash -c "pip -q install --root-user-action=ignore faster-whisper >/dev/null 2>&1; python /is/dogrula.py /is/meal.json /parca $*"
