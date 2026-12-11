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
TTS_MODEL = os.environ.get("TTS_MODEL", "gemini-3.1-flash-tts-preview")
TTS_MODELLER = os.environ.get("TTS_MODELLER", "gemini-3.1-flash-tts-preview,gemini-3.8-flash-lite-tts").split(",")
NVIDIA_MODEL = os.environ.get("NVIDIA_MODEL", "")   # boşsa listeden seçilir
NVIDIA_TERCIH = ["kimi-k3", "nemotron-3-ultra", "mistral-large", "kimi", "deepseek", "llama-3.3-70b"]
GEMINI_METIN = os.environ.get("GEMINI_METIN_MODEL", "gemini-flash-latest")
TEMEL = "reverent, dignified narration of scripture, never cheerful, never theatrical"

class KotaBitti(Exception): pass
class SesYok(Exception): pass

# Kutsal metin okuması: kıyamet, azap, savaş anlatan ayetler filtreye takılmasın diye en gevşek seviye
GUVENLIK = [{"category": c, "threshold": "BLOCK_NONE"} for c in
            ("HARM_CATEGORY_HARASSMENT", "HARM_CATEGORY_HATE_SPEECH", "HARM_CATEGORY_SEXUALLY_EXPLICIT", "HARM_CATEGORY_DANGEROUS_CONTENT")]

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

_metadatasiz = set()   # speech_metadata desteklemeyen modeller: tarz metnin başına talimat olarak yazılır

def tts(metin, ses, uslup, model=None):
    model = model or TTS_MODEL
    duz = model.startswith("gemini-2.5") or model in _metadatasiz
    if uslup and duz:
        parca = {"text": f"[{uslup}]\n\n{metin}"}   # bu modellerde tarz da satır içi etiketle verilir
    else:
        parca = {"text": metin}
        if uslup: parca["speech_metadata"] = {"style": uslup}
    try:
        y = post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                 {"contents": [{"role": "user", "parts": [parca]}],
                  "safetySettings": GUVENLIK,
                  "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {"voiceConfig":
                      {"prebuiltVoiceConfig": {"voiceName": ses}} if model.startswith("gemini-2.5") else {"voice": ses}}}},
                 {"x-goog-api-key": os.environ["GEMINI_KEY"]})
    except RuntimeError as e:
        if "safety" in str(e).lower() and "safetySettings" in str(e) and GUVENLIK:
            GUVENLIK.clear(); print(f"   {model}: güvenlik ayarı kabul edilmedi, ayarsız deneniyor", flush=True)
            return tts(metin, ses, uslup, model)
        if "Speech metadata is not supported" in str(e) and model not in _metadatasiz:
            _metadatasiz.add(model); print(f"   {model}: tarz alanını desteklemiyor, talimat metnin başına yazılıyor", flush=True)
            return tts(metin, ses, uslup, model)
        raise
    aday = (y.get("candidates") or [{}])[0]
    parcalar_ = (aday.get("content") or {}).get("parts") or []
    ses_parca = next((p for p in parcalar_ if "inlineData" in p), None)
    if not ses_parca:
        metin_cevap = " ".join(p.get("text", "") for p in parcalar_)[:200]
        raise SesYok(f"finishReason={aday.get('finishReason')} {y.get('promptFeedback') or ''} {metin_cevap}".strip())
    ham = base64.b64decode(ses_parca["inlineData"]["data"])
    if aday.get("finishReason") not in (None, "STOP"):
        print(f"   uyarı: finishReason={aday.get('finishReason')}", flush=True)
    if ham[:4] == b"RIFF":   # WAV başlığını at, yalnız PCM kalsın
        i = ham.find(b"data"); ham = ham[i + 8:]
    return ham

def pasaj_metni(ayet_metinleri, notlar):
    """Bütün pasaj tek istekte: her ayetin başında kendi okuma talimatı (satır içi etiket), ayetler arasında uzun duraklama."""
    parca = []
    for metin, n in zip(ayet_metinleri, notlar):
        etiket = f"[{n.rstrip('.')}] " if n else ""
        parca.append(etiket + metin)
    return "\n\n[long pause]\n\n".join(parca)

def sessizlikte_bol(pcm, n, sr=24000):
    """16 bit PCM sesi n parçaya böler: en uzun n-1 sessizliğin ortasından keser. Bölünemezse None."""
    import array
    a = array.array("h"); a.frombytes(pcm[:len(pcm) // 2 * 2])
    pencere = sr // 50   # 20 ms
    sessiz = []
    for i in range(0, len(a) - pencere, pencere):
        parca = a[i:i + pencere]
        sessiz.append(max(abs(x) for x in parca) < 700)
    araliklar, bas = [], None
    for i, s in enumerate(sessiz + [False]):
        if s and bas is None: bas = i
        if not s and bas is not None:
            if bas > 0 and i < len(sessiz): araliklar.append((i - bas, bas, i))   # baştaki/sondaki sessizlik sayılmaz
            bas = None
    if n == 1: return [pcm]
    if len(araliklar) < n - 1: return None
    secilen = sorted(sorted(araliklar, reverse=True)[:n - 1], key=lambda x: x[1])
    if secilen[-1][0] < 15: return None   # 300 ms'den kısa sessizlikler ayet arası sayılmaz
    kesimler = [((b + s) // 2) * pencere * 2 for _, b, s in secilen]
    sinir = [0] + kesimler + [len(pcm)]
    return [pcm[sinir[i]:sinir[i + 1]] for i in range(n)]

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
    kotasi_biten = set()
    try:
        for tur in ("ton", "duz"):   # önce talimatlı örnekler, sonra talimatsız karşılaştırma
          for model in TTS_MODELLER:
            kisa = model.replace("gemini-", "").replace("-tts", "").replace("-preview", "")
            for ses in SESLER:
              for ad, (s, ayetler) in PASAJLAR.items():
                if ad not in SECILI: continue
                yol = os.path.join(cikti, f"{tur}-{kisa}-{ses.lower()}-{ad}.wav")
                if os.path.exists(yol): continue
                ayetler = list(ayetler)
                metinler = [temiz(meal[str(s)][str(a)]["metin"]) for a in ayetler]
                # Ayet ayet etiket modelin ayet atlamasına yol açtı (Duhâ denemesi); tarz pasajın geneline tek talimatla verilir.
                orta = tum[ad].get(str(ayetler[len(ayetler) // 2]), "")
                govde = pasaj_metni(metinler, [""] * len(metinler))
                uslup = (f"{TEMEL}; {orta.rstrip('.')}" if orta else TEMEL) if tur == "ton" else ""
                if model in kotasi_biten: continue
                print(f"   {tur} {kisa} {ses} {ad} ({len(ayetler)} ayet, tek istek)…", flush=True)
                try: pcm = tts(govde, ses, uslup, model)
                except KotaBitti as k:
                    kotasi_biten.add(model); print(f"   {kisa}: günlük ücretsiz kota doldu, bu model yarın sürer. ({k})", flush=True); continue
                except (SesYok, RuntimeError) as e:
                    print(f"   !!! ses gelmedi: {e}", flush=True)
                    if tur == "ton":   # talimat mı sorun, içerik mi? talimatsız bir kez dene
                        try:
                            tts(pasaj_metni(metinler, [""] * len(metinler)), ses, "", model)
                            print("   → talimatsız okununca ses geliyor: sorun talimat biçiminde", flush=True)
                        except KotaBitti: kotasi_biten.add(model)
                        except Exception as e2: print(f"   → talimatsız da ses gelmedi ({e2}): sorun metin/içerikte", flush=True)
                        time.sleep(ARA)
                    continue
                time.sleep(ARA)
                sure_sn = len(pcm) / 48000; beklenen = sum(len(m) for m in metinler) / 22   # Türkçe okuma ~20-25 harf/sn
                if sure_sn < beklenen * 0.5:
                    print(f"   !!! ses yarıda kesilmiş: {sure_sn:.0f} sn (beklenen ~{beklenen:.0f} sn) — kaydedilmedi", flush=True)
                    yaz(yol.replace(".wav", "-KESIK.wav"), [pcm], ara=0); continue
                yaz(yol, [pcm], ara=0); print(f"tamam: {os.path.basename(yol)} ({sure_sn:.0f} sn)", flush=True)
                bol = sessizlikte_bol(pcm, len(ayetler))
                if bol:
                    for a, p in zip(ayetler, bol): open(os.path.join(parca_kl, f"{tur}-{kisa}-{ses.lower()}-{s}-{a}.pcm"), "wb").write(p)
                    print(f"   ayetlere bölündü: {len(bol)} parça ✓", flush=True)
                else:
                    print(f"   ayetlere bölünemedi (sessizlikler belirgin değil)", flush=True)
    finally:
        if kotasi_biten: print("\nKotası dolan modeller yarın aynı komutla kaldığı yerden sürer:", ", ".join(kotasi_biten), flush=True)
