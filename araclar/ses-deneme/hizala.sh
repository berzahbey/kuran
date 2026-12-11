#!/bin/bash
# Pasaj seslerini Whisper ile ayetlere böler ve doğrular — dedplay sunucusunda:
#   bash hizala.sh                          (deneme klasöründeki bütün pasaj sesleri)
#   bash hizala.sh ton-3.8-flash-lite        (yalnız bu önekle başlayanlar)
cd "$(dirname "$0")"
VERI="${VERI:-/DATA/AppData/kuran-calisma/veri}"
SES="$VERI/ses/deneme"
[ -f meal.json ] || curl -sfL -o meal.json https://raw.githubusercontent.com/berzahbey/kuran/main/mealler/zahir.json
mkdir -p "$VERI/ses/hf-onbellek"
docker run --rm -v "$PWD":/is -v "$SES":/ses -v "$VERI/ses/hf-onbellek":/root/.cache \
  -e WHISPER_MODEL -e DOGRULA_ESIK python:3.11-slim \
  bash -c "pip -q install --root-user-action=ignore faster-whisper >/dev/null 2>&1; python /is/hizala.py /is/meal.json /ses /ses/.ton-parca $*"
