# Türkçe mealin Osmanlıcasını güncel Osmanlıca çeviriciyle yeniden üretir, eskisiyle karşılaştırır, onaylanınca yazar.
# Uygulama konteynerinin içinde çalışır (veritabanı ve çevirici adresi oradan alınır):
#   docker exec -i kuran-calisma python3 - cevir  < osm_yenile.py   → yeni Osmanlıca (/veri/osm-yeni.json; kaldığı yerden devam eder)
#   docker exec -i kuran-calisma python3 - rapor  < osm_yenile.py   → /veri/osm-farklar.json + /veri/osm-karsilastirma.html
#   docker exec -i kuran-calisma python3 - uygula < osm_yenile.py   → eskiyi yedekler, yeniyi uygulamaya yazar
# Düzeltme: /veri/osm-duzeltme.json  {"kurallar": [[eski, yeni, doğrusu], …]}
#   Bir ayette eski Osmanlıcada "eski", yenisinde "yeni" varsa o ayette "yeni" → "doğrusu" (doğrusu = eski ise eski yazım korunur).
#   Yalnız o değişikliğin olduğu ayetlere uygulanır; başka ayetlerdeki aynı yazıma dokunmaz.
#   Aralık 2026 incelemesinin kuralları bu klasördeki osm-duzeltme.json dosyasındadır (/veri'ye kopyalanır).
import sys, os, re, json, time, sqlite3, urllib.request, urllib.parse, difflib, html
from collections import Counter, defaultdict

VERI = os.path.dirname(os.path.abspath(os.environ.get("KURAN_DB", "/veri/kuran.db")))
DB = os.environ.get("KURAN_DB", os.path.join(VERI, "kuran.db"))
OSM_URL = os.environ.get("OSM_CEVIRICI_URL", "http://host.docker.internal:8089").rstrip("/")
TEMEL = os.environ.get("KURAN_TEMEL_MEAL", "zahir")
YENI = os.path.join(VERI, "osm-yeni.json")
DUZ = os.path.join(VERI, "osm-duzeltme.json")
HANE = "٠١٢٣٤٥٦٧٨٩"

def db():
    c = sqlite3.connect(DB, timeout=120); c.row_factory = sqlite3.Row; return c

def ogeler(c):
    """Her ayet: Türkçe meal + dipnotlar ve şu anki Osmanlıcası (yalın meal satırı varsa o, yoksa temel meal)."""
    d = {}
    dip = defaultdict(lambda: ["[]", "[]"])
    for r in c.execute("SELECT id, s, a, dipnotlar FROM meal_dipnot WHERE id IN (?,?)", (TEMEL, TEMEL + "-osm")):
        dip[(r["s"], r["a"])][0 if r["id"] == TEMEL else 1] = r["dipnotlar"] or "[]"
    osm = {(r["s"], r["a"]): r["metin"] for r in c.execute("SELECT s, a, metin FROM meal WHERE id=?", (TEMEL + "-osm",))}
    for r in c.execute("SELECT s, a, metin FROM meal WHERE id=?", (TEMEL,)):
        k = (r["s"], r["a"])
        d[k] = {"kaynak": "temel", "tr": r["metin"] or "", "tr_dip": json.loads(dip[k][0]), "eski": osm.get(k) or "", "eski_dip": json.loads(dip[k][1])}
    for r in c.execute("SELECT s, a, metin, dipnotlar, metin_osm, dipnotlar_osm FROM yalin_meal WHERE metin IS NOT NULL AND metin!=''"):
        d[(r["s"], r["a"])] = {"kaynak": "yalin", "tr": r["metin"], "tr_dip": json.loads(r["dipnotlar"] or "[]"),
                               "eski": r["metin_osm"] or "", "eski_dip": json.loads(r["dipnotlar_osm"] or "[]")}
    return dict(sorted(d.items()))

def cevir(metinler):   # uygulamadaki osm_cevir_toplu ile aynı yöntem (dipnot işaretleri korunur)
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

def yukle(yol, bos):
    try: return json.load(open(yol, encoding="utf-8"))
    except Exception: return bos

def kaydet(yol, v):
    gecici = yol + ".part"; json.dump(v, open(gecici, "w", encoding="utf-8"), ensure_ascii=False); os.replace(gecici, yol)

HARF = "\\w\u064B-\u065F\u0670\u200c"   # harf, hareke ve birleştirici (Arapça noktalama sınır sayılır)
def _desen(kel): return r"(?<![" + HARF + r"])" + re.escape(kel) + r"(?![" + HARF + r"])"
def duzelt(metin, tablo, eski=""):
    """tablo: {"kurallar": [[eski, yeni, doğrusu]]} (yalnız o değişikliğin olduğu ayette) ya da {"yanlış": "doğru"} (her yerde)."""
    if isinstance(tablo, dict) and "kurallar" in tablo:
        for e, y, d in tablo["kurallar"]:
            if d != y and re.search(_desen(e), eski or "") and re.search(_desen(y), metin or ""):
                metin = re.sub(_desen(y), d, metin)
        return metin
    for y, d in (tablo or {}).items():
        metin = re.sub(_desen(y), d, metin)
    return metin

def k_cevir():
    c = db(); o = ogeler(c); yeni = yukle(YENI, {})
    sureler = sorted({s for s, a in o})
    print(f"{len(o)} ayet, {len(sureler)} sure · çevirici: {OSM_URL}", flush=True)
    for s in sureler:
        ks = [k for k in o if k[0] == s and f"{k[0]}:{k[1]}" not in yeni]
        if not ks: continue
        metinler = []
        for k in ks: metinler += [o[k]["tr"]] + o[k]["tr_dip"]
        bas = time.time()
        for deneme in range(3):
            try: sonuc = cevir(metinler); break
            except Exception as e:
                print(f"  {s}. sure hata ({e}), yeniden deneniyor…", flush=True); time.sleep(10)
        else: sys.exit(f"{s}. sure çevrilemedi — çevirici çalışıyor mu? ({OSM_URL})")
        i = 0
        for k in ks:
            n = len(o[k]["tr_dip"]); yeni[f"{k[0]}:{k[1]}"] = {"metin": sonuc[i], "dip": sonuc[i + 1:i + 1 + n]}; i += 1 + n
        kaydet(YENI, yeni)
        print(f"  {s:3d}. sure · {len(ks)} ayet · {time.time()-bas:.0f} sn", flush=True)
    print(f"Bitti: {len(yeni)} ayet → {YENI}\nŞimdi: rapor")

ISARET = re.compile(r"[\s\.\,،؛:!؟\?\"'“”‘’«»\(\)\[\]\d\-–—…]+")
def kelimeler(x): return [w for w in ISARET.split(x or "") if w]

def k_rapor():
    c = db(); o = ogeler(c); yeni = yukle(YENI, {}); tablo = yukle(DUZ, {})
    if not yeni: sys.exit("Önce: cevir")
    ciftler = Counter(); ornek = {}; trk = {}; degisen = []; ayni = 0
    for k, v in o.items():
        y = yeni.get(f"{k[0]}:{k[1]}")
        if not y: continue
        eski_t = " ".join([v["eski"]] + v["eski_dip"]); yeni_t = duzelt(" ".join([y["metin"]] + y["dip"]), tablo, eski_t)
        tr_t = " ".join([v["tr"]] + v["tr_dip"])
        if kelimeler(eski_t) == kelimeler(yeni_t): ayni += 1; continue
        e, n, t = kelimeler(eski_t), kelimeler(yeni_t), kelimeler(tr_t)
        degisen.append({"k": f"{k[0]}:{k[1]}", "tr": v["tr"], "eski": v["eski"], "yeni": duzelt(y["metin"], tablo, eski_t), "bos_eski": not v["eski"]})
        sm = difflib.SequenceMatcher(None, e, n, autojunk=False)
        hiza = len(n) == len(t)   # çevirici kelime kelime çevirdiği için Türkçe kelime çoğunlukla aynı sırada
        for op, i1, i2, j1, j2 in sm.get_opcodes():
            if op == "equal": continue
            if op == "replace" and i2 - i1 == j2 - j1:
                parcalar = [(e[i1 + x], n[j1 + x], t[j1 + x] if hiza else "") for x in range(i2 - i1)]
            else:
                parcalar = [(" ".join(e[i1:i2]), " ".join(n[j1:j2]), " ".join(t[j1:j2]) if hiza else "")]
            for a, b, tw in parcalar:
                ciftler[(a, b)] += 1; ornek.setdefault((a, b), f"{k[0]}:{k[1]}")
                if tw: trk.setdefault((a, b), tw)
    liste = [{"eski": a, "yeni": b, "turkce": trk.get((a, b), ""), "kac": n, "ornek": ornek[(a, b)]} for (a, b), n in ciftler.most_common()]
    kaydet(os.path.join(VERI, "osm-farklar.json"), {"ayet": len(o), "ayni": ayni, "degisen": len(degisen), "kelime_farki": liste, "ayetler": degisen})
    satir = "".join(f"<tr><td>{x['kac']}</td><td dir=rtl class=o>{html.escape(x['eski'])}</td><td dir=rtl class=o>{html.escape(x['yeni'])}</td><td>{html.escape(x['turkce'])}</td><td>{x['ornek']}</td></tr>" for x in liste)
    ay = "".join(f"<div class=a><b>{x['k']}</b><p>{html.escape(x['tr'])}</p><p dir=rtl class=o><s>{html.escape(x['eski'])}</s></p><p dir=rtl class=o>{html.escape(x['yeni'])}</p></div>" for x in degisen[:3000])
    open(os.path.join(VERI, "osm-karsilastirma.html"), "w", encoding="utf-8").write(f"""<!doctype html><meta charset=utf-8><title>Osmanlıca karşılaştırma</title>
<style>body{{font-family:system-ui;max-width:1100px;margin:auto;padding:16px}}.o{{font-family:Amiri,serif;font-size:21px}}td{{border-bottom:1px solid #ddd;padding:4px 8px}}s{{color:#a00}}.a{{border-bottom:1px solid #ddd}}</style>
<h1>Osmanlıca: eski ⇄ yeni</h1><p>{len(o)} ayet · {ayni} aynı · {len(degisen)} farklı</p>
<h2>Kelime farkları (en sık önce)</h2><table><tr><th>Kaç</th><th>Eski</th><th>Yeni</th><th>Türkçe</th><th>Örnek</th></tr>{satir}</table><h2>Ayetler</h2>{ay}""")
    print(f"{len(o)} ayet · {ayni} aynı · {len(degisen)} farklı · {len(liste)} farklı kelime değişimi")
    for x in liste[:40]: print(f"  {x['kac']:5d}  {x['eski']}  →  {x['yeni']}   ({x['turkce']})")
    print(f"Tam liste: {VERI}/osm-farklar.json ve osm-karsilastirma.html")

def k_uygula():
    c = db(); o = ogeler(c); yeni = yukle(YENI, {}); tablo = yukle(DUZ, {})
    eksik = [f"{s}:{a}" for s, a in o if f"{s}:{a}" not in yeni]
    if eksik: sys.exit(f"{len(eksik)} ayetin yenisi yok (ör. {eksik[:3]}) — önce: cevir")
    yedek = os.path.join(VERI, time.strftime("osm-eski-yedek-%Y%m%d-%H%M.json"))
    kaydet(yedek, {f"{s}:{a}": {"kaynak": v["kaynak"], "metin": v["eski"], "dip": v["eski_dip"]} for (s, a), v in o.items()})
    n = 0
    for (s, a), v in o.items():
        y = yeni[f"{s}:{a}"]; et = " ".join([v["eski"]] + v["eski_dip"]); m = duzelt(y["metin"], tablo, et); dp = [duzelt(x, tablo, et) for x in y["dip"]]
        if v["kaynak"] == "yalin":
            c.execute("UPDATE yalin_meal SET metin_osm=?, dipnotlar_osm=? WHERE s=? AND a=?", (m, json.dumps(dp, ensure_ascii=False), s, a))
        else:
            c.execute("INSERT OR REPLACE INTO meal(id,s,a,metin) VALUES(?,?,?,?)", (TEMEL + "-osm", s, a, m))
            if dp or v["eski_dip"]:
                c.execute("INSERT OR REPLACE INTO meal_dipnot(id,s,a,dipnotlar) VALUES(?,?,?,?)", (TEMEL + "-osm", s, a, json.dumps(dp, ensure_ascii=False)))
        n += 1
    c.commit()
    print(f"{n} ayetin Osmanlıcası güncellendi. Eskisinin yedeği: {yedek}")

def k_geri():   # en son yedeği geri yükler
    yedekler = sorted(f for f in os.listdir(VERI) if f.startswith("osm-eski-yedek-"))
    if not yedekler: sys.exit("yedek yok")
    y = yukle(os.path.join(VERI, yedekler[-1]), {}); c = db()
    for k, v in y.items():
        s, a = map(int, k.split(":"))
        if v["kaynak"] == "yalin": c.execute("UPDATE yalin_meal SET metin_osm=?, dipnotlar_osm=? WHERE s=? AND a=?", (v["metin"], json.dumps(v["dip"], ensure_ascii=False), s, a))
        else:
            c.execute("INSERT OR REPLACE INTO meal(id,s,a,metin) VALUES(?,?,?,?)", (TEMEL + "-osm", s, a, v["metin"]))
            c.execute("INSERT OR REPLACE INTO meal_dipnot(id,s,a,dipnotlar) VALUES(?,?,?,?)", (TEMEL + "-osm", s, a, json.dumps(v["dip"], ensure_ascii=False)))
    c.commit(); print(f"Geri yüklendi: {yedekler[-1]}")

{"cevir": k_cevir, "rapor": k_rapor, "uygula": k_uygula, "geri": k_geri}.get(sys.argv[1] if len(sys.argv) > 1 else "", lambda: sys.exit("kullanım: cevir | rapor | uygula | geri"))()
