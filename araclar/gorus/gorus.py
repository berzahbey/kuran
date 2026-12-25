"""Her ayet için müfessirlerin ortak ve farklı görüşleri (⚖ farklı görüşler) — arka plan işçisi.
Uygulamadan kaynak paketini alır (mealler + tefsirler), Gemini'nin ve NVIDIA'nın ücretsiz modellerine yazdırır, sonucu uygulamaya kaydeder.
Gemini'de her modelin günlük kotası ayrıdır: biri dolunca sıradakine geçilir, hepsi dolunca yenilenmesi beklenir. Ek modeller: /veri/gorus/modeller.txt
Uygulama yeniden başlasa da etkilenmez; kaldığı yerden sürer. Aynı anda ISCI kadar ayet işlenir.
Günlük: /veri/gorus/gunluk.txt"""
import json, os, re, sys, time, threading, urllib.request, urllib.error

UYG = os.environ.get("UYG", "http://127.0.0.1:8120")
NV = os.environ.get("NVIDIA_KEY", ""); GM = os.environ.get("GEMINI_KEY", "")
ISCI = int(os.environ.get("ISCI", "3"))
TERCIH = ["kimi-k3", "nemotron-3-ultra", "deepseek-v3", "deepseek", "mistral-large", "qwen3", "llama-3.3-70b"]
os.makedirs("/veri/gorus", exist_ok=True)
try: EK = [x.strip() for x in open("/veri/gorus/modeller.txt") if x.strip()]
except OSError: EK = []
GMODEL = ["gemini-3.8-flash", "gemini-3.7-flash", "gemini-3.6-flash", "gemini-3.5-flash"] + [m for m in EK if m.startswith("gemini")]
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

def akis(govde, sinir=1800):
    """NVIDIA cevabını parça parça alır: uzun cevaplarda ağ geçidi zaman aşımına (504) düşülmesin."""
    r = urllib.request.Request("https://integrate.api.nvidia.com/v1/chat/completions", data=json.dumps({**govde, "stream": True}).encode(),
                               headers={"Content-Type": "application/json", "Accept": "text/event-stream", "Authorization": "Bearer " + NV})
    bas, t = time.time(), []
    with urllib.request.urlopen(r, timeout=600) as y:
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
    l = [m for m in EK if not m.startswith("gemini")] if not os.environ.get("NVIDIA_MODEL") else [m.strip() for m in os.environ["NVIDIA_MODEL"].split(",") if m.strip()]   # seçilen modeller önce
    for k in TERCIH:
        for i in uygun:
            if k in i.lower() and i not in l: l.append(i); break
    return l[:5] or ids[:1]

class Kota(Exception): pass
class Yogun(Exception): pass

# model sağlığı: üst üste yoğun cevap veren model bir süre dinlendirilir; kaldırılan model bir daha denenmez
_dinlen = {}; _basari = {}; _hata = {}; _olu = set(); _tazelendi = [time.time()]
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

def ayar(model):
    """Uzun düşünme bütün cevap payını yiyip JSON'a yer bırakmıyor: model başına düşünmeyi kısan ayar."""
    if "glm" in model: return {"reasoning_effort": "low"}
    if "nemotron" in model or "qwen" in model: return {"chat_template_kwargs": {"enable_thinking": False}}
    return {}

def coz(t):
    t = re.sub(r"<think>.*?</think>", "", t, flags=re.S)
    j = re.search(r"\{.*\}", t, re.S)
    if not j: raise ValueError("JSON yok")
    d = json.loads(j.group(0))
    if "onem" not in d or not isinstance(d.get("kelimeler", []), list) or not isinstance(d.get("ayet", []), list): raise ValueError("eksik JSON")
    return d

_gbos = {}
def gemini_yaz(sistem, mesaj):
    son = ""
    for i in range(12):
        hazir = [m for m in GMODEL if _gbos.get(m, 0) <= time.time()]
        if not hazir: raise Kota(son or "bütün Gemini modelleri")
        m = hazir[i % len(hazir)] if son.startswith("yoğun") else hazir[0]
        try:
            y = istek(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent",
                      {"systemInstruction": {"parts": [{"text": sistem}]}, "contents": [{"role": "user", "parts": [{"text": mesaj}]}],
                       "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"}}, {"x-goog-api-key": GM}, 600)
            d = coz("".join(p.get("text", "") for p in y["candidates"][0]["content"]["parts"] if not p.get("thought"))); d["_model"] = m
            return d
        except urllib.error.HTTPError as e:
            g = e.read().decode(errors="ignore"); son = f"{m}: {e.code} {g[:200]}"
            if e.code == 429:
                q = re.findall(r'"quotaValue":\s*"(\d+)"', g)
                if "perday" in g.lower() or '"quotaValue": "0"' in g:
                    simdi = time.time(); yeni = (int(simdi) // 86400) * 86400 + 8 * 3600 + 600   # Pasifik gece yarısı ~08:00 UTC
                    _gbos[m] = yeni if yeni > simdi else yeni + 86400
                    log(f"{m}: günlük kota doldu (sınır {', '.join(q) or '?'})")
                else: time.sleep(65)
            elif e.code in (400, 403, 404): _gbos[m] = time.time() + 86400; log(f"{m} kullanılamıyor: {son[:200]}")
            else: son = "yoğun " + son; time.sleep(20 * min(i + 1, 6))
        except Exception as e: son = f"yoğun {m}: {repr(e)[:200]}"; time.sleep(20)
    raise RuntimeError(son)

def yaz(sistem, mesaj, modeller):
    son = ""
    for i in range(10):
        if not modeller: raise RuntimeError("çalışan NVIDIA modeli yok")
        bekle = min(_dinlen.get(m, 0) for m in modeller) - time.time()   # hepsi dinleniyorsa boşuna deneme
        if bekle > 0: time.sleep(min(bekle, 900))
        model = _siradaki(modeller)[0]
        try:
            d = coz(akis({"model": model, "temperature": 0.2, "max_tokens": 16000, **ayar(model),
                          "messages": [{"role": "system", "content": sistem}, {"role": "user", "content": mesaj}]}))
            _hata[model] = 0; _basari[model] = time.time(); d["_model"] = model
            return d
        except urllib.error.HTTPError as e:
            g = e.read().decode(errors="ignore")[:300]; son = f"{model}: {e.code} {g}"
            if e.code in (404, 410):   # model kaldırılmış (ömrü dolmuş): listeden çıkar, yenisini ara
                with _k:
                    _olu.add(model)
                    if model in modeller: modeller.remove(model)
                    if not modeller: modeller[:] = [m for m in nv_modeller() if m not in _olu]
                log(f"{model} artık yok ({e.code}); listeden çıkarıldı. Kalan: {', '.join(modeller)}")
                continue
            if e.code == 400 and re.search(r"DEGRADED|cannot be invoked|unavailable|not available", g, re.I):
                # model NVIDIA tarafında arızalı: 1 saat dinlendir, hemen sıradakine geç
                if _dinlen.get(model, 0) <= time.time(): log(f"{model.split('/')[-1]} şu an arızalı (NVIDIA); 1 saat dinlendiriliyor")
                _dinlen[model] = time.time() + 3600; time.sleep(2); continue
            if e.code in (429, 500, 502, 503, 504):   # yoğun: bu modeli dinlendir, hemen sıradakini dene
                _hata[model] = _hata.get(model, 0) + 1
                if _hata[model] >= 2: _dinlen[model] = time.time() + 900 * min(4, _hata[model] - 1)
                time.sleep(5); continue
            time.sleep(min(300, 30 * (i + 1)))
        except (TimeoutError, OSError) as e:   # zaman aşımı da yoğunluk sayılır
            son = f"{model}: {repr(e)[:200]}"
            _hata[model] = _hata.get(model, 0) + 1
            # son 3 saatte çalışmış model hemen yine denenir; hiç cevap vermeyen gitgide daha seyrek (en çok 12 saat)
            _dinlen[model] = time.time() + (60 if time.time() - _basari.get(model, 0) < 10800 else min(43200, 900 * 2 ** min(_hata[model], 6)))
            time.sleep(5)
        except Exception as e:
            son = f"{model}: {repr(e)[:250]}"; time.sleep(15)
    raise RuntimeError(son)

def isle(k, modeller=None):
    s, a = k.split(":")
    p = istek(f"{UYG}/api/ayet/{s}/{a}/kaynak")
    d = yaz(p["sistem"], p["mesaj"], modeller) if modeller is not None else gemini_yaz(p["sistem"], p["mesaj"]); m = d.get("_model", "")   # hangi modelin yazdığı kayıtta kalsın
    d.setdefault("kelimeler", []); d.setdefault("ayet", [])
    istek(f"{UYG}/api/ayet/{s}/{a}/analiz-kaydet", d)
    d["_model"] = m
    return d

if __name__ == "__main__":
    if not NV and not GM: sys.exit("Anahtar yok")
    modeller = []
    if NV:
        try: modeller = nv_modeller()
        except Exception as e: log("NVIDIA listesi alınamadı:", str(e)[:150])
    log(f"Başladı: Gemini {', '.join(GMODEL) if GM else 'yok'} | NVIDIA {', '.join(modeller) or 'yok'}")
    def yazdi(k, d): log(f"{k} önem {d.get('onem')} [{d.get('_model', '').split('/')[-1]}]  {str(d.get('ozet', ''))[:80]}")
    while True:
        try: eksik = istek(f"{UYG}/api/analiz/eksik")
        except Exception as e: log("uygulamaya ulaşılamadı:", e); time.sleep(120); continue
        if not eksik: log("Bitti: bütün ayetler analiz edildi."); time.sleep(86400); continue
        log(f"{len(eksik)} ayet kaldı")
        sira = list(eksik); hatali = []
        def al():
            with _k: return sira.pop(0) if sira else None
        def gemini_calis():
            while (k := al()):
                try: yazdi(k, isle(k))
                except Kota:
                    with _k: sira.insert(0, k)
                    bekle = min(_gbos.get(m, 0) for m in GMODEL) - time.time()
                    log(f"Gemini kotaları doldu, {max(0, bekle) / 3600:.1f} saat sonra sürecek")
                    while sira and min(_gbos.get(m, 0) for m in GMODEL) > time.time(): time.sleep(60)
                except Exception as e: log(f"{k} olmadı (sonra yeniden): {str(e)[:200]}"); hatali.append(k)
        def nvidia_calis():
            while (k := al()):
                tazele(modeller)
                try: yazdi(k, isle(k, modeller))
                except Exception as e:   # ayet kuyruğa döner: NVIDIA çalışmazken ayetler boşa harcanmasın
                    log(f"NVIDIA şu an cevap vermiyor, 1 saat ara: {str(e)[:150]}")
                    with _k: sira.insert(0, k)
                    time.sleep(3600)
        th = ([threading.Thread(target=gemini_calis)] if GM else []) + ([threading.Thread(target=nvidia_calis) for _ in range(ISCI)] if NV else [])
        for t in th: t.start()
        for t in th: t.join()
        if hatali: time.sleep(300)
