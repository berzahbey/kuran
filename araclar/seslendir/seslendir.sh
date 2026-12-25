#!/bin/bash
# Mealin yapay zekâ seslendirmesi (asıl Türkçe ses) — dedplay sunucusunda:
#   bash seslendir.sh dene 93,81    örnek sureler, ekranda izlenir (bitince uygulamada "Yalnız Türkçe" ile dinleyin)
#   bash seslendir.sh baslat        bütün meal, arka planda; kota dolunca ertesi gün kendi sürer, sunucu açılınca da devam eder
#   bash seslendir.sh durum         kaç ayet bitti, şüpheliler
#   bash seslendir.sh gunluk        son 40 satır günlük
#   bash seslendir.sh durdur
#   bash seslendir.sh yeniden 81:19,2:61   bu ayetleri sil ve yeniden okut (beğenmediğiniz okuma için)
#   bash seslendir.sh yumusat       önceden okunmuş ayet seslerindeki geçiş çıtırtısını giderir (kota harcamaz)
#   bash seslendir.sh tara          yanlış yerden kesilmiş ayet geçişlerini bulur ve yeniden okutur
#   bash seslendir.sh zamanla [2,36]  geçici (Kitap Okuma) kaydında ayet başlangıçlarını Whisper ile bulur (kesin); boşsa tüm sureler
#   bash seslendir.sh anahtar       Google Cloud TTS anahtarını gizlice kaydeder (Chirp 3 HD, ayda 1 milyon harf ücretsiz)
#   bash seslendir.sh ornek         Chirp örneği: veri/ses/ornek/chirp-*.mp3 (uygulamadaki seslere dokunmaz)
#   bash seslendir.sh motor chirp   seslendirme motorunu seçer (chirp | gemini); sonra baslat
#   bash seslendir.sh ornek2        ikinci Gemini modelinin örneği: veri/ses/ornek/ikinci-*.mp3
#   bash seslendir.sh ikinci ac     kotası ayrı ikinci modeli de kullan (ac | kapat); sonra baslat
# Ses: Charon, model gemini-3.8-flash-lite-tts (TTS_SES / TTS_MODEL ile değişir). Anahtarlar sunucudaki uygulamaların ayarlarından bulunur.
cd "$(dirname "$0")"
VERI="${VERI:-/DATA/AppData/kuran-calisma/veri}"
API=https://api.github.com/repos/berzahbey/kuran/contents/araclar
MOTOR_YOL="$VERI/ses/meal-yz/motor"
[ -z "$TTS_MODEL" ] && [ "$(cat "$MOTOR_YOL" 2>/dev/null)" = chirp ] && export TTS_MODEL=chirp3-hd
[ -z "$TTS_MODEL2" ] && [ -f "$VERI/ses/meal-yz/ikinci" ] && export TTS_MODEL2=gemini-3.8-flash-tts
indir() { for f in seslendir/seslendir.py seslendir/zamanla_w.py seslendir/Dockerfile ses-deneme/ton.py ses-deneme/hizala.py ses-deneme/dogrula.py; do
    curl -fsL -H "Accept: application/vnd.github.raw" "$API/$f" -o "$(basename $f)" || { echo "indirilemedi: $f"; exit 1; }; done
  docker build -q -t kuran-seslendir . >/dev/null && echo "seslendirme imajı hazır"; }
anahtar() {
  case "$TTS_MODEL" in chirp*) [ -s "$VERI/.google-tts-anahtar" ] || { echo "Google anahtarı yok: bash seslendir.sh anahtar"; exit 1; }; echo "Motor: Google Chirp 3 HD"; return;; esac
  ortamlar() { for c in $(docker ps -q); do docker inspect "$c" --format '{{range .Config.Env}}{{println .}}{{end}}'; done 2>/dev/null; }
  [ -n "$GEMINI_KEY" ] || GEMINI_KEY=$(docker inspect kuran-calisma --format '{{range .Config.Env}}{{println .}}{{end}}' 2>/dev/null | sed -n 's/^YZ_ANAHTAR=//p')
  [ -n "$GEMINI_KEY" ] || GEMINI_KEY=$(ortamlar | grep -o 'AIza[0-9A-Za-z_-]\{30,\}' | head -1)
  [ -n "$NVIDIA_KEY" ] || NVIDIA_KEY=$(ortamlar | grep -o 'nvapi-[0-9A-Za-z_-]\{20,\}' | head -1)
  echo "Gemini anahtarı: $([ -n "$GEMINI_KEY" ] && echo bulundu || echo YOK)   NVIDIA (okuma notları): $([ -n "$NVIDIA_KEY" ] && echo bulundu || echo 'yok, notları Gemini yazar')"
  [ -n "$GEMINI_KEY" ] || { echo "GEMINI_KEY yok"; exit 1; }; }
calistir() { docker run "$@" -v "$VERI":/veri -e GEMINI_KEY="$GEMINI_KEY" -e NVIDIA_KEY="$NVIDIA_KEY" \
  -e TTS_MODEL -e TTS_MODEL2 -e TTS_SES -e OKUMA_NOTU -e PASAJ_HARF -e DOGRULA_ESIK -e WHISPER_MODEL -e WHISPER_IS -e TTS_HIZ -e AYLIK_SINIR kuran-seslendir "$SURELER"; }
case "$1" in
  dene)   SURELER="${2:-93,81}"; indir; anahtar; calistir --rm ;;
  baslat) SURELER="${2:-}"; indir; anahtar; docker rm -f kuran-seslendir >/dev/null 2>&1
          calistir -d --name kuran-seslendir --restart unless-stopped --cpus 4 && echo "Arka planda başladı. İzlemek: bash seslendir.sh gunluk" ;;
  anahtar) read -rsp "Google anahtarını yapıştırıp Enter'a basın (ekranda görünmez): " K; echo; [ -n "$K" ] || exit 1
          (umask 077; printf %s "$K" > "$VERI/.google-tts-anahtar") && echo "kaydedildi" ;;
  ornek)  export TTS_MODEL=chirp3-hd; SURELER=ornek; indir; anahtar; calistir --rm ;;
  ornek2) unset TTS_MODEL; SURELER=ornek2; indir; anahtar; calistir --rm ;;
  ikinci) case "$2" in ac) touch "$VERI/ses/meal-yz/ikinci"; echo "ikinci model açık (geçerli olması için: bash seslendir.sh baslat)";; kapat) rm -f "$VERI/ses/meal-yz/ikinci"; echo "ikinci model kapalı (sonra: baslat)";; *) echo "ac ya da kapat yazın";; esac ;;
  motor)  case "$2" in chirp|gemini) mkdir -p "$(dirname "$MOTOR_YOL")"; echo "$2" > "$MOTOR_YOL"; echo "motor: $2 (geçerli olması için: bash seslendir.sh baslat)";; *) echo "chirp ya da gemini yazın";; esac ;;
  durdur) docker rm -f kuran-seslendir && echo "durduruldu (kaldığı yer saklı; baslat ile sürer)" ;;
  tara|yumusat) indir; anahtar; calisiyordu=$(docker ps -q --filter name=^kuran-seslendir$)
          [ -n "$calisiyordu" ] && docker rm -f kuran-seslendir >/dev/null
          docker run --rm -v "$VERI":/veri kuran-seslendir "$1"
          [ -n "$calisiyordu" ] && { SURELER=""; calistir -d --name kuran-seslendir --restart unless-stopped --cpus 4 >/dev/null && echo "seslendirme yeniden başladı"; } ;;
  zamanla) indir; docker run --rm -v "$VERI":/veri -e WHISPER_MODEL -e WHISPER_IS --entrypoint python kuran-seslendir /is/zamanla_w.py zahir "${2:-}" ;;
  yeniden) [ -n "$2" ] || { echo "ayet verin: bash seslendir.sh yeniden 81:19"; exit 1; }
          docker exec -i -e A="$2" kuran-calisma python3 - <<'PY'
import json, os
y = "/veri/ses/meal-yz/durum.json"; d = json.load(open(y)) if os.path.exists(y) else {}
for k in os.environ["A"].split(","):
    s, a = map(int, k.split(":")); d.pop(f"{s}:{a}", None)
    f = f"/veri/ses/meal/{s:03d}{a:03d}.mp3"
    if os.path.exists(f): os.remove(f)
z = "/veri/ses/meal-yz/deneme.json"
if os.path.exists(z):
    n = json.load(open(z)); [n.pop(k, None) for k in os.environ["A"].split(",")]; json.dump(n, open(z, "w"))
json.dump(d, open(y, "w"), ensure_ascii=False); print("silindi:", os.environ["A"])
PY
          SURELER=$(echo "$2" | tr , '\n' | cut -d: -f1 | sort -un | paste -sd,); indir; anahtar; calistir --rm ;;
  gunluk) tail -n 40 "$VERI/ses/meal-yz/gunluk.txt"; [ -f "$VERI/ses/meal-yz/chirp-harf.json" ] && echo "Chirp harf kullanımı: $(cat "$VERI/ses/meal-yz/chirp-harf.json")" ;;
  durum)  docker exec -i kuran-calisma python3 - <<'PY'
import json, os, collections
d = json.load(open("/veri/ses/meal-yz/durum.json")) if os.path.exists("/veri/ses/meal-yz/durum.json") else {}
c = collections.Counter(v["durum"] for v in d.values()); top = 6236
print(f"Seslendirilen: {len(d)}/{top} ayet (%{len(d)*100//top}) · tamam {c['tamam']} · şüpheli {c['şüpheli']}")
s = sorted((k for k, v in d.items() if v["durum"] != "tamam"), key=lambda k: tuple(map(int, k.split(":"))))
if s: print("Şüpheli (dinleyip kontrol edin; beğenmezseniz: bash seslendir.sh yeniden <ayet>):")
for k in s[:60]: print(f"  {k} %{int(d[k]['oran']*100)}  duyulan fark: {' | '.join(d[k].get('fark', []))[:200]}")
PY
          ;;
  *) sed -n 2,16p "$0" ;;
esac
