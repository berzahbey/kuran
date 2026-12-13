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

def nv_model():
    if os.environ.get("NVIDIA_MODEL"): return os.environ["NVIDIA_MODEL"]
    ids = [m["id"] for m in istek("https://integrate.api.nvidia.com/v1/models", baslik={"Authorization": "Bearer " + NV})["data"]]
    return next((i for k in TERCIH for i in ids if k in i.lower() and not any(x in i.lower() for x in ("embed", "safety", "guard", "reward", "vl", "coder"))), ids[0])

class Kota(Exception): pass

def yaz(sistem, mesaj, model):
    son = ""
    for i in range(6):
        try:
            if NV:
                y = istek("https://integrate.api.nvidia.com/v1/chat/completions",
                          {"model": model, "temperature": 0.2, "max_tokens": 8000,
                           "messages": [{"role": "system", "content": sistem}, {"role": "user", "content": mesaj}]},
                          {"Authorization": "Bearer " + NV})
                m = y["choices"][0]["message"]; t = m.get("content") or m.get("reasoning_content") or ""
            else:
                y = istek(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                          {"systemInstruction": {"parts": [{"text": sistem}]}, "contents": [{"role": "user", "parts": [{"text": mesaj}]}],
                           "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"}}, {"x-goog-api-key": GM})
                t = y["candidates"][0]["content"]["parts"][0]["text"]
            t = re.sub(r"<think>.*?</think>", "", t, flags=re.S)
            j = re.search(r"\{.*\}", t, re.S)
            if not j: raise ValueError("JSON yok")
            return json.loads(j.group(0))
        except urllib.error.HTTPError as e:
            g = e.read().decode(errors="ignore")[:300]; son = f"{e.code} {g}"
            if e.code == 429 and ("day" in g.lower() or not NV): raise Kota(g)
            time.sleep(min(300, 30 * (i + 1)))
        except Exception as e:
            son = repr(e)[:300]; time.sleep(15 * (i + 1))
    raise RuntimeError(son)

def isle(k, model):
    s, a = k.split(":")
    p = istek(f"{UYG}/api/ayet/{s}/{a}/kaynak")
    d = yaz(p["sistem"], p["mesaj"], model)
    d.setdefault("kelimeler", []); d.setdefault("ayet", [])
    istek(f"{UYG}/api/ayet/{s}/{a}/analiz-kaydet", d)
    return d

if __name__ == "__main__":
    if not NV and not GM: sys.exit("Anahtar yok")
    model = nv_model() if NV else os.environ.get("GEMINI_MODEL", "gemini-flash-latest")
    log(f"Başladı: {'NVIDIA' if NV else 'Gemini'} {model}, {ISCI} işçi")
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
                try:
                    d = isle(k, model); log(f"{k} önem {d.get('onem')}  {str(d.get('ozet', ''))[:90]}")
                except Kota as e:
                    log("Günlük kota doldu, 1 saat bekleniyor:", str(e)[:150]); sira.insert(0, k); time.sleep(3600)
                except Exception as e:
                    log(f"{k} olmadı (sonra yeniden): {str(e)[:200]}"); hatali.append(k)
        th = [threading.Thread(target=calis) for _ in range(ISCI)]
        for t in th: t.start()
        for t in th: t.join()
        if hatali: time.sleep(600)
