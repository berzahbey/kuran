#!/bin/bash
# Ayetlerin "farklı görüşler" analizi — arka planda, uygulamadan bağımsız (yeniden başlatmalardan etkilenmez):
#   bash gorus.sh baslat     başlat (NVIDIA'nın ücretsiz modeli; anahtar sunucudaki uygulamalardan bulunur, yoksa Gemini)
#   bash gorus.sh durum      kaç ayet bitti
#   bash gorus.sh gunluk     son 30 satır
#   bash gorus.sh dene       ücretsiz modelleri eksik bir ayette sınar (kaydetmez)
#   bash gorus.sh model ekle|sil <ad>   ek model (gemini-... ya da NVIDIA adı); sonra baslat
#   bash gorus.sh durdur
cd "$(dirname "$0")"
VERI="${VERI:-/DATA/AppData/kuran-calisma/veri}"
API=https://api.github.com/repos/berzahbey/kuran/contents/araclar/gorus
case "$1" in
  baslat)
    curl -fsL -H "Accept: application/vnd.github.raw" "$API/gorus.py" -o gorus.py || { echo "indirilemedi"; exit 1; }
    ortamlar() { for c in $(docker ps -q); do docker inspect "$c" --format '{{range .Config.Env}}{{println .}}{{end}}'; done 2>/dev/null; }
    NVIDIA_KEY=$(ortamlar | grep -o 'nvapi-[0-9A-Za-z_-]\{20,\}' | head -1)
    [ -n "$GEMINI_KEY" ] || GEMINI_KEY=$(docker inspect kuran-calisma --format '{{range .Config.Env}}{{println .}}{{end}}' 2>/dev/null | sed -n 's/^YZ_ANAHTAR=//p')
    [ -n "$GEMINI_KEY" ] || GEMINI_KEY=$(ortamlar | grep -o 'AIza[0-9A-Za-z_-]\{30,\}' | head -1)
    echo "Gemini anahtarı: $([ -n "$GEMINI_KEY" ] && echo bulundu || echo yok)   NVIDIA anahtarı: $([ -n "$NVIDIA_KEY" ] && echo bulundu || echo yok)"
    [ -s "$VERI/.isci-anahtar" ] || { echo "Önce uygulamayı güncelleyin (işçi anahtarı yok: $VERI/.isci-anahtar)"; exit 1; }
    docker rm -f kuran-gorus >/dev/null 2>&1
    docker run -d --name kuran-gorus --restart unless-stopped --network host \
      -v "$VERI":/veri -v "$PWD/gorus.py":/gorus.py:ro -e NVIDIA_KEY="$NVIDIA_KEY" -e GEMINI_KEY="$GEMINI_KEY" -e ISCI -e NVIDIA_MODEL \
      python:3.11-slim python -u /gorus.py >/dev/null && echo "Arka planda başladı." && sleep 20 && tail -n 5 "$VERI/gorus/gunluk.txt" ;;
  durum)  docker exec -i kuran-calisma python3 -c "
import sqlite3; c=sqlite3.connect('/veri/kuran.db'); n=c.execute(\"SELECT count(*) FROM analiz WHERE tur='gorus_json'\").fetchone()[0]
print(f'Analiz edilen: {n}/6236 ayet (%{n*100//6236})')
import json, collections
m=collections.Counter(); y=0
for (t,) in c.execute(\"SELECT metin FROM analiz WHERE tur='gorus_json'\"):
    d=json.loads(t); y+=d.get('_surum',1)>=2; m[d.get('_model','eski kayıt').split('/')[-1]]+=1
print(f'Yeni yönergeyle: {y} · ' + ', '.join(f'{k} {v}' for k,v in m.most_common()))"; docker ps --filter name=kuran-gorus --format 'işçi: {{.Status}}' ;;
  gunluk) tail -n 30 "$VERI/gorus/gunluk.txt" ;;
  dene)   curl -fsL -H "Accept: application/vnd.github.raw" "$API/dene.py" -o dene.py && docker exec -i kuran-gorus python - < dene.py ;;
  model)  M="$VERI/gorus/modeller.txt"; touch "$M"; case "$2" in
            ekle) grep -qxF "$3" "$M" || echo "$3" >> "$M" ;;
            sil)  grep -vxF "$3" "$M" > "$M.yeni"; mv "$M.yeni" "$M" ;; esac
          echo "ek modeller: $(paste -sd, "$M")  (geçerli olması için: bash gorus.sh baslat)" ;;
  durdur) docker rm -f kuran-gorus && echo durduruldu ;;
  *) sed -n 2,8p "$0" ;;
esac
