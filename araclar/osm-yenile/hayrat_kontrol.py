# Osmanlıca yenilemedeki her değişikliği (eski ⇄ yeni yazım) Hayrat Risale-i Nur külliyatında sayar
# ve düzeltme kurallarını külliyata göre yeniden kurar: külliyatta hangisi geçiyorsa o yazım alınır.
# Sunucuda (külliyatın ve uygulama verisinin olduğu yerde) çalışır:
#   docker run --rm -v /DATA:/DATA ghcr.io/berzahbey/kuran:latest python3 - [külliyat klasörü …] < hayrat_kontrol.py
# Klasör verilmezse /DATA altında adında "risale" ya da "hayrat" geçen klasörler aranır.
# Girdi : <veri>/osm-farklar.json (rapor), <veri>/osm-duzeltme.json (önceki kararlar)
# Çıktı : <veri>/osm-hayrat.json (her değişiklik için sayılar ve karar), <veri>/osm-duzeltme.json (yeni kurallar; eskisi yedeklenir)
import sys, os, re, json, time, html
from collections import Counter

VERI = os.environ.get("VERI", "/DATA/AppData/kuran-calisma/veri")
UZANTI = (".txt", ".html", ".htm", ".xhtml", ".json", ".md", ".xml")
HAREKE = re.compile("[\u064B-\u0650\u0652-\u065F\u0670\u0640]")   # şedde (0651) korunur, diğer harekeler ve tatvil atılır
ARAP = re.compile("[\u0621-\u063A\u0641-\u064A\u0651\u0671-\u06D3\u06D5\u06EE-\u06FF\u200c]+")   # 06D5 (ە): Hayrat kelime sonu he

def norm(k):
    k = HAREKE.sub("", k).replace("ي", "ی").replace("ى", "ی").replace("ک", "ك").replace("ۀ", "ه").replace("ة", "ه").replace("ە", "ه")
    return k.replace("‌", "")

def klasorler():
    if len(sys.argv) > 1: return sys.argv[1:]
    bul = []
    for kok, dirs, _ in os.walk("/DATA"):
        if kok.count(os.sep) > 7 or "/proc" in kok: dirs[:] = []; continue
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("Media", "Downloads", "lost+found")]
        for d in dirs:
            if re.search(r"risale|hayrat", d, re.I): bul.append(os.path.join(kok, d))
    # iç içe olanlardan yalnız en üsttekini al
    bul = sorted(set(bul)); return [b for b in bul if not any(b != u and b.startswith(u + "/") for u in bul)]

def metinler(yol):
    if yol.endswith(".json"):
        try: v = json.load(open(yol, encoding="utf-8"))
        except Exception: return open(yol, encoding="utf-8", errors="ignore").read()
        out = []
        def gez(x):
            if isinstance(x, str): out.append(x)
            elif isinstance(x, dict): [gez(y) for y in x.values()]
            elif isinstance(x, list): [gez(y) for y in x]
        gez(v); return "\n".join(out)
    t = open(yol, encoding="utf-8", errors="ignore").read()
    return html.unescape(re.sub(r"<[^>]+>", " ", t)) if yol.endswith((".html", ".htm", ".xhtml", ".xml")) else t

def say(dizinler):
    c = Counter(); dosya = 0
    for d in dizinler:
        for kok, _, fs in os.walk(d):
            for f in fs:
                if f.lower().endswith(UZANTI):
                    try: t = metinler(os.path.join(kok, f))
                    except Exception: continue
                    dosya += 1; c.update(norm(w) for w in ARAP.findall(t))
    return c, dosya

def main():
    dz = klasorler()
    if not dz: sys.exit("Hayrat külliyatı bulunamadı — klasörü elle verin: … python3 - /yol/klasör < hayrat_kontrol.py")
    print("Külliyat:", *dz, sep="\n  ")
    C, dosya = say(dz)
    sedde = sum(n for w, n in C.items() if "ّ" in w)
    print(f"{dosya} dosya · {sum(C.values())} kelime · {len(C)} farklı · şeddeli kelime: {sedde}")
    if not C: sys.exit("Külliyatta Osmanlıca kelime bulunamadı.")
    sedde_var = sedde > 1000
    F = json.load(open(os.path.join(VERI, "osm-farklar.json"), encoding="utf-8"))
    yol_d = os.path.join(VERI, "osm-duzeltme.json")
    liste = json.load(open(yol_d, encoding="utf-8")).get("kurallar", []) if os.path.exists(yol_d) else []
    onceki = {(e, y): d for e, y, d in liste}
    # Rapor düzeltmeler uygulanmış hâli karşılaştırmış olabilir: (eski, benim düzeltmem) çiftini çeviricinin ham çıktısına bağla
    duz = {(e, d): y for e, y, d in liste if d not in (e, y)}
    kural = dict(onceki)                        # rapora girmeyen (geri alınmış) kurallar aynen kalır

    def sayi(ifade):   # çok kelimeli ifadede en az geçen kelimenin sayısı
        ks = [norm(w) for w in ARAP.findall(ifade)]
        return min((C.get(k, 0) for k in ks), default=0) if ks else 0
    def sedde_farki(a, b): return a.replace("ّ", "") == b.replace("ّ", "") and a != b

    kurallar, kayit, ozet = [], [], Counter()
    for x in F["kelime_farki"]:
        e, y = x["eski"], x["yeni"]
        if not e or not y: ozet["boş"] += 1; continue
        ne, ny = sayi(e), sayi(y)
        ham = duz.get((e, y), y)               # çeviricinin ham yazımı
        benim = onceki.get((e, ham), ham)      # önceki karar (kural yoksa yeni yazım kabul edilmişti)
        nb = sayi(benim) if benim not in (e, y) else None
        if nb:                                  # benim düzeltmem külliyatta geçiyorsa
            karar, neden = benim, "düzeltme külliyatta var"
        elif ne == 0 and ny == 0:
            karar, neden = benim, "külliyatta ikisi de yok — önceki karar"
        elif sedde_farki(e, y) and not sedde_var:
            karar, neden = benim, "külliyatta şedde yazılmıyor — önceki karar"
        elif ne and ny:                         # ikisi de geçiyor: eş yazımlı farklı kelimeler olabilir (uyun/uyûn) — sayı karar veremez
            karar, neden = benim, "külliyatta ikisi de var — önceki karar (anlama göre)"
        elif ny:
            karar, neden = y, "külliyat: yalnız yeni"
        else:
            karar, neden = e, "külliyat: yalnız eski"
        ozet[neden] += x["kac"]
        if karar != ham: kural[(e, ham)] = karar
        else: kural.pop((e, ham), None)
        kayit.append({"eski": e, "yeni": y, "turkce": x["turkce"], "kac": x["kac"], "ornek": x["ornek"],
                      "hayrat_eski": ne, "hayrat_yeni": ny, "cevirici": ham, **({"duzeltme": benim, "hayrat_duzeltme": nb} if nb is not None else {}),
                      "karar": karar, "neden": neden, "degisti": karar != benim})
    kurallar = [[e, y, d] for (e, y), d in kural.items()]
    json.dump({"kulliyat": dz, "kelime": sum(C.values()), "kararlar": kayit}, open(os.path.join(VERI, "osm-hayrat.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    if os.path.exists(yol_d): os.replace(yol_d, yol_d.replace(".json", time.strftime("-onceki-%Y%m%d-%H%M.json")))
    json.dump({"kurallar": kurallar}, open(yol_d, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print("\nKarar (geçiş sayısıyla):")
    for k, n in ozet.most_common(): print(f"  {n:6d}  {k}")
    deg = [k for k in kayit if k["degisti"]]
    print(f"\nÖnceki kararımdan farklı çıkanlar: {len(deg)}")
    for k in sorted(deg, key=lambda k: -k["kac"])[:80]:
        print(f"  {k['kac']:4d}  {k['eski']} ({k['hayrat_eski']}) → {k['yeni']} ({k['hayrat_yeni']})  ⇒  {k['karar']}   [{k['turkce']}]")
    bilinmeyen = [k for k in kayit if k["neden"].startswith("külliyatta ikisi")]
    print(f"\nKülliyatta hiç geçmeyen (önceki kararla kalan): {len(bilinmeyen)} değişiklik, {sum(k['kac'] for k in bilinmeyen)} yer")
    print(f"Yeni kurallar: {len(kurallar)} → {yol_d}\nAyrıntı: {VERI}/osm-hayrat.json")

main()
