"""Manaya uygun tonla okuma denemesi.

1) Okuma notu: bir dil modeli her pasajı bütün olarak okur, her ayet için kısa bir okuma talimatı yazar
   (ör. kıyamet tasviri: ağır, ciddi, yavaş; teselli: yumuşak, sıcak). NVIDIA (ücretsiz) ya da Gemini.
2) Seslendirme: Gemini TTS ayeti bu talimatla okur. Karşılaştırma için aynı ayetler talimatsız da okunur.

Kullanım: GEMINI_KEY=... NVIDIA_KEY=... python ton.py meal.json çıktı_klasörü
Çıktı: ton-<ses>-<pasaj>.wav (tonlu) ve duz-<ses>-<pasaj>.wav (talimatsız), notlar ton-notlar.json
"""
import base64, json, os, re, sys, time, urllib.request, urllib.error, wave

PASAJLAR = {   # tonu sınamak için birbirine zıt pasajlar
    "tekvir":  (81, range(1, 15)),    # kıyamet tasviri
    "duha":    (93, range(1, 12)),    # teselli, rahmet
    "yusuf":   (12, range(4, 7)),     # anlatı, diyalog
    "fatiha":  (1, range(1, 8)),      # dua
}
SESLER = os.environ.get("TON_SESLER", "Charon").split(",")   # erkek sesler; ör. TON_SESLER=Charon,Orus,Algenib
SECILI = os.environ.get("TON_PASAJLAR", "tekvir,duha").split(",")   # tümü: tekvir,duha,yusuf,fatiha
ARA = float(os.environ.get("TON_ARA", "21"))   # istekler arası saniye (ücretsiz katman dakikada ~3 istek)
TTS_MODEL = os.environ.get("TTS_MODEL", "gemini-3.8-flash-tts")
NVIDIA_MODEL = os.environ.get("NVIDIA_MODEL", "")   # boşsa listeden seçilir
NVIDIA_TERCIH = ["kimi-k3", "nemotron-3-ultra", "mistral-large", "kimi", "deepseek", "llama-3.3-70b"]
GEMINI_METIN = os.environ.get("GEMINI_METIN_MODEL", "gemini-flash-latest")
TEMEL = "reverent, dignified male narrator reading a translation of scripture; never cheerful, never theatrical"

class KotaBitti(Exception): pass

def post(url, veri, basliklar, deneme=6, zaman=180):
    for i in range(deneme):
        try:
            req = urllib.request.Request(url, data=json.dumps(veri).encode(), headers={"Content-Type": "application/json", **basliklar})
            with urllib.request.urlopen(req, timeout=zaman) as r: return json.loads(r.read())
        except urllib.error.HTTPError as e:
            tam = e.read().decode(); govde = tam[:300]
            kota = re.findall(r'"quotaId":\s*"([^"]+)"|"quotaValue":\s*"([^"]+)"', tam)
            if kota: govde += "  [kota: " + ", ".join(a or b for a, b in kota) + "]"
            if e.code == 429 and ("perday" in tam.lower().replace("_", "").replace(" ", "") or '"quotaValue": "0"' in tam):
                raise KotaBitti(govde)
            if e.code in (429, 500, 503) and i < deneme - 1:
                bekle = 20 * (i + 1); print(f"   {e.code}, {bekle} sn bekleniyor…", flush=True); time.sleep(bekle); continue
            raise RuntimeError(f"{e.code}: {govde}")

_nv = {}
def nvidia_model():
    if NVIDIA_MODEL: return NVIDIA_MODEL
    if "ad" not in _nv:
        req = urllib.request.Request("https://integrate.api.nvidia.com/v1/models", headers={"Authorization": "Bearer " + os.environ["NVIDIA_KEY"]})
        with urllib.request.urlopen(req, timeout=60) as r: ids = [m["id"] for m in json.loads(r.read())["data"]]
        _nv["ad"] = next((i for k in NVIDIA_TERCIH for i in ids if k in i.lower() and "embed" not in i.lower() and "safety" not in i.lower()), ids[0])
        print("   okuma notları modeli:", _nv["ad"], flush=True)
    return _nv["ad"]

def notlar_uret(meal, s, ayetler):
    satirlar = "\n".join(f"{a}. {meal[str(s)][str(a)]['metin']}" for a in ayetler)
    istem = ("Aşağıda Kur'an'dan bir pasajın Türkçe meali var. Bir erkek okuyucu bunu sesli okuyacak. "
             "Pasajı bütün olarak oku, anlamını ve duygusunu kavra. Her ayet için okuyucuya İNGİLİZCE, en fazla 12 kelimelik "
             "bir okuma talimatı yaz: ton, hız, vurgu (ör. 'grave and solemn, slow, heavy pauses' ya da "
             "'gentle and consoling, warm, unhurried'). Saygılı ve ağırbaşlı kalsın; asla neşeli ya da teatral olmasın. "
             "Ardışık ayetlerde ton gereksiz yere sıçramasın. YALNIZCA JSON döndür: {\"ayet_no\": \"talimat\", ...}\n\n" + satirlar)
    metin = None
    if os.environ.get("NVIDIA_KEY"):
        try:
            y = post("https://integrate.api.nvidia.com/v1/chat/completions",
                     {"model": nvidia_model(), "messages": [{"role": "user", "content": istem}], "temperature": 0.2, "max_tokens": 3000},
                     {"Authorization": "Bearer " + os.environ["NVIDIA_KEY"]}, deneme=2, zaman=420)
            metin = y["choices"][0]["message"]["content"]
        except Exception as e: print("   NVIDIA olmadı, Gemini'ye geçiliyor:", e, flush=True)
    if metin is None:
        y = post(f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_METIN}:generateContent",
                 {"contents": [{"role": "user", "parts": [{"text": istem}]}], "generationConfig": {"temperature": 0.2}},
                 {"x-goog-api-key": os.environ["GEMINI_KEY"]})
        metin = y["candidates"][0]["content"]["parts"][0]["text"]
    m = re.search(r"\{.*\}", metin, re.S)
    return {int(k): v for k, v in json.loads(m.group(0)).items()}

def tts(metin, ses, uslup):
    parca = {"text": metin}
    if uslup and TTS_MODEL.startswith("gemini-2.5"): parca = {"text": f"Read the following Turkish text aloud in this manner: {uslup}\n\n{metin}"}
    elif uslup: parca["speech_metadata"] = {"style": uslup}
    y = post(f"https://generativelanguage.googleapis.com/v1beta/models/{TTS_MODEL}:generateContent",
             {"contents": [{"role": "user", "parts": [parca]}],
              "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {"voiceConfig":
                  {"prebuiltVoiceConfig": {"voiceName": ses}} if TTS_MODEL.startswith("gemini-2.5") else {"voice": ses}}}},
             {"x-goog-api-key": os.environ["GEMINI_KEY"]})
    ham = base64.b64decode(y["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])
    if ham[:4] == b"RIFF":   # WAV başlığını at, yalnız PCM kalsın
        i = ham.find(b"data"); ham = ham[i + 8:]
    return ham

def yaz(yol, parcalar, sr=24000, ara=0.8):
    bos = b"\x00\x00" * int(sr * ara)
    with wave.open(yol, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        for i, p in enumerate(parcalar):
            if i: w.writeframes(bos)
            w.writeframes(p)

if __name__ == "__main__":
    meal = json.load(open(sys.argv[1], encoding="utf-8"))["ayetler"]
    cikti = sys.argv[2]; os.makedirs(cikti, exist_ok=True)
    temiz = lambda t: re.sub(r"\[\d+\]", "", t).replace("’", "'").strip()
    notlar_yol = os.path.join(cikti, "ton-notlar.json")
    tum = json.load(open(notlar_yol)) if os.path.exists(notlar_yol) else {}
    for ad, (s, ayetler) in PASAJLAR.items():
        if ad not in tum:
            print(f"okuma notları: {ad}", flush=True)
            tum[ad] = {str(k): v for k, v in notlar_uret(meal, s, list(ayetler)).items()}
            json.dump(tum, open(notlar_yol, "w"), ensure_ascii=False, indent=1)
        for a in ayetler: print(f"   {s}:{a}  {tum[ad].get(str(a), '')}", flush=True)
    parca_kl = os.path.join(cikti, ".ton-parca"); os.makedirs(parca_kl, exist_ok=True)
    try:
        for tur in ("ton", "duz"):   # önce talimatlı örnekler (karar için en gerekli), en son talimatsız karşılaştırma
          for ses in SESLER:
            for ad, (s, ayetler) in PASAJLAR.items():
                if ad not in SECILI: continue
                if True:
                    yol = os.path.join(cikti, f"{tur}-{ses.lower()}-{ad}.wav")
                    if os.path.exists(yol): continue
                    if tur == "duz" and ses != SESLER[0]: continue   # talimatsız örnek yalnız ilk seste
                    parcalar = []
                    for a in ayetler:
                        pp = os.path.join(parca_kl, f"{tur}-{ses.lower()}-{s}-{a}.pcm")
                        if not os.path.exists(pp):
                            uslup = f"{TEMEL}; {tum[ad].get(str(a), '')}" if tur == "ton" else ""
                            ses_veri = tts(temiz(meal[str(s)][str(a)]["metin"]), ses, uslup)
                            open(pp + ".part", "wb").write(ses_veri)
                            os.replace(pp + ".part", pp); print(f"   {tur} {ses} {s}:{a} ✓", flush=True); time.sleep(ARA)
                        parcalar.append(open(pp, "rb").read())
                    yaz(yol, parcalar); print(f"tamam: {os.path.basename(yol)}", flush=True)
    except KotaBitti as k:
        print(f"\nKota: {k}", flush=True)
        print("Gemini'nin günlük ücretsiz kotası doldu (ya da bu modelin ücretsiz kotası yok). Üretilen ayetler kaydedildi; yarın aynı komutla kaldığı yerden sürer.", flush=True)
