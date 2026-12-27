"""Öğren: Kuran Arapçasını dinleyerek, bebek gibi adım adım öğrenme (Hollandaca uygulamasındaki yöntemin aynısı).

Her ders: sesli açıklama, kelimeler (Arapça -> Türkçe -> Arapça), her cümle üç zamanda (geçmiş, şimdi, gelecek),
sorular, kalıplar, bir Kuran kıssası sahnesi ve dersin sonunda gerçek ayetler (kelime kelime, tilavet, meal),
ardından dersin kelimelerinin geçtiği başka kısa ayetler (her turda 6 tane, turdan tura değişir).
Ders siz "Öğrendim" diyene kadar sonsuz döner; her tur sunucuda tek bir MP3 olur (kilit ekranında kesintisiz çalsın).

Dersler: app/ogren/dersler.json.  Sesler:
  Arapça ve Türkçe konuşma: edge-tts (Microsoft'un ücretsiz sesleri), önbellek /veri/ses/ogren/tts
  Ayetteki tek tek kelimeler: quran.com kelime sesleri (audio.qurancdn.com/wbw), önbellek /veri/ses/kelime
  Ayet tilaveti: Dinle'deki kâri kayıtları (ses.py, everyayah)
"""
import array, hashlib, json, os, random, re, subprocess, threading, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from fastapi import APIRouter, HTTPException, Body
from fastapi.responses import FileResponse
import ses as S

router = APIRouter()
BURASI = os.path.dirname(os.path.abspath(__file__))
DERSLER = json.load(open(os.path.join(BURASI, "ogren", "dersler.json"), encoding="utf-8"))
OG = os.path.join(S.SES, "ogren")
TTS_DIR = os.path.join(OG, "tts")
TUR_DIR = os.path.join(OG, "tur")
KELIME_DIR = os.path.join(S.SES, "kelime")
DURUM = os.path.join(OG, "durum.json")
KELIME_URL = "https://audio.qurancdn.com/wbw/{s:03d}_{a:03d}_{k:03d}.mp3"
KARI = os.environ.get("OGREN_KARI", "afasi")           # ayet tilaveti: Zahir ezberde Afâsî dinliyor, ona alışkın (2026-12-26)
SR = 24000
ZAMANLAR = ("gecmis", "simdi", "gelecek")
ZAMAN_AD = {"gecmis": "geçmiş", "simdi": "şimdi", "gelecek": "gelecek"}

AR_SES = os.environ.get("OGREN_AR_SES", "ar-SA-HamedNeural")
TR_SES = os.environ.get("OGREN_TR_SES", "tr-TR-EmelNeural")
# Kıssa karakterleri: "AD|perde|hız"
ROLLER = {
    "yusuf": "ar-SA-HamedNeural|+25Hz|+0%",
    "yakub": "ar-SA-HamedNeural|-20Hz|-12%",
    "kardes": "ar-EG-ShakirNeural|+0Hz|+0%",
    "umm": "ar-SA-ZariyahNeural|-5Hz|-6%",
    "ukht": "ar-SA-ZariyahNeural|+25Hz|+2%",
    "ibrahim": "ar-EG-ShakirNeural|-8Hz|-6%",
    "meryem": "ar-SA-ZariyahNeural|+5Hz|-6%",
    "ayet": "ar-SA-HamedNeural|-10Hz|-15%",
    "suleyman": "ar-SA-HamedNeural|-12Hz|-6%",
    "hudhud": "ar-SA-ZariyahNeural|+40Hz|+8%",
    "melek": "ar-EG-SalmaNeural|+0Hz|-8%",
    "adem": "ar-EG-ShakirNeural|+5Hz|-4%",
    "nuh": "ar-SA-HamedNeural|-25Hz|-14%",
    "ibn": "ar-EG-ShakirNeural|+20Hz|+4%",
    "alim": "ar-SA-HamedNeural|-15Hz|-10%",
    "karun": "ar-EG-ShakirNeural|-15Hz|-2%",
    "genc": "ar-SA-HamedNeural|+15Hz|+2%",
    "genc2": "ar-EG-ShakirNeural|+12Hz|+4%",
    "lokman": "ar-SA-HamedNeural|-22Hz|-14%",
    "rajul": "ar-EG-ShakirNeural|-5Hz|-6%",
    "musa": "ar-SA-HamedNeural|+0Hz|-4%",
    "hizir": "ar-EG-ShakirNeural|-20Hz|-12%",
    "salih": "ar-SA-HamedNeural|-6Hz|-8%",
    "hud": "ar-EG-ShakirNeural|-12Hz|-8%",
    "yunus": "ar-SA-HamedNeural|+8Hz|-10%",
    "eyyub": "ar-EG-ShakirNeural|-18Hz|-14%",
    "zevce": "ar-EG-SalmaNeural|-8Hz|-6%",
    "zekeriya": "ar-SA-HamedNeural|-28Hz|-16%",
    "suayb": "ar-SA-HamedNeural|-14Hz|-10%",
    "davud": "ar-EG-ShakirNeural|-4Hz|-6%",
    "isa": "ar-SA-ZariyahNeural|+45Hz|-8%",
    "misafir": "ar-EG-ShakirNeural|+0Hz|-10%",
    "sare": "ar-EG-SalmaNeural|-18Hz|-10%",
    "ismail": "ar-EG-ShakirNeural|+18Hz|+0%",
    "firavun": "ar-EG-ShakirNeural|-25Hz|-4%",
    "talut": "ar-SA-HamedNeural|-10Hz|-4%",
    "mumin": "ar-EG-ShakirNeural|+6Hz|-4%",
    "hatice": "ar-SA-ZariyahNeural|-10Hz|-8%",
    "ebubekir": "ar-EG-ShakirNeural|-10Hz|-8%",
    "sahip1": "ar-SA-HamedNeural|+5Hz|-6%",
    "sahip2": "ar-EG-ShakirNeural|+5Hz|-6%",
    # Peygamberimizin sözleri bir karakter sesiyle değil, anlatıcı (rivayet) sesiyle okunur.
    "nebi": "ar-SA-HamedNeural|-10Hz|-15%",
    # 31-40
    "feta1": "ar-SA-HamedNeural|+12Hz|+4%",
    "feta2": "ar-EG-ShakirNeural|+10Hz|+2%",
    "melik": "ar-SA-HamedNeural|-12Hz|-8%",
    "tacir": "ar-EG-ShakirNeural|+4Hz|+2%",
    "tacir2": "ar-SA-HamedNeural|+6Hz|+0%",
    "sheikh": "ar-EG-ShakirNeural|-14Hz|-12%",
    "iblis": "ar-EG-ShakirNeural|-18Hz|-4%",
    "ibn1": "ar-SA-HamedNeural|+8Hz|+5%",
    "ibn2": "ar-EG-ShakirNeural|+8Hz|+0%",
    "ibn3": "ar-SA-HamedNeural|-2Hz|-6%",
    "namla": "ar-SA-ZariyahNeural|+25Hz|+6%",
    "akh1": "ar-EG-ShakirNeural|+2Hz|+6%",
    "akh2": "ar-SA-HamedNeural|+10Hz|-6%",
    "ebrehe": "ar-EG-ShakirNeural|-10Hz|+2%",
    "abdulmuttalib": "ar-SA-HamedNeural|-16Hz|-12%",
    "asker": "ar-EG-ShakirNeural|+6Hz|+8%",
    "abd": "ar-SA-HamedNeural|+0Hz|-8%",
    # 41-50
    "lut": "ar-SA-HamedNeural|-6Hz|-8%",
    "sahir": "ar-EG-ShakirNeural|-4Hz|+4%",
    "ghulam": "ar-SA-HamedNeural|+18Hz|+2%",
    "ghulam2": "ar-SA-ZariyahNeural|+30Hz|+0%",
    "annas": "ar-EG-ShakirNeural|+0Hz|+6%",
    "ghani": "ar-EG-ShakirNeural|-8Hz|+6%",
    "sadik": "ar-SA-HamedNeural|+2Hz|-6%",
    "umeyye": "ar-EG-ShakirNeural|-12Hz|+4%",
    "bilal": "ar-SA-HamedNeural|-6Hz|-10%",
    "abulahab": "ar-EG-ShakirNeural|-6Hz|+8%",
    "qawm": "ar-EG-ShakirNeural|+4Hz|+0%",
    "zulkarneyn": "ar-SA-HamedNeural|-14Hz|-8%",
    "mushrik": "ar-EG-ShakirNeural|+6Hz|+6%",
    # 2026-12-26: çekim dersleri ve 51-55
    "rajul2": "ar-SA-HamedNeural|+4Hz|+4%",
    "havari": "ar-SA-HamedNeural|+6Hz|-4%",
    "havari2": "ar-EG-ShakirNeural|+8Hz|-2%",
    "kardes2": "ar-SA-HamedNeural|+6Hz|+2%",
    "belkis": "ar-SA-ZariyahNeural|-4Hz|-6%",
    "bint": "ar-SA-ZariyahNeural|+14Hz|-4%",
    "qaid": "ar-EG-ShakirNeural|-10Hz|+0%",
    "ifrit": "ar-EG-ShakirNeural|-22Hz|+4%",
    "sakit": "ar-SA-HamedNeural|-4Hz|+2%",
    "waiz": "ar-EG-ShakirNeural|-6Hz|-8%",
    "sayyad": "ar-EG-ShakirNeural|+4Hz|+8%",
    "sayyad2": "ar-SA-HamedNeural|+2Hz|+6%",
    "rasul1": "ar-SA-HamedNeural|-8Hz|-8%",
    "rasul2": "ar-EG-ShakirNeural|-6Hz|-8%",
    "habib": "ar-SA-HamedNeural|+10Hz|+4%",
    "samiri": "ar-EG-ShakirNeural|-16Hz|+2%",
    "harun": "ar-SA-HamedNeural|-12Hz|-10%",
    "sahabi": "ar-EG-ShakirNeural|+6Hz|-2%",
    "sahabi2": "ar-SA-HamedNeural|+8Hz|+0%",
    "ubey": "ar-EG-ShakirNeural|-14Hz|+6%",
    "abuhurayra": "ar-SA-HamedNeural|+6Hz|-4%",
    "sariq": "ar-EG-ShakirNeural|-20Hz|+2%",
    "ab": "ar-SA-HamedNeural|-14Hz|-10%",
    "umar": "ar-EG-ShakirNeural|-12Hz|+0%",
    "yed": "ar-SA-ZariyahNeural|-20Hz|-12%",
    "ricl": "ar-EG-SalmaNeural|-24Hz|-12%",
    "ali": "ar-SA-HamedNeural|+14Hz|+2%",
    "asiye": "ar-EG-SalmaNeural|-4Hz|-8%",
    "aise": "ar-SA-ZariyahNeural|+6Hz|-6%",
    "velid": "ar-EG-ShakirNeural|-18Hz|-6%",
    "ebucehil": "ar-SA-HamedNeural|-20Hz|+6%",
    "abras": "ar-EG-ShakirNeural|+2Hz|+4%",
    "ama": "ar-SA-HamedNeural|-6Hz|-12%",
    "ummcemil": "ar-EG-SalmaNeural|-10Hz|+6%",
    "rasul3": "ar-SA-HamedNeural|-2Hz|-10%",
    "ikrime": "ar-JO-TaimNeural|-4Hz|+0%",
    "arabi": "ar-LY-OmarNeural|+0Hz|+4%",
    "mushrik2": "ar-IQ-BasselNeural|-6Hz|+2%",
    "osman": "ar-SA-HamedNeural|+2Hz|-6%",
    "ebucendel": "ar-JO-TaimNeural|+6Hz|+4%",
    "suheyl": "ar-IQ-BasselNeural|-8Hz|-4%",
    "kab": "ar-LY-OmarNeural|-2Hz|-4%",
    "muaz": "ar-SA-HamedNeural|+6Hz|+2%",
    "suheyb": "ar-JO-TaimNeural|+2Hz|+2%",
    "ebusufyan": "ar-IQ-BasselNeural|-10Hz|-6%",
    "ebumusa": "ar-LY-OmarNeural|+4Hz|+0%",
    "ebutalib": "ar-SY-LaithNeural|-8Hz|-8%",
}

_kilit = threading.Lock()
_havuz = ThreadPoolExecutor(max_workers=int(os.environ.get("TTS_WORKERS", "6")), thread_name_prefix="ogren-tts")
_edge_sem = threading.BoundedSemaphore(4)
_isler: dict = {}
_is_kilit = threading.Lock()


# ------------------------------------------------------------------ durum
def durum() -> dict:
    try:
        d = json.load(open(DURUM))
    except Exception:
        d = {}
    d.setdefault("ders", 1); d.setdefault("tur", 0); d.setdefault("ogrenilen", [])
    if _yerlestir(d): durum_yaz(d)
    d["ders"] = min(max(1, d["ders"]), len(DERSLER))
    return d

def _yerlestir(d) -> bool:
    """Ders eklenip sıra kayınca kaldığı yer kaymasın: durum ders başlıklarını da tutar, numara başlıktan bulunur.
    Başlıksız eski durum, pekiştirme dersleri gelmeden önceki numaralardır (her 10 dersin arkasına bir tekrar eklendi)."""
    no = {x["baslik"]: x["ders"] for x in DERSLER}
    if "baslik" in d:
        if d["baslik"] not in no or no[d["baslik"]] == d["ders"]: return False
        d["ders"] = no[d["baslik"]]
        d["ogrenilen"] = [no[b] for b in d.get("ogrenilen_baslik", []) if b in no]
        return True
    asil = [x["ders"] for x in DERSLER if not x.get("pekistirme")]
    cevir = lambda n: asil[n - 1] if 1 <= n <= len(asil) else n
    d["ders"] = cevir(d["ders"])
    og = {cevir(n) for n in d["ogrenilen"]}
    og |= {x["ders"] for x in DERSLER if x.get("pekistirme") and x["ders"] - 1 in og and x["ders"] < d["ders"]}
    d["ogrenilen"] = sorted(og)
    return True

def durum_yaz(d):
    d = {**d, "baslik": DERSLER[min(max(1, d["ders"]), len(DERSLER)) - 1]["baslik"],
         "ogrenilen_baslik": [DERSLER[n - 1]["baslik"] for n in d.get("ogrenilen", []) if 1 <= n <= len(DERSLER)]}
    os.makedirs(OG, exist_ok=True)
    tmp = DURUM + ".tmp"
    json.dump(d, open(tmp, "w")); os.replace(tmp, DURUM)


# ------------------------------------------------------------------ meal
_meal = None
def meal(s, a) -> str:
    """Zahir'in Türkçe meali (mealler/zahir.json), dipnot işaretleri olmadan."""
    global _meal
    if _meal is None:
        try:
            _meal = json.load(open(os.path.join(BURASI, "..", "mealler", "zahir.json"), encoding="utf-8"))["ayetler"]
        except Exception:
            _meal = {}
    t = ((_meal.get(str(s)) or {}).get(str(a)) or {}).get("metin", "")
    return re.sub(r"\[\d+\]", "", t)


# ------------------------------------------------------------------ çalma listesi
def ar(t, yavas=False, rol=None):
    d = {"dil": "ar", "metin": t, "yavas": yavas}
    if rol: d["rol"] = rol
    return d

def tr(t): return {"dil": "tr", "metin": t}
def ara(ms): return {"ara": ms}
def kelime_sesi(s, a, k, t): return {"kelime": [s, a, k], "metin": t}
def tilavet(s, a): return {"tilavet": [s, a]}

def _kelimeler(d): return [(f"k{i}", w["ar"], w["tr"]) for i, w in enumerate(d["kelimeler"])]

def _cumleler(d):
    return [(f"c{i}-{z}", c[z]["ar"], c[z]["tr"]) for i, c in enumerate(d["cumleler"]) for z in ZAMANLAR if z in c]

def _kaliplar(d): return [(f"p{i}", p["ar"], p["tr"]) for i, p in enumerate(d.get("kaliplar") or [])]

def aciklama(d):
    out = []
    for i, p in enumerate(d.get("aciklama") or []):
        if p.get("tr"):
            out.append({"id": f"aciklama-{i}", "metin": _isaretsiz(p["tr"]), "parca": [tr(p["tr"]), ara(900)]})
        elif p.get("ar"):
            out.append({"id": f"aciklama-{i}", "ar": p["ar"], "parca": [ar(p["ar"]), ara(700), ar(p["ar"], True), ara(1400)]})
    return out

def sahne(d, tur):
    """Kıssa: 1. tur Türkçe giriş + tamamı + satır satır; 2.-3. tur tamamı + satır satır; sonra yalnız Arapça."""
    sc = d.get("sahne")
    if not sc: return []
    satir = sc["satirlar"]
    def tamami(e):
        p = []
        for x in satir:
            p += [tr(x["tr"]), ara(900)] if x["rol"] == "anlatici" else [ar(x["ar"], rol=x["rol"]), ara(700)]
        return {"id": f"sahne-{e}", "metin": "Kıssa", "parca": p + [ara(1500)]}
    out = [{"id": "sahne", "metin": sc["giris"], "parca": [tr("Şimdi bir kıssa." if tur else "Şimdi bir kıssa. " + sc["giris"]), ara(1200)]},
           tamami("a")]
    if tur <= 2:
        out.append({"id": "sahne-tr", "parca": [tr("Şimdi satır satır."), ara(900)]})
        for i, x in enumerate(satir):
            if x["rol"] == "anlatici":
                out.append({"id": f"sahne-{i}", "metin": x["tr"], "parca": [tr(x["tr"]), ara(900)]})
            else:
                out.append({"id": f"sahne-{i}", "ar": x["ar"], "tr": x["tr"], "parca": [
                    ar(x["ar"], rol=x["rol"]), ara(800), tr(x["tr"]), ara(800), ar(x["ar"], rol=x["rol"]), ara(1400)]})
    if tur == 0 or tur > 2:
        out.append(tamami("b"))
    return out

def ayetler(d, tur):
    """Dersin sonu: gerçek ayet. Önce kelime kelime (kârinin kelime sesi + Türkçesi), sonra tilavet, sonra meal, sonra yine tilavet.
    İlk iki turdan sonra kelime kelime kısmı kısalır (yalnız Arapça kelimeler), meal hep kalır."""
    out = []
    for ay in d.get("ayetler") or []:
        s, a = ay["s"], ay["a"]
        yazi = " ".join(w["ar"] for w in ay["kelimeler"])
        out.append({"id": f"ayet-{s}-{a}", "metin": f"Kur'an'dan: {s}. sure, {a}. ayet",
                    "parca": [tr(f"Şimdi Kur'an'dan bir ayet. {s}. sure, {a}. ayet. Önce kelime kelime."), ara(1000)]})
        for k, w in enumerate(ay["kelimeler"], 1):
            p = [kelime_sesi(s, a, k, w["ar"]), ara(600)]
            if tur <= 1:
                p += [tr(w["tr"]), ara(600), kelime_sesi(s, a, k, w["ar"]), ara(900)]
            out.append({"id": f"ayet-{s}-{a}-{k}", "ar": w["ar"], "tr": w["tr"], "parca": p})
        m = meal(s, a)
        out.append({"id": f"ayet-{s}-{a}-t", "ar": yazi, "tr": m, "kuran": True,
                    "parca": [tr("Şimdi tilavet."), ara(700), tilavet(s, a), ara(1200), tr(m), ara(1200), tilavet(s, a), ara(1800)]})
    return out

ORNEK_TUR = 6   # her turda çalınan örnek ayet sayısı; turdan tura sıradaki örneklere geçilir

def ornekler(d, tur):
    """Dersin kelimelerinin Kur'an'da geçtiği kısa ayetler (araclar/ornekler.py seçer): kelime, tilavet, meal, tilavet."""
    hepsi = d.get("ornekler") or []
    if not hepsi: return []
    n = min(ORNEK_TUR, len(hepsi)); bas = (tur * n) % len(hepsi)
    secim = [hepsi[(bas + i) % len(hepsi)] for i in range(n)]
    out = [{"id": "ornek", "metin": "Bu dersin kelimeleri Kur'an'da",
            "parca": [tr("Şimdi bu dersin kelimeleri Kur'an'da. Her ayette önce kelimeyi duyacaksın."), ara(1200)]}]
    for o in secim:
        s, a, k = o["s"], o["a"], o["k"]
        m = meal(s, a)
        anlam = o["tr"] if o.get("ayni") else f"{o['tr']} kelimesinden"   # ayetteki biçim farklıysa (ٱذْهَبْ / gitti)
        on = ([tr("Ezberindeki bir ayet."), ara(700)] if o.get("ezber")            # Fetih, Yasin 1-35 ve 69-83, Fecr-Nas
              else [tr("Yasin suresinden, ezberlemekte olduğun yerden."), ara(700)] if o.get("yasin") else [])
        out.append({"id": f"ornek-{s}-{a}", "ar": o["yazi"], "tr": m, "kuran": True, "parca": on + [
            kelime_sesi(s, a, k, o["ar"]), ara(600), tr(anlam), ara(700), kelime_sesi(s, a, k, o["ar"]), ara(1000),
            tilavet(s, a), ara(1200), tr(m), ara(1200), tilavet(s, a), ara(1800)]})
    return out

ARALIK = (1, 2, 4, 8, 16, 32)

def tekrar(no, tur):
    """Karışık turların sonuna önceki derslerden aralıklı tekrar (1, 2, 4, 8... ders geriden)."""
    rng = random.Random(f"tekrar-{no}-{tur}")
    out = []
    for g in ARALIK:
        if no - g < 1: break
        d = DERSLER[no - g - 1]
        havuz = _kelimeler(d) + _cumleler(d) + _kaliplar(d)
        for iid, a_, t in rng.sample(havuz, min(2, len(havuz))):
            out.append({"id": f"tekrar-{d['ders']}-{iid}", "ar": a_, "tr": t,
                        "parca": [ar(a_), ara(800), tr(t), ara(800), ar(a_), ara(1500)]})
    if out:
        out.insert(0, {"id": "tekrar", "metin": "Önceki derslerden tekrar", "parca": [tr("Şimdi önceki derslerden kısa bir tekrar."), ara(1000)]})
    return out

def liste(no, tur):
    d = DERSLER[no - 1]
    kel, cum, kal = _kelimeler(d), _cumleler(d), _kaliplar(d)
    sorular = {f"c{i}-{z}": c[z]["soru"] for i, c in enumerate(d["cumleler"]) for z in ZAMANLAR if z in c and c[z].get("soru")}
    hayal = {f"k{i}": w.get("hayal") for i, w in enumerate(d["kelimeler"])}
    out = []
    if tur == 0:
        out.append({"id": "giris", "metin": f"Ders {no}. {d['baslik']}", "parca": [tr(f"Ders {no}. {d['baslik']}."), ara(1000)]})
        out += aciklama(d)
        out.append({"id": "giris-k", "metin": "Kelimeler", "parca": [tr("Önce kelimeler."), ara(1200)]})
        for iid, a_, t in kel:
            on = [tr(hayal[iid]), ara(1500)] if hayal.get(iid) else []
            out.append({"id": iid, "ar": a_, "tr": t, "parca": on + [ar(a_), ara(700), ar(a_, True), ara(1200), tr(t), ara(700), ar(a_), ara(1500)]})
        out.append({"id": "giris-c", "metin": "Cümleler", "parca": [
            tr("Şimdi cümleler. Her cümle önce geçmiş, sonra şimdiki, sonra gelecek zamanda."), ara(1200)]})
        for iid, a_, t in cum:
            out.append({"id": iid, "ar": a_, "tr": t, "parca": [ar(a_), ara(800), ar(a_, True), ara(1500), tr(t), ara(800), ar(a_), ara(1800)]})
        if kal:
            out.append({"id": "giris-p", "metin": "Kalıplar", "parca": [tr("Şimdi aynı kelimeler başka durumlarda."), ara(1200)]})
            for iid, a_, t in kal:
                out.append({"id": iid, "ar": a_, "tr": t, "parca": [ar(a_), ara(800), ar(a_, True), ara(1200), tr(t), ara(800), ar(a_), ara(1600)]})
        out += sahne(d, tur)
        out += ayetler(d, tur)
        out += ornekler(d, tur)
        return out
    # Sonraki turlar: önce açıklama, sonra kelime + cümle + kalıp karışık; cümlelerin yarısı soruyla gelir.
    ac = aciklama(d)
    if ac:
        out.append({"id": "giris", "metin": f"Ders {no}", "parca": [tr(f"Ders {no}. Önce kısa açıklama."), ara(900)]})
        out += ac
        out.append({"id": "giris-k", "parca": [tr("Şimdi ders."), ara(1200)]})
    karisik = kel + cum + kal
    rng = random.Random(f"{no}-{tur}")
    rng.shuffle(karisik)
    for iid, a_, t in karisik:
        q = sorular.get(iid)
        if q and rng.random() < 0.5:
            out.append({"id": iid + "-soru", "ar": f"{q['ar']}  {a_}", "tr": f"{q['tr']}  {t}", "parca": [
                ar(q["ar"]), ara(800), tr(q["tr"]), ara(2500), ar(a_), ara(800), tr(t), ara(800), ar(a_), ara(1600)]})
            continue
        p = [ar(a_), ara(800)]
        if tur == 1 and iid.startswith("c"):
            p += [ar(a_, True), ara(1200)]
        p += [tr(t), ara(800), ar(a_), ara(1600)]
        out.append({"id": iid, "ar": a_, "tr": t, "parca": p})
    out += sahne(d, tur)
    out += ayetler(d, tur)
    out += ornekler(d, tur)
    out += tekrar(no, tur)
    return out


# ------------------------------------------------------------------ Türkçe içinde Arapça
_AR_ISARET = re.compile(r"\{([^{}]+)\}")

def _isaretsiz(t): return _AR_ISARET.sub(r"\1", t or "")

def genislet(ogeler):
    """Türkçe metindeki {Arapça} parçalar Türkçe sesle okunmaz: ayrı Arapça konuşmaya bölünür."""
    for o in ogeler:
        yeni = []
        for p in o["parca"]:
            if p.get("dil") != "tr" or "{" not in p.get("metin", ""):
                yeni.append(p); continue
            pos = 0
            for m in _AR_ISARET.finditer(p["metin"]):
                seg = p["metin"][pos:m.start()].strip(" ,;:")
                if re.search(r"\w", seg): yeni.append(tr(seg))
                yeni.append(ar(m.group(1)))
                pos = m.end()
            seg = p["metin"][pos:].strip(" ,;:")
            if re.search(r"\w", seg): yeni.append(tr(seg))
        o["parca"] = yeni
    return ogeler


# ------------------------------------------------------------------ ses üretimi
def _ses_adi(p):
    if p.get("dil") == "tr": return TR_SES
    return ROLLER.get(p.get("rol")) or AR_SES

def _edge(metin, ad, yavas, yol):
    import edge_tts
    ad, *ek = ad.split("|")
    perde = ek[0] if ek else "+0Hz"
    hiz = int(ek[1].rstrip("%")) if len(ek) > 1 else 0
    turkce = ad.startswith("tr-")
    if turkce and len(metin.split()) <= 2 and not metin.rstrip().endswith((".", "!", "?")):
        metin = metin.rstrip() + "."
    temel = -30 if yavas else (-15 if turkce else -12)   # Arapça öğrenene göre biraz yavaş
    if turkce and len(metin.split()) <= 2: temel = -25
    gecici = f"{yol}.{threading.get_ident()}.tmp.mp3"
    son = None
    for deneme in range(3):
        try:
            with _edge_sem:
                edge_tts.Communicate(metin, ad, rate=f"{temel + hiz:+d}%", pitch=perde).save_sync(gecici)
            if os.path.getsize(gecici) < 500: raise RuntimeError("boş ses")
            os.replace(gecici, yol); return yol
        except Exception as e:
            son = e; time.sleep(1.5 * (deneme + 1) ** 2)
        finally:
            if os.path.exists(gecici): os.unlink(gecici)
    raise son

# Arapça sesler durakta kelimenin son harekesini düşürür (vakıf): كُنْتُ، كُنْتَ، كُنْتِ üçü de "künt" duyulur.
# Tek kelimelerde ve çekim listelerinde farkı taşıyan tam da o harekedir. Bu yüzden her kelime, arkasına bir
# taşıyıcı kelime eklenerek geçiş hâlinde okutulur ve ses taşıyıcının başladığı yerden kesilir.
TASIYICI = "قَالَ"          # kaf öncesinde ses tam kapanır, kesim temiz kalır
TASIYICI_TENVIN = "أَنَا"   # tenvinden sonra kaf gelirse nun genizden okunur (ihfâ); hemzede açık kalır (izhâr)
_TENVINLI_SON = re.compile("[\u064b-\u064d]\u0651?$|\u064b[\u0627\u0649]$")
_HAREKELI_SON = re.compile("[\u064e-\u0650]\u0651?$|" + _TENVINLI_SON.pattern)   # son harf harekeli ya da tenvinli
# Sondaki uzun ses de durakta yutulur: رَأَى "ra's", عِيسَى "îs", دَرَسُوا "deras" duyulur. (Tek harf örnekleri ـَا gibi dışarıda.)
_UZUN_SON = re.compile("^[^\u0640]*(?:\u064e\u0651?[\u0627\u0649]\u0670?|\u0622|\u064f\u0651?\u0648\u0627?|\u0650\u0651?\u064a)$")
_DURAK = "\u0670?(?=\\s*(?:$|[.،,؛:!?؟]))"
_ELIF_SON = re.compile("(?<=[\u064e\u064b\u0651])\u0649" + _DURAK)
_VAV_SON = re.compile("(?<=[\u064f\u0651])\u0648\u0627" + _DURAK)
# Ölçümde olağan taşıyıcıyla son sesi yanlış çıkan kelimeler ve doğru okutan taşıyıcıları
TASIYICI_OZEL = {
    "غَارٌ بِمِنًى": "قَالَ", "أَمَلٌ": "قَالَ", "تَحْوِيلٌ": "قَالَ", "حَوَارِيٌّ": "قَالَ", "فَاعِلٌ": "قَالَ", "مِسْكِينًا ذَا مَتْرَبَةٍ": "قَالَ",
    "أَغْمَضَ": "أَنَا", "اِصْطَادَ": "أَنَا", "فَضَّلَ": "أَنَا", "زَرَابِيُّ": "أَنَا", "أُتْرِفَ": "أَنَا", "لِيَمِيزَ": "أَنَا",
    "حَبْلُ الْوَرِيدِ": "بَعْدَ", "آتُونِي زُبَرَ الْحَدِيدِ": "بَعْدَ",
    "غَيْرِ": "كَانَ", "مَوْجٌ كَالْجِبَالِ": "كَانَ",
    "هَمَّازٍ مَشَّاءٍ بِنَمِيمٍ": "قَالَ",
}
# Hiçbir taşıyıcıyla son sesi güvenilir çıkmayanlar: yanlış hareke duyulmasın diye durak hâlinde (harekesiz) okunur
DURAKTA = {"غَيْرَ"}
# Şeddeli tenvini "-in" gibi okunanlar (غُدُوٌّ -> "guduvvin"): sese nun açıkça yazılarak gider (غُدُوُّنْ), ekrandaki yazı değişmez
NUNLU = {"مُسْتَقَرٌّ", "مُسْتَقِرٌّ", "مُسْتَمِرٌّ", "أُتْرُجٌّ", "نَصْرَانِيٌّ", "غُدُوٌّ", "عُتُوٌّ", "مَرْجُوٌّ", "مُصَلٍّ", "مُتَوَفٍّ", "تَحَدٍّ", "أُفٍّ"}
LISTE_ARA = 0.45            # listede kelimeler arası sessizlik (saniye)

def _gecmeli(x): return x not in DURAKTA and (_HAREKELI_SON.search(x) or _UZUN_SON.search(x)) is not None

def _durak_yazimi(metin, ad):
    """Cümlede durağa gelen uzun sesin yutulmadığı yazım (yalnız sese gider, ekrana değil)."""
    metin = _ELIF_SON.sub("\u0627", metin)
    return _VAV_SON.sub("\u0648", metin) if ad.startswith("ar-SA-HamedNeural") else metin   # öbür sesler وا'yı doğru okur

def _gecisli(metin):
    """Kelime ya da kelime listesiyse parçaları, cümleyse None (cümle sonunda durmak zaten doğru okuyuştur)."""
    if re.search(r"[.؟?!:؛]", metin): return None
    parcalar = [x.strip() for x in re.split(r"[،,]", metin) if x.strip()]
    if not parcalar or any(len(x.split()) > 3 for x in parcalar): return None
    return parcalar if any(_gecmeli(x) for x in parcalar) else None

def _kesim(a, t, hiz):
    """Kelimenin bittiği örnek: taşıyıcının bildirilen başlangıcından hemen sonraki en sessiz yerin başı.
    (Bildirilen sınır gerçek geçişten 60-110 ms öncedir; ses yavaşladıkça aradaki süre uzar.)"""
    adim = SR // 200                                                   # 5 ms
    guc = lambda i: (sum(x * x for x in a[i:i + 2 * adim]) / (2 * adim)) ** 0.5
    bas = int((t + 0.02) * SR)
    yerler = range(bas, min(int((t + 0.078 / (1 + hiz / 100)) * SR), len(a) - 2 * adim), adim)
    if not yerler: raise RuntimeError("kelime sınırı sesin dışında")
    en = min(yerler, key=guc); esik = max(650, 1.6 * guc(en))
    while en > bas and guc(en - adim) < esik: en -= adim
    return en + adim

def _edge_gecisli(metin, ad, yavas):
    """Kelimeyi son harekesiyle okutur, PCM döndürür."""
    import edge_tts
    ad, *ek = ad.split("|")
    hiz = (-30 if yavas else -12) + (int(ek[1].rstrip("%")) if len(ek) > 1 else 0)
    tasiyici = TASIYICI_OZEL.get(metin) or (TASIYICI_TENVIN if _TENVINLI_SON.search(metin) else TASIYICI)
    if metin in NUNLU:
        metin = re.sub("[\u064c\u064d]", lambda m: "\u064f" if m[0] == "\u064c" else "\u0650", metin) + "\u0646\u0652"
    son = None
    for deneme in range(3):
        try:
            with _edge_sem:
                olay = list(edge_tts.Communicate(f"{metin} {tasiyici}", ad, rate=f"{hiz:+d}%", pitch=ek[0] if ek else "+0Hz",
                                                 boundary="WordBoundary").stream_sync())
            sinir = [o["offset"] / 1e7 for o in olay if o["type"] == "WordBoundary"]
            if len(sinir) < 2: raise RuntimeError("kelime sınırı gelmedi")
            pcm = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", "pipe:0", "-ar", str(SR), "-ac", "1", "-f", "s16le", "pipe:1"],
                                 input=b"".join(o["data"] for o in olay if o["type"] == "audio"), capture_output=True, check=True).stdout
            a = array.array("h", pcm); a = a[:_kesim(a, sinir[-1], hiz)]
            n = min(len(a), SR // 50)                                  # 20 ms yumuşak bitiş
            for i in range(n): a[len(a) - n + i] = int(a[len(a) - n + i] * (n - i) / n)
            return a.tobytes()
        except Exception as e:
            son = e; time.sleep(1.5 * (deneme + 1) ** 2)
    raise son

def _gecisli_dosya(parcalar, p, ad, yol):
    ara_ = b"\0\0" * int(SR * LISTE_ARA)
    sesler = [_edge_gecisli(x, ad, p.get("yavas", False)) if _gecmeli(x)
              else _pcm(ses_dosyasi({**p, "metin": x})) for x in parcalar]
    gecici = f"{yol}.{threading.get_ident()}.tmp.mp3"
    try:
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "s16le", "-ar", str(SR), "-ac", "1", "-i", "pipe:0",
                        "-codec:a", "libmp3lame", "-q:a", "3", gecici], input=ara_.join(sesler) + ara_, check=True)
        os.replace(gecici, yol); return yol
    finally:
        if os.path.exists(gecici): os.unlink(gecici)

def _indir(url, yol):
    os.makedirs(os.path.dirname(yol), exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "dedplay-kuran/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r: veri = r.read()
    if len(veri) < 300: raise ValueError("dosya çok küçük")
    open(yol + ".part", "wb").write(veri); os.replace(yol + ".part", yol)
    return yol

def ses_dosyasi(p) -> str:
    """Bir konuşmanın MP3 yolu (gerekirse üretir / indirir)."""
    if "tilavet" in p:
        s, a = p["tilavet"]
        if not S._cek(KARI, s, a): raise RuntimeError(f"tilavet inmedi {s}:{a}")
        return S._yol(KARI, s, a)
    if "kelime" in p:
        s, a, k = p["kelime"]
        yol = os.path.join(KELIME_DIR, f"{s:03d}_{a:03d}_{k:03d}.mp3")
        if os.path.exists(yol): return yol
        try:
            return _indir(KELIME_URL.format(s=s, a=a, k=k), yol)
        except Exception:
            p = ar(p["metin"], True)    # kelime sesi yoksa makine sesiyle
    ad = _ses_adi(p)
    gecisli = _gecisli(p["metin"]) if p.get("dil") == "ar" and not p.get("rol") else None
    surum = "o1" if not gecisli else "g5" if any(x in NUNLU for x in gecisli) else "g4" if any(_UZUN_SON.search(x) for x in gecisli) else "g3"
    if p.get("dil") == "ar" and not gecisli: p = {**p, "metin": _durak_yazimi(p["metin"], ad)}
    anahtar = hashlib.sha1(f"{surum}|{ad}|{int(p.get('yavas', False))}|{p['metin']}".encode()).hexdigest()
    yol = os.path.join(TTS_DIR, anahtar[:2], anahtar + ".mp3")
    if os.path.exists(yol): return yol
    os.makedirs(os.path.dirname(yol), exist_ok=True)
    if gecisli: return _gecisli_dosya(gecisli, p, ad, yol)
    return _edge(p["metin"], ad, p.get("yavas", False), yol)

def _pcm(yol) -> bytes:
    return subprocess.run(["ffmpeg", "-loglevel", "error", "-i", yol, "-ar", str(SR), "-ac", "1", "-f", "s16le", "pipe:1"],
                          capture_output=True, check=True).stdout

def _anahtar(p):
    return json.dumps({k: v for k, v in p.items() if k != "ara"}, sort_keys=True, ensure_ascii=False)

class Iptal(Exception): pass

def uret(ogeler, ad, aralik, is_=None):
    """Turu tek MP3 yap: konuşmalar paralel üretilir, sessizliklerle birleştirilir."""
    anahtar = hashlib.sha1(json.dumps(["o6", aralik, AR_SES, TR_SES, KARI, ogeler], ensure_ascii=False).encode()).hexdigest()[:16]
    out = os.path.join(TUR_DIR, f"{ad}-{anahtar}.mp3"); meta = out[:-4] + ".json"
    if os.path.exists(out) and os.path.exists(meta): return out, json.load(open(meta))
    parcalar = {}
    for o in ogeler:
        for p in o["parca"]:
            if "ara" not in p: parcalar.setdefault(_anahtar(p), p)
    if is_ is not None: is_.update(hazir=0, toplam=len(parcalar))
    hata = [0]
    def is1(k):
        if is_ is not None and is_.get("iptal"): return k, b""
        b = b""
        try:
            b = _pcm(ses_dosyasi(parcalar[k]))
        except Exception as e:
            print("öğren: ses üretilemedi", e, k[:80], flush=True); hata[0] += 1
        if not b: b = b"\0\0" * int(SR * 0.5)
        if is_ is not None: is_["hazir"] += 1
        return k, b
    ses = dict(_havuz.map(is1, list(parcalar)))
    if is_ is not None and is_.get("iptal"): raise Iptal()
    with _kilit:
        bas, parca, toplam = [], [], 0
        on = b"\0\0" * int(SR * 0.15)   # ilk hece kırpılmasın
        for o in ogeler:
            bas.append(toplam / (2 * SR))
            for p in o["parca"]:
                b = b"\0\0" * int(SR * p["ara"] * aralik / 1000) if "ara" in p else on + ses[_anahtar(p)]
                parca.append(b); toplam += len(b)
        os.makedirs(TUR_DIR, exist_ok=True)
        tmp = out[:-4] + ".tmp.mp3"
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "s16le", "-ar", str(SR), "-ac", "1", "-i", "pipe:0",
                        "-codec:a", "libmp3lame", "-q:a", "6", tmp], input=b"".join(parca), check=True)
        if hata[0]:   # eksik parçalı tur kalıcı saklanmasın; bir dahakine yeniden denensin
            out = out[:-4] + f"-eksik{int(time.time())}.mp3"; meta = out[:-4] + ".json"
        os.replace(tmp, out); json.dump(bas, open(meta, "w"))
        eski = sorted((f for f in os.listdir(TUR_DIR) if f.endswith(".mp3")), key=lambda f: os.path.getmtime(os.path.join(TUR_DIR, f)))[:-30]
        for f in eski:
            for x in (f, f[:-4] + ".json"):
                try: os.unlink(os.path.join(TUR_DIR, x))
                except OSError: pass
        return out, bas


# ------------------------------------------------------------------ API
def _ekran(ogeler):
    """Ekranda isteğe bağlı gösterilecek yazılar (harekeli Arapça + Türkçe)."""
    return [{"ar": o.get("ar", ""), "tr": _isaretsiz(o.get("tr") or o.get("metin") or ""), "kuran": o.get("kuran", False)} for o in ogeler]

@router.get("/api/ogren/durum")
def api_durum():
    d = durum()
    return {**d, "toplam": len(DERSLER), "baslik": DERSLER[d["ders"] - 1]["baslik"],
            "dersler": [{"ders": x["ders"], "baslik": x["baslik"]} for x in DERSLER]}

@router.post("/api/ogren/git")
def api_git(b: dict = Body(...)):
    """yon: ileri (Öğrendim) | geri | bas (en baştan) | ders (numara ile, yalnız öğrenilmişlere ya da sıradakine)."""
    d = durum(); yon = b.get("yon")
    if yon == "ileri":
        if d["ders"] not in d["ogrenilen"]: d["ogrenilen"].append(d["ders"])
        d["ders"] = min(d["ders"] + 1, len(DERSLER))
    elif yon == "geri": d["ders"] = max(1, d["ders"] - 1)
    elif yon == "bas": d = {"ders": 1, "tur": 0, "ogrenilen": []}
    elif yon == "ders": d["ders"] = min(max(1, int(b.get("ders", 1))), len(DERSLER))
    else: raise HTTPException(400, "yon?")
    d["tur"] = 0; durum_yaz(d)
    return api_durum()

@router.post("/api/ogren/tur")
def api_tur_kaydet(b: dict = Body(...)):
    d = durum(); d["tur"] = max(0, int(b.get("tur", 0))); durum_yaz(d)
    return {"ok": True}

@router.get("/api/ogren/tur")
def api_tur(ders: int, tur: int, aralik: float = 1.0, bekle: float = 8.0):
    if not 1 <= ders <= len(DERSLER): raise HTTPException(404, "ders yok")
    ogeler = genislet(liste(ders, tur))
    ad = f"{ders}-{tur}"
    with _is_kilit:
        for k, j in list(_isler.items()):
            if not j["bitti"].is_set() and not k.startswith(f"{ders}-"): j["iptal"] = True
            if j["bitti"].is_set() and (j.get("iptal") or j.get("hata")): _isler.pop(k, None)
        j = _isler.get(ad)
        if j is None or j.get("hata") or j.get("iptal") or (j["bitti"].is_set() and not j.get("sonuc")):
            j = _isler[ad] = {"hazir": 0, "toplam": 0, "bitti": threading.Event()}
            def calis(j=j):
                try: j["sonuc"] = uret(ogeler, ad, aralik, j)
                except Iptal: pass
                except Exception as e:
                    import traceback; traceback.print_exc(); j["hata"] = str(e)
                j["bitti"].set()
            threading.Thread(target=calis, daemon=True).start()
    j["bitti"].wait(bekle)
    if j.get("sonuc"):
        with _is_kilit: _isler.pop(ad, None)
        yol, bas = j["sonuc"]
        return {"url": f"/api/ogren/ses/{os.path.basename(yol)}", "bas": bas, "ekran": _ekran(ogeler),
                "baslik": DERSLER[ders - 1]["baslik"]}
    if j.get("hata"): raise HTTPException(503, f"ses hazırlanamadı: {j['hata']}")
    return {"hazirlaniyor": True, "hazir": j["hazir"], "toplam": j["toplam"]}

@router.get("/api/ogren/ses/{ad}")
def api_ses(ad: str):
    if not re.fullmatch(r"[\w.-]+\.mp3", ad): raise HTTPException(400)
    yol = os.path.join(TUR_DIR, ad)
    if not os.path.exists(yol): raise HTTPException(404)
    return FileResponse(yol, media_type="audio/mpeg", headers={"Cache-Control": "public, max-age=31536000, immutable"})

def on_hazirla():
    """Açılışta sıradaki dersin ilk iki turunu arka planda hazırlar (ilk dinleyişte beklememek için)."""
    def calis():
        time.sleep(20)
        try:
            d = durum()
            for t in (d["tur"], d["tur"] + 1):
                uret(genislet(liste(d["ders"], t)), f"{d['ders']}-{t}", 1.0)
        except Exception as e:
            print("öğren ön hazırlık:", e, flush=True)
    threading.Thread(target=calis, daemon=True).start()
