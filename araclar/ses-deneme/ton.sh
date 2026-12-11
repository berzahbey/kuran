#!/bin/bash
# Manaya uygun tonla okuma denemesi (Gemini TTS + okuma notları) — dedplay sunucusunda:
#   bash ton.sh      (anahtarlar sunucudaki uygulamaların ayarlarından bulunur; elle: GEMINI_KEY=... NVIDIA_KEY=... bash ton.sh)
# NVIDIA anahtarı yoksa okuma notlarını da Gemini yazar. Varsayılan küçük deneme: Charon sesi, Tekvîr + Duhâ.
# Her pasaj TEK istekte okunur, sonra sessizliklerden ayetlere bölünür. Modeller: TTS_MODELLER (varsayılan 3.1-flash-preview ve 3.8-flash-lite).
# Hepsi: TON_SESLER=Charon,Orus,Algenib TON_PASAJLAR=tekvir,duha,yusuf,fatiha bash ton.sh
# Örnekler uygulamada: Ayarlar > Sesler > "Türkçe ses denemeleri" (ton-… = notlu, duz-… = notsuz)
cd "$(dirname "$0")"
VERI="${VERI:-/DATA/AppData/kuran-calisma/veri}"
CIKTI="$VERI/ses/deneme"; mkdir -p "$CIKTI"
# Anahtarlar verilmezse sunucudaki uygulamaların (Kur'an, Stüdyo, Kitap Okuma, Translate…) ayarlarından bulunur
ortamlar() { for c in $(docker ps -q); do docker inspect "$c" --format '{{range .Config.Env}}{{println .}}{{end}}'; done 2>/dev/null; }
[ -n "$GEMINI_KEY" ] || GEMINI_KEY=$(docker inspect kuran-calisma --format '{{range .Config.Env}}{{println .}}{{end}}' 2>/dev/null | sed -n 's/^YZ_ANAHTAR=//p')
[ -n "$GEMINI_KEY" ] || GEMINI_KEY=$(ortamlar | grep -o 'AIza[0-9A-Za-z_-]\{30,\}' | head -1)
[ -n "$NVIDIA_KEY" ] || NVIDIA_KEY=$(ortamlar | grep -o 'nvapi-[0-9A-Za-z_-]\{20,\}' | head -1)
[ -z "$NVIDIA_KEY" ] && [ -d /DATA/AppData/dedplay-studyo ] && NVIDIA_KEY=$(grep -rhoE 'nvapi-[0-9A-Za-z_-]{20,}' /DATA/AppData/dedplay-studyo --include='*.env' --include='*.json' --include='*.yml' --include='*.yaml' 2>/dev/null | head -1)
echo "Gemini anahtarı: $([ -n "$GEMINI_KEY" ] && echo bulundu || echo YOK)   NVIDIA anahtarı: $([ -n "$NVIDIA_KEY" ] && echo bulundu || echo 'yok (notları Gemini yazar)')"
[ -n "$GEMINI_KEY" ] || { echo "GEMINI_KEY yok: GEMINI_KEY=... bash ton.sh"; exit 1; }
[ -f meal.json ] || curl -sfL -o meal.json https://raw.githubusercontent.com/berzahbey/kuran/main/mealler/zahir.json
docker run --rm -v "$PWD":/is -v "$CIKTI":/cikti -e GEMINI_KEY="$GEMINI_KEY" -e NVIDIA_KEY="$NVIDIA_KEY" \
  -e TON_SESLER -e TON_PASAJLAR -e TON_ARA -e TTS_MODEL -e TTS_MODELLER -e NVIDIA_MODEL python:3.11-slim python /is/ton.py /is/meal.json /cikti
ls -la "$CIKTI" | grep -E "ton-|duz-"
