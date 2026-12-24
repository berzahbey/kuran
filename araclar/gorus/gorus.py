"""Her ayet için müfessirlerin ortak ve farklı görüşleri (⚖ farklı görüşler) — arka plan işçisi.
Uygulamadan kaynak paketini alır (mealler + tefsirler), NVIDIA'nın ücretsiz modeline (yoksa Gemini) yazdırır, sonucu uygulamaya kaydeder.
Uygulama yeniden başlasa da etkilenmez; kaldığı yerden sürer. Aynı anda ISCI kadar ayet işlenir.
Günlük: /veri/gorus/gunluk.txt"""
import json, os, re, sys, time, threading, urllib.request, urllib.error

UYG = os.environ.get("UYG", "http://127.0.0.1:8120")
NV = os.environ.get("NVIDIA_KEY", ""); GM = os.environ.get("GEMINI_KEY", "")
ISCI = int(os.environ.get("ISCI", "2"))
TERCIH = ["kimi-k3", "nemotron-3-ultra", "deepseek-v3", "deepseek", "mistral-large", "qwen3", "llama-3.3-70b"]
os.makedirs("/veri/gorus", exist_ok=True)
_k = threading.Lock()

def log(*x):
    m = time.strftime("%Y-%m-%d %H:%M:%S ") + " ".join(str(i) for i in x)
    with _k:
        print(m, flush=True); open("/veri/gorus/gunluk.txt", "a").write(m + "\n")

try: ISCI_ANAHTAR = open("/veri/.isci-anahtar").read().strip()
except OSError: ISCI_ANAHTAR = ""

def istek(url, veri=None, baslik=None, zaman=900):
    b = {"Content-Type": "application/json", **(baslik or {})}
    if url.startswith(UYG): b["X-Isci"] = ISCI_ANAHTAR
    r = urllib.request.Request(url, data=None if veri is None else json.dumps(veri).encode(), headers=b, method="GET" if veri is None else "POST")
    with urllib.request.urlopen(r, timeout=zaman) as y: return json.loads(y.read())

def akis(govde, sinir=1500):
    """NVIDIA cevabını parça parça alır: uzun cevaplarda ağ geçidi zaman aşımına (504) düşülmesin."""
    r = urllib.request.Request("https://integrate.api.nvidia.com/v1/chat/completions", data=json.dumps({**govde, "stream": True}).encode(),
                               headers={"Content-Type": "application/json", "Accept": "text/event-stream", "Authorization": "Bearer " + NV})
    bas, t = time.time(), []
    with urllib.request.urlopen(r, timeout=300) as y:
        for s in y:
            if time.time() - bas > sinir: raise TimeoutError("cevap çok uzun sürdü")
            s = s.decode("utf-8", "ignore").strip()
            if not s.startswith("data:") or s[5:].strip() == "[DONE]": continue
            c = json.loads(s[5:]).get("choices") or []
            if c: t.append((c[0].get("delta") or {}).get("content") or "")
    return "".join(t)

def nv_modeller():
    """Tercih sırasıyla birkaç model: biri yoğunsa (503/504) sıradakine geçilir."""
    ids = [m["id"] for m in istek("https://integrate.api.nvidia.com/v1/models", baslik={"Authorization": "Bearer " + NV})["data"]]
    uygun = [i for i in ids if not any(x in i.lower() for x in ("embed", "safety", "guard", "reward", "vl", "coder", "vision", "parse", "rerank"))]
    l = [] if not os.environ.get("NVIDIA_MODEL") else [m.strip() for m in os.environ["NVIDIA_MODEL"].split(",") if m.strip()]   # seçilen modeller önce
    for k in TERCIH:
        for i in uygun:
            if k in i.lower() and i not in l: l.append(i); break
    return l[:5] or ids[:1]

class Kota(Exception): pass
class Yogun(Exception): pass

# model sağlığı: üst üste yoğun cevap veren model bir süre dinlendirilir; kaldırılan model bir daha denenmez
_dinlen = {}; _hata = {}; _olu = set(); _tazelendi = [time.time()]
def tazele(modeller):
    """Saatte bir NVIDIA model listesini yeniler (yeni çıkan iyi modeller eklensin, kalkanlar düşsün)."""
    if time.time() - _tazelendi[0] < 3600: return
    _tazelendi[0] = time.time()
    try:
        yeni = [m for m in nv_modeller() if m not in _olu]
        if yeni and yeni != modeller:
            with _k: modeller[:] = yeni
            log("Model listesi yenilendi:", ", ".join(yeni))
    except Exception as e: log("model listesi yenilenemedi:", str(e)[:120])
def _siradaki(modeller):
    simdi = time.time()
    hazir = [m for m in modeller if _dinlen.get(m, 0) <= simdi]
    return hazir or sorted(modeller, key=lambda m: _dinlen.get(m, 0))[:1]

def yaz(sistem, mesaj, modeller):
    son = ""
    for i in range(10):
        if NV:   # bütün modeller dinleniyorsa boşuna denemeyip ilki uyanana kadar bekle
            bekle = min(_dinlen.get(m, 0) for m in modeller) - time.time()
            if bekle > 0: time.sleep(min(bekle, 900))
        model = _siradaki(modeller)[0] if NV else modeller[0]
        try:
            if NV:
                t = akis({"model": model, "temperature": 0.2, "max_tokens": 16000,
                          "messages": [{"role": "system", "content": sistem}, {"role": "user", "content": mesaj}]})
            else:
                y = istek(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                          {"systemInstruction": {"parts": [{"text": sistem}]}, "contents": [{"role": "user", "parts": [{"text": mesaj}]}],
                           "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"}}, {"x-goog-api-key": GM})
                t = y["candidates"][0]["content"]["parts"][0]["text"]
            t = re.sub(r"<think>.*?</think>", "", t, flags=re.S)
            j = re.search(r"\{.*\}", t, re.S)
            if not j: raise ValueError("JSON yok")
            d = json.loads(j.group(0)); _hata[model] = 0; d["_model"] = model
            return d
        except urllib.error.HTTPError as e:
            g = e.read().decode(errors="ignore")[:300]; son = f"{model}: {e.code} {g}"
            if e.code == 429 and ("day" in g.lower() or not NV): raise Kota(g)
            if NV and e.code in (404, 410):   # model kaldırılmış (ömrü dolmuş): listeden çıkar, yenisini ara
                with _k:
                    _olu.add(model)
                    if model in modeller: modeller.remove(model)
                    if not modeller: modeller[:] = [m for m in nv_modeller() if m not in _olu]
                log(f"{model} artık yok ({e.code}); listeden çıkarıldı. Kalan: {', '.join(modeller)}")
                continue
            if NV and e.code == 400 and re.search(r"DEGRADED|cannot be invoked|unavailable|not available", g, re.I):
                # model NVIDIA tarafında arızalı: 1 saat dinlendir, hemen sıradakine geç
                if _dinlen.get(model, 0) <= time.time(): log(f"{model.split('/')[-1]} şu an arızalı (NVIDIA); 1 saat dinlendiriliyor")
                _dinlen[model] = time.time() + 3600; time.sleep(2); continue
            if NV and e.code in (429, 500, 502, 503, 504):   # yoğun: bu modeli dinlendir, hemen sıradakini dene
                _hata[model] = _hata.get(model, 0) + 1
                if _hata[model] >= 2: _dinlen[model] = time.time() + 900 * min(4, _hata[model] - 1)
                time.sleep(5); continue
            time.sleep(min(300, 30 * (i + 1)))
        except (TimeoutError, OSError) as e:   # zaman aşımı da yoğunluk sayılır
            son = f"{model}: {repr(e)[:200]}"
            if NV: _hata[model] = _hata.get(model, 0) + 1; _dinlen[model] = time.time() + 900
            time.sleep(5)
        except Exception as e:
            son = f"{model}: {repr(e)[:250]}"; time.sleep(15)
    raise RuntimeError(son)

def isle(k, modeller):
    s, a = k.split(":")
    p = istek(f"{UYG}/api/ayet/{s}/{a}/kaynak")
    d = yaz(p["sistem"], p["mesaj"], modeller); m = d.get("_model", "")   # hangi modelin yazdığı kayıtta kalsın
    d.setdefault("kelimeler", []); d.setdefault("ayet", [])
    istek(f"{UYG}/api/ayet/{s}/{a}/analiz-kaydet", d)
    d["_model"] = m
    return d

if __name__ == "__main__":
    if not NV and not GM: sys.exit("Anahtar yok")
    modeller = nv_modeller() if NV else [os.environ.get("GEMINI_MODEL", "gemini-flash-latest")]
    log(f"Başladı: {'NVIDIA' if NV else 'Gemini'} {', '.join(modeller)}, {ISCI} işçi")
    while True:
        try: eksik = istek(f"{UYG}/api/analiz/eksik")
        except Exception as e: log("uygulamaya ulaşılamadı:", e); time.sleep(120); continue
        if not eksik: log("Bitti: bütün ayetler analiz edildi."); time.sleep(86400); continue
        log(f"{len(eksik)} ayet kaldı")
        sira = list(eksik); hatali = []
        def calis():
            while True:
                with _k:
                    if not sira: return
                    k = sira.pop(0)
                if NV: tazele(modeller)
                try:
                    d = isle(k, modeller); log(f"{k} önem {d.get('onem')} [{d.get('_model', '').split('/')[-1]}]  {str(d.get('ozet', ''))[:80]}")
                except Kota as e:
                    log("Günlük kota doldu, 1 saat bekleniyor:", str(e)[:150]); sira.insert(0, k); time.sleep(3600)
                except Exception as e:
                    log(f"{k} olmadı (sonra yeniden): {str(e)[:200]}"); hatali.append(k)
        th = [threading.Thread(target=calis) for _ in range(ISCI)]
        for t in th: t.start()
        for t in th: t.join()
        if hatali: time.sleep(300)
