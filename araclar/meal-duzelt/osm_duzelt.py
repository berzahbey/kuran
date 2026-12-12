# Osmanlıca meal incelemesi (12 Aralık 2026): çeviricinin yanlış okuduğu kelimeleri düzeltir
# (Sûr صوره, sandıklarınız صاندقلریڭز, Rabbine ربّنه/ربّڭه Arapçaya göre, "var et" ایت…), dipnotlardaki Latin harfli
# Arapça okunuşları harekeli Arapça asıllarıyla değiştirir
# ve 8 ayetteki Türkçe yazım hatasını (yalanlaıyor → yalanlıyor) giderir. Çevirici gerekmez.
#   docker exec -i kuran-calisma python3 - kontrol < osm_duzelt.py
#   docker exec -i kuran-calisma python3 - uygula  < osm_duzelt.py
#   docker exec -i kuran-calisma python3 - geri    < osm_duzelt.py     (en son osm yedeğini geri yükler)
# Veri: /veri/osm-duzeltilmis.json  {"s:a": {"eski_tr","eski_osm","tr","dip","osm","osm_dip", isteğe bağlı "ara_tr","ara_osm"}}
# ara_*: bir önceki düzeltme dosyası uygulanmışsa veritabanında bulunabilecek ara durum (o da kabul edilir)
# Hemze: okunuşu karışabilecek e/ö/ü ile başlayan Türkçe kelimelerde elif üstüne hemze (Hayrat yazımı):
#   ev أو، el أل، et (yenen) أت، eyle أیله، eş أش، ez- أز، üç أوچ، öz/özel أوز، ölç- أولچ، ört- أورت، öğle، ötürü (öl- ئول kalır)
import sys, os, json, time, sqlite3
VERI = os.path.dirname(os.path.abspath(os.environ.get("KURAN_DB", "/veri/kuran.db")))
DB = os.environ.get("KURAN_DB", os.path.join(VERI, "kuran.db"))
TEMEL = os.environ.get("KURAN_TEMEL_MEAL", "zahir")
VERIDOSYA = os.path.join(VERI, "osm-duzeltilmis.json")

def db():
    c = sqlite3.connect(DB, timeout=120); c.row_factory = sqlite3.Row; return c
def anahtar(k): s, a = k.split(":"); return int(s), int(a)
def mevcut(c, s, a):
    r = c.execute("SELECT metin, dipnotlar, metin_osm, dipnotlar_osm FROM yalin_meal WHERE s=? AND a=? AND metin IS NOT NULL AND metin!=''", (s, a)).fetchone()
    if r: return {"kaynak": "yalin", "tr": r["metin"], "dip": json.loads(r["dipnotlar"] or "[]"), "osm": r["metin_osm"] or "", "osm_dip": json.loads(r["dipnotlar_osm"] or "[]")}
    def m(i): x = c.execute("SELECT metin FROM meal WHERE id=? AND s=? AND a=?", (i, s, a)).fetchone(); return x["metin"] if x else ""
    def d(i): x = c.execute("SELECT dipnotlar FROM meal_dipnot WHERE id=? AND s=? AND a=?", (i, s, a)).fetchone(); return json.loads(x["dipnotlar"] or "[]") if x else []
    return {"kaynak": "temel", "tr": m(TEMEL), "dip": d(TEMEL), "osm": m(TEMEL + "-osm"), "osm_dip": d(TEMEL + "-osm")}
def yaz(c, s, a, kaynak, tr, dip, osm, osm_dip):
    dj = json.dumps(dip, ensure_ascii=False); doj = json.dumps(osm_dip, ensure_ascii=False)
    if kaynak == "yalin":
        c.execute("UPDATE yalin_meal SET metin=?, dipnotlar=?, metin_osm=?, dipnotlar_osm=?, guncelleme=datetime('now') WHERE s=? AND a=?", (tr, dj, osm, doj, s, a))
    if kaynak == "temel" or c.execute("SELECT 1 FROM meal WHERE id=? AND s=? AND a=?", (TEMEL, s, a)).fetchone():
        c.execute("INSERT OR REPLACE INTO meal(id,s,a,metin) VALUES(?,?,?,?)", (TEMEL, s, a, tr))
        c.execute("INSERT OR REPLACE INTO meal_dipnot(id,s,a,dipnotlar) VALUES(?,?,?,?)", (TEMEL, s, a, dj))
        c.execute("INSERT OR REPLACE INTO meal(id,s,a,metin) VALUES(?,?,?,?)", (TEMEL + "-osm", s, a, osm))
        c.execute("INSERT OR REPLACE INTO meal_dipnot(id,s,a,dipnotlar) VALUES(?,?,?,?)", (TEMEL + "-osm", s, a, doj))

def k_kontrol():
    v = json.load(open(VERIDOSYA, encoding="utf-8")); c = db(); hazir = guncel = 0; farkli = []
    for k, x in v.items():
        m = mevcut(c, *anahtar(k))
        if (m["osm"], m["tr"], m["osm_dip"], m["dip"]) == (x["osm"], x["tr"], x["osm_dip"], x["dip"]): guncel += 1
        elif (m["osm"], m["tr"]) in [(x["eski_osm"], x["eski_tr"]), (x.get("ara_osm"), x.get("ara_tr"))]: hazir += 1
        else: farkli.append(k)
    print(f"{hazir} düzeltilecek ayet · {guncel} zaten güncel · {len(farkli)} ayette veritabanındaki metin beklenenden farklı {farkli[:10]}")
    return farkli
def k_uygula():
    farkli = k_kontrol()
    if farkli and "--zorla" not in sys.argv: sys.exit("Bu ayetler beklenenden farklı; yine de yazmak için: uygula --zorla")
    v = json.load(open(VERIDOSYA, encoding="utf-8")); c = db()
    eski = {k: mevcut(c, *anahtar(k)) for k in v}
    yedek = os.path.join(VERI, time.strftime("osm-duzelt-yedek-%Y%m%d-%H%M.json"))
    json.dump(eski, open(yedek, "w", encoding="utf-8"), ensure_ascii=False)
    for k, x in v.items():
        s, a = anahtar(k); yaz(c, s, a, eski[k]["kaynak"], x["tr"], x["dip"], x["osm"], x["osm_dip"])
    c.commit(); print(f"Yedek: {yedek}\n{len(v)} ayetin Osmanlıcası düzeltildi.")
def k_geri():
    yedekler = sorted(f for f in os.listdir(VERI) if f.startswith("osm-duzelt-yedek-") and f.endswith(".json") and f[17:18].isdigit())
    if not yedekler: sys.exit("yedek yok")
    y = json.load(open(os.path.join(VERI, yedekler[-1]), encoding="utf-8")); c = db()
    for k, m in y.items():
        s, a = anahtar(k); yaz(c, s, a, m["kaynak"], m["tr"], m["dip"], m["osm"], m["osm_dip"])
    c.commit(); print(f"{len(y)} ayet geri yüklendi ({yedekler[-1]})")

{"kontrol": k_kontrol, "uygula": k_uygula, "geri": k_geri}.get(sys.argv[1] if len(sys.argv) > 1 else "", lambda: sys.exit("kullanım: kontrol | uygula | geri"))()
