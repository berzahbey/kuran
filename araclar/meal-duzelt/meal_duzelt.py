# Türkçe meal düzeltmelerini (Aralık 2026 incelemesi) uygulamaya yazar ve değişen ayetlerin Osmanlıcasını yeniler.
# Uygulama konteynerinin içinde çalışır:
#   docker exec -i -e OSM_CEVIRICI_URL=http://172.17.0.1:8089 kuran-calisma python3 - kontrol < meal_duzelt.py
#   docker exec -i -e OSM_CEVIRICI_URL=http://172.17.0.1:8089 kuran-calisma python3 - uygula  < meal_duzelt.py
#   docker exec -i kuran-calisma python3 - geri < meal_duzelt.py      (en son yedeği geri yükler)
# Veri: /veri/meal-duzeltilmis.json  {"s:a": {"eski", "eski_dip", "tr", "dip"}}  (bu klasördeki dosya /veri'ye kopyalanır)
import sys, os, re, json, time, sqlite3, urllib.request, urllib.parse

VERI = os.path.dirname(os.path.abspath(os.environ.get("KURAN_DB", "/veri/kuran.db")))
DB = os.environ.get("KURAN_DB", os.path.join(VERI, "kuran.db"))
OSM_URL = os.environ.get("OSM_CEVIRICI_URL", "http://172.17.0.1:8089").rstrip("/")
TEMEL = os.environ.get("KURAN_TEMEL_MEAL", "zahir")
VERIDOSYA = os.path.join(VERI, "meal-duzeltilmis.json")
DUZ = os.path.join(VERI, "osm-duzeltme.json")
HANE = "٠١٢٣٤٥٦٧٨٩"

def db():
    c = sqlite3.connect(DB, timeout=120); c.row_factory = sqlite3.Row; return c
def yukle(yol, bos):
    try: return json.load(open(yol, encoding="utf-8"))
    except Exception: return bos
def kaydet(yol, v):
    g = yol + ".part"; json.dump(v, open(g, "w", encoding="utf-8"), ensure_ascii=False); os.replace(g, yol)

def mevcut(c, s, a):
    """Ayetin şu anki Türkçe ve Osmanlıcası; yalın meal satırı varsa o, yoksa temel meal."""
    r = c.execute("SELECT metin, dipnotlar, metin_osm, dipnotlar_osm FROM yalin_meal WHERE s=? AND a=? AND metin IS NOT NULL AND metin!=''", (s, a)).fetchone()
    if r: return {"kaynak": "yalin", "tr": r["metin"], "dip": json.loads(r["dipnotlar"] or "[]"), "osm": r["metin_osm"] or "", "osm_dip": json.loads(r["dipnotlar_osm"] or "[]")}
    def m(i): x = c.execute("SELECT metin FROM meal WHERE id=? AND s=? AND a=?", (i, s, a)).fetchone(); return x["metin"] if x else ""
    def d(i): x = c.execute("SELECT dipnotlar FROM meal_dipnot WHERE id=? AND s=? AND a=?", (i, s, a)).fetchone(); return json.loads(x["dipnotlar"] or "[]") if x else []
    return {"kaynak": "temel", "tr": m(TEMEL), "dip": d(TEMEL), "osm": m(TEMEL + "-osm"), "osm_dip": d(TEMEL + "-osm")}

def cevir(metinler):   # osm_yenile.py ile aynı yöntem
    giris = "\n".join(re.sub(r"\[(\d+)\]", lambda m: f" QQ{m.group(1)} ", x.replace("\n", " ")) for x in metinler)
    veri = urllib.parse.urlencode({"text": giris, "turkce": "false"}).encode()
    with urllib.request.urlopen(urllib.request.Request(OSM_URL + "/api/upload-text", data=veri, method="POST"), timeout=120) as r:
        is_id = json.loads(r.read())["job_id"]
    for _ in range(1800):
        with urllib.request.urlopen(f"{OSM_URL}/api/status/{is_id}", timeout=30) as r: d = json.loads(r.read())
        if d.get("ready"): break
        if d.get("error"): raise RuntimeError("çevirici: " + str(d["error"]))
        time.sleep(1)
    with urllib.request.urlopen(f"{OSM_URL}/api/download/{is_id}", timeout=120) as r: cikti = r.read().decode("utf-8")
    s = cikti.replace("\r", "").split("\n")
    if len(s) < len(metinler): raise RuntimeError(f"çevirici {len(metinler)} satır yerine {len(s)} döndürdü")
    def geri(o):
        o = re.sub(r"\s*ق([١٢٣٤٥٦٧٨٩٠]+)\s*", lambda m: "[" + "".join(str(HANE.index(ch)) for ch in m.group(1)) + "] ", o)
        return re.sub(r"\]\s+([.،؛:!؟,])", r"]\1", o).replace(" [", "[").strip()
    return [geri(x) for x in s[:len(metinler)]]

HARF = "\\w\u064B-\u065F\u0670\u200c"
def _desen(k): return r"(?<![" + HARF + r"])" + re.escape(k) + r"(?![" + HARF + r"])"
def duzelt(metin, tablo, eski=""):
    if isinstance(tablo, dict) and "kurallar" in tablo:
        for e, y, d in tablo["kurallar"]:
            if d != y and re.search(_desen(e), eski or "") and re.search(_desen(y), metin or ""):
                metin = re.sub(_desen(y), d, metin)
    return metin

def anahtar(k): s, a = k.split(":"); return int(s), int(a)

def k_kontrol():
    v = yukle(VERIDOSYA, None)
    if not v: sys.exit(f"{VERIDOSYA} yok")
    c = db(); farkli = []; zaten = 0
    for k, x in v.items():
        m = mevcut(c, *anahtar(k))
        if m["tr"] == x["tr"] and m["dip"] == x["dip"]: zaten += 1
        elif m["tr"] != x["eski"] or m["dip"] != x["eski_dip"]: farkli.append(k)
    print(f"{len(v)} düzeltilecek ayet · {zaten} zaten güncel · {len(farkli)} ayette veritabanındaki metin beklenenden farklı")
    for k in farkli[:20]: print("  farklı:", k)
    return farkli

def k_uygula():
    farkli = k_kontrol()
    if farkli and "--zorla" not in sys.argv: sys.exit("Bu ayetler beklenenden farklı; yine de yazmak için: uygula --zorla")
    v = yukle(VERIDOSYA, {}); tablo = yukle(DUZ, {}); c = db()
    eski = {k: mevcut(c, *anahtar(k)) for k in v}
    yedek = os.path.join(VERI, time.strftime("meal-eski-yedek-%Y%m%d-%H%M.json")); kaydet(yedek, eski)
    print(f"Yedek: {yedek}\nOsmanlıca çevriliyor ({OSM_URL})…", flush=True)
    anahtarlar = sorted(v, key=anahtar); osm = {}
    for i in range(0, len(anahtarlar), 60):
        parca = anahtarlar[i:i + 60]; metinler = []
        for k in parca: metinler += [v[k]["tr"]] + v[k]["dip"]
        for deneme in range(3):
            try: sonuc = cevir(metinler); break
            except Exception as e: print(f"  hata ({e}), yeniden…", flush=True); time.sleep(10)
        else: sys.exit("Çevirici çalışmıyor; Türkçe meal yazılmadı.")
        j = 0
        for k in parca:
            n = len(v[k]["dip"]); et = " ".join([eski[k]["osm"]] + eski[k]["osm_dip"])
            osm[k] = (duzelt(sonuc[j], tablo, et), [duzelt(x, tablo, et) for x in sonuc[j + 1:j + 1 + n]]); j += 1 + n
        print(f"  {min(i + 60, len(anahtarlar))}/{len(anahtarlar)}", flush=True)
    for k in anahtarlar:
        s, a = anahtar(k); x = v[k]; mo, do = osm[k]; dj = json.dumps(x["dip"], ensure_ascii=False); doj = json.dumps(do, ensure_ascii=False)
        if eski[k]["kaynak"] == "yalin":
            c.execute("UPDATE yalin_meal SET metin=?, dipnotlar=?, metin_osm=?, dipnotlar_osm=?, guncelleme=datetime('now') WHERE s=? AND a=?", (x["tr"], dj, mo, doj, s, a))
        if c.execute("SELECT 1 FROM meal WHERE id=? AND s=? AND a=?", (TEMEL, s, a)).fetchone() or eski[k]["kaynak"] == "temel":
            c.execute("INSERT OR REPLACE INTO meal(id,s,a,metin) VALUES(?,?,?,?)", (TEMEL, s, a, x["tr"]))
            c.execute("INSERT OR REPLACE INTO meal_dipnot(id,s,a,dipnotlar) VALUES(?,?,?,?)", (TEMEL, s, a, dj))
            c.execute("INSERT OR REPLACE INTO meal(id,s,a,metin) VALUES(?,?,?,?)", (TEMEL + "-osm", s, a, mo))
            c.execute("INSERT OR REPLACE INTO meal_dipnot(id,s,a,dipnotlar) VALUES(?,?,?,?)", (TEMEL + "-osm", s, a, doj))
    c.commit()
    print(f"{len(anahtarlar)} ayetin Türkçesi ve Osmanlıcası güncellendi.")

def k_geri():
    yedekler = sorted(f for f in os.listdir(VERI) if f.startswith("meal-eski-yedek-"))
    if not yedekler: sys.exit("yedek yok")
    y = yukle(os.path.join(VERI, yedekler[-1]), {}); c = db()
    for k, m in y.items():
        s, a = anahtar(k); dj = json.dumps(m["dip"], ensure_ascii=False); doj = json.dumps(m["osm_dip"], ensure_ascii=False)
        if m["kaynak"] == "yalin":
            c.execute("UPDATE yalin_meal SET metin=?, dipnotlar=?, metin_osm=?, dipnotlar_osm=? WHERE s=? AND a=?", (m["tr"], dj, m["osm"], doj, s, a))
        else:
            c.execute("INSERT OR REPLACE INTO meal(id,s,a,metin) VALUES(?,?,?,?)", (TEMEL, s, a, m["tr"]))
            c.execute("INSERT OR REPLACE INTO meal_dipnot(id,s,a,dipnotlar) VALUES(?,?,?,?)", (TEMEL, s, a, dj))
            c.execute("INSERT OR REPLACE INTO meal(id,s,a,metin) VALUES(?,?,?,?)", (TEMEL + "-osm", s, a, m["osm"]))
            c.execute("INSERT OR REPLACE INTO meal_dipnot(id,s,a,dipnotlar) VALUES(?,?,?,?)", (TEMEL + "-osm", s, a, doj))
    c.commit(); print(f"{len(y)} ayet geri yüklendi ({yedekler[-1]})")

{"kontrol": k_kontrol, "uygula": k_uygula, "geri": k_geri}.get(sys.argv[1] if len(sys.argv) > 1 else "", lambda: sys.exit("kullanım: kontrol | uygula | geri"))()
