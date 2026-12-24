#!/bin/bash
# Ayetlerin "farklı görüşler" analizi — arka planda, uygulamadan bağımsız (yeniden başlatmalardan etkilenmez):
#   bash gorus.sh baslat     başlat (NVIDIA'nın ücretsiz modeli; anahtar sunucudaki uygulamalardan bulunur, yoksa Gemini)
#   bash gorus.sh durum      kaç ayet bitti
#   bash gorus.sh gunluk     son 30 satır
#   bash gorus.sh dene       ücretsiz modelleri eksik bir ayette sınar (kaydetmez)
#   bash gorus.sh durdur
cd "$(dirname "$0")"
VERI="${VERI:-/DATA/AppData/kuran-calisma/veri}"
API=https://api.github.com/repos/berzahbey/kuran/contents/araclar/gorus
case "$1" in
  baslat)
    curl -fsL -H "Accept: application/vnd.github.raw" "$API/gorus.py" -o gorus.py || { echo "indirilemedi"; exit 1; }
    ortamlar() { for c in $(docker ps -q); do docker inspect "$c" --format '{{range .Config.Env}}{{println .}}{{end}}'; done 2>/dev/null; }
    NVIDIA_KEY=$(ortamlar | grep -o 'nvapi-[0-9A-Za-z_-]\{20,\}' | head -1)
    GEMINI_KEY=$(docker inspect kuran-calisma --format '{{range .Config.Env}}{{println .}}{{end}}' 2>/dev/null | sed -n 's/^YZ_ANAHTAR=//p')
    echo "NVIDIA anahtarı: $([ -n "$NVIDIA_KEY" ] && echo bulundu || echo 'yok (Gemini kullanılacak)')"
    [ -s "$VERI/.isci-anahtar" ] || { echo "Önce uygulamayı güncelleyin (işçi anahtarı yok: $VERI/.isci-anahtar)"; exit 1; }
    docker rm -f kuran-gorus >/dev/null 2>&1
    docker run -d --name kuran-gorus --restart unless-stopped --network host \
      -v "$VERI":/veri -v "$PWD/gorus.py":/gorus.py:ro -e NVIDIA_KEY="$NVIDIA_KEY" -e GEMINI_KEY="$GEMINI_KEY" -e ISCI -e NVIDIA_MODEL \
      python:3.11-slim python -u /gorus.py >/dev/null && echo "Arka planda başladı." && sleep 20 && tail -n 5 "$VERI/gorus/gunluk.txt" ;;
  durum)  docker exec -i kuran-calisma python3 -c "
import sqlite3; c=sqlite3.connect('/veri/kuran.db'); n=c.execute(\"SELECT count(*) FROM analiz WHERE tur='gorus_json'\").fetchone()[0]
print(f'Analiz edilen: {n}/6236 ayet (%{n*100//6236})')"; docker ps --filter name=kuran-gorus --format 'işçi: {{.Status}}' ;;
  gunluk) tail -n 30 "$VERI/gorus/gunluk.txt" ;;
  dene)   curl -fsL -H "Accept: application/vnd.github.raw" "$API/dene.py" -o dene.py && docker exec -i kuran-gorus python - < dene.py ;;
  durdur) docker rm -f kuran-gorus && echo durduruldu ;;
  *) sed -n 2,7p "$0" ;;
esac
