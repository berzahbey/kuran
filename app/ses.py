"""Sesli dinleme: Arapça tilavet (birden çok kâri) ve Türkçe meal sesi.

Dosyalar sunucuda /veri/ses altında durur:
  ses/tilavet/<kari>/SSSAAA.mp3   — ayet ayet tilavet
  ses/meal/SSSAAA.mp3             — ayet ayet Türkçe meal sesi (ayrı araçla üretilir)
Bir ayetin sesi yerelde yoksa o an kaynaktan çekilir ve kaydedilir; istenen kâriler arka planda topluca indirilir.
"""
import concurrent.futures as cf, os, threading, time, urllib.request
from fastapi import APIRouter, HTTPException, Body
from fastapi.responses import FileResponse
import veri as V

router = APIRouter()
SES = os.path.join(os.path.dirname(os.path.abspath(V.DB_YOL)), "ses")
TILAVET = os.path.join(SES, "tilavet")
MEAL_SES = os.path.join(SES, "meal")
KAYNAK = "https://everyayah.com/data"

# id: (ad, tarz, everyayah klasörü, Mücemma kaydı mı)
# Mücemma (Kral Fahd Kompleksi) kayıtları uygulamalarda serbest kullanım için açıktır;
# diğerleri kaynak sitede kişisel kullanım için sunulur (bu uygulama ticari değildir).
KARILER = {
    "huzeyfi":     ("Ali el-Huzeyfî",            "Mürettel", "Hudhaify_128kbps", True),
    "eyyub":       ("Muhammed Eyyûb",            "Mürettel", "Muhammad_Ayyoub_128kbps", True),
    "cuheyni":     ("Abdullah el-Cüheynî",       "Mürettel", "Abdullaah_3awwaad_Al-Juhaynee_128kbps", True),
    "afasi":       ("Mişârî Râşid el-Afâsî",     "Mürettel", "Alafasy_128kbps", False),
    "husari":      ("Mahmûd Halîl el-Husarî",    "Mürettel", "Husary_128kbps", False),
    "husari-muc":  ("Mahmûd Halîl el-Husarî",    "Mücevved", "Husary_128kbps_Mujawwad", False),
    "abdulbasit":  ("Abdülbâsıt Abdüssamed",     "Mürettel", "Abdul_Basit_Murattal_192kbps", False),
    "abdulbasit-muc": ("Abdülbâsıt Abdüssamed",  "Mücevved", "Abdul_Basit_Mujawwad_128kbps", False),
    "minsavi":     ("Muhammed Sıddîk el-Minşâvî", "Mürettel", "Minshawy_Murattal_128kbps", False),
    "minsavi-muc": ("Muhammed Sıddîk el-Minşâvî", "Mücevved", "Minshawy_Mujawwad_192kbps", False),
    "sudeys":      ("Abdurrahman es-Südeys",     "Mürettel", "Abdurrahmaan_As-Sudais_192kbps", False),
    "suraym":      ("Suûd eş-Şüreym",            "Mürettel", "Saood_ash-Shuraym_128kbps", False),
    "muaykli":     ("Mâhir el-Muaykılî",         "Mürettel", "MaherAlMuaiqly128kbps", False),
    "dosari":      ("Yâsir ed-Devserî",          "Mürettel", "Yasser_Ad-Dussary_128kbps", False),
    "budeyr":      ("Salâh el-Budeyr",           "Mürettel", "Salah_Al_Budair_128kbps", False),
    "satiri":      ("Ebû Bekr eş-Şâtırî",        "Mürettel", "Abu_Bakr_Ash-Shaatree_128kbps", False),
    "basfar":      ("Abdullah Basfar",           "Mürettel", "Abdullah_Basfar_192kbps", False),
    "kattami":     ("Nâsır el-Kattâmî",          "Mürettel", "Nasser_Alqatami_128kbps", False),
    "cibril":      ("Muhammed Cibrîl",           "Mürettel", "Muhammad_Jibreel_128kbps", False),
}
# Kurulumda kendiliğinden tamamı indirilecek kâriler (docker-compose: KURAN_TILAVET)
VARSAYILAN = os.environ.get("KURAN_TILAVET", "huzeyfi,eyyub,afasi,husari,abdulbasit,minsavi")
TOPLAM_AYET = sum(V.AYET_SAYILARI)

_is = {"kuyruk": [], "aktif": None, "biten": 0, "hata": 0, "durdur": False}
_is_kilit = threading.Lock()

def _ad(s, a): return f"{s:03d}{a:03d}.mp3"

def _yol(kari, s, a): return os.path.join(TILAVET, kari, _ad(s, a))

def _gecerli(s, a): return 1 <= s <= 114 and 1 <= a <= V.AYET_SAYILARI[s - 1]

def _cek(kari, s, a):
    """Tek ayeti kaynaktan indirir (zaten varsa dokunmaz). Başarılıysa True."""
    yol = _yol(kari, s, a)
    if os.path.exists(yol): return True
    os.makedirs(os.path.dirname(yol), exist_ok=True)
    url = f"{KAYNAK}/{KARILER[kari][2]}/{_ad(s, a)}"
    for deneme in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "dedplay-kuran/1.0"})
            with urllib.request.urlopen(req, timeout=60) as r: veri = r.read()
            if len(veri) < 1000: raise ValueError("dosya çok küçük")
            gecici = yol + ".part"
            with open(gecici, "wb") as f: f.write(veri)
            os.replace(gecici, yol); return True
        except Exception as e:
            if deneme == 2: print(f"tilavet indirilemedi {kari} {s}:{a}: {e}", flush=True)
            time.sleep(2 * (deneme + 1))
    return False

def _sayac(kari):
    k = os.path.join(TILAVET, kari)
    return len([f for f in os.listdir(k) if f.endswith(".mp3")]) if os.path.isdir(k) else 0

def _calis():
    while True:
        with _is_kilit:
            if not _is["kuyruk"] or _is["durdur"]:
                _is["aktif"] = None; _is["durdur"] = False; return
            kari = _is["kuyruk"].pop(0); _is["aktif"] = kari; _is["biten"] = _sayac(kari); _is["hata"] = 0
        print(f"tilavet indiriliyor: {kari}", flush=True)
        isler = [(s, a) for s in range(1, 115) for a in range(1, V.AYET_SAYILARI[s - 1] + 1) if not os.path.exists(_yol(kari, s, a))]
        with cf.ThreadPoolExecutor(4) as ex:
            for ok in ex.map(lambda x: _cek(kari, *x) if not _is["durdur"] else False, isler):
                with _is_kilit:
                    if ok: _is["biten"] += 1
                    else: _is["hata"] += 1
        print(f"tilavet bitti: {kari} ({_sayac(kari)}/{TOPLAM_AYET})", flush=True)

def indir_baslat(kariler):
    kariler = [k for k in kariler if k in KARILER]
    with _is_kilit:
        for k in kariler:
            if k != _is["aktif"] and k not in _is["kuyruk"] and _sayac(k) < TOPLAM_AYET: _is["kuyruk"].append(k)
        calisiyor = _is["aktif"] is not None
    if not calisiyor and _is["kuyruk"]: threading.Thread(target=_calis, daemon=True).start()

def otomatik_baslat():
    if VARSAYILAN.strip(): indir_baslat([k.strip() for k in VARSAYILAN.split(",")])

# ---------------- API ----------------
@router.get("/api/ses/kariler")
def kariler():
    return [{"id": k, "ad": v[0], "tarz": v[1], "mucemma": v[3], "inen": _sayac(k), "toplam": TOPLAM_AYET,
             "sirada": k in _is["kuyruk"], "iniyor": _is["aktif"] == k} for k, v in KARILER.items()]

@router.get("/api/ses/durum")
def ses_durum():
    meal = len([f for f in os.listdir(MEAL_SES) if f.endswith(".mp3")]) if os.path.isdir(MEAL_SES) else 0
    with _is_kilit:
        return {"aktif": _is["aktif"], "kuyruk": list(_is["kuyruk"]), "biten": _is["biten"], "hata": _is["hata"],
                "toplam": TOPLAM_AYET, "meal": meal}

@router.post("/api/ses/indir")
def ses_indir(d: dict = Body(...)):
    indir_baslat(d.get("kariler", [])); return ses_durum()

@router.post("/api/ses/durdur")
def ses_durdur():
    with _is_kilit: _is["kuyruk"].clear(); _is["durdur"] = _is["aktif"] is not None
    return {"ok": True}

@router.get("/api/ses/tilavet/{kari}/{s}/{a}.mp3")
def tilavet(kari: str, s: int, a: int):
    if kari not in KARILER or not _gecerli(s, a): raise HTTPException(404, "yok")
    if not os.path.exists(_yol(kari, s, a)) and not _cek(kari, s, a):
        raise HTTPException(503, "Tilavet indirilemedi (internet bağlantısı?)")
    return FileResponse(_yol(kari, s, a), media_type="audio/mpeg", headers={"Cache-Control": "public, max-age=31536000"})

@router.get("/api/ses/meal/{s}/{a}.mp3")
def meal_sesi(s: int, a: int):
    yol = os.path.join(MEAL_SES, _ad(s, a))
    if not _gecerli(s, a) or not os.path.exists(yol): raise HTTPException(404, "Türkçe ses henüz hazır değil")
    return FileResponse(yol, media_type="audio/mpeg", headers={"Cache-Control": "no-cache"})

@router.get("/api/ses/meal-var")
def meal_var():
    """Hangi ayetlerin Türkçe sesi var: {"s": [a, ...]}"""
    sonuc = {}
    if os.path.isdir(MEAL_SES):
        for f in os.listdir(MEAL_SES):
            if f.endswith(".mp3") and len(f) == 10: sonuc.setdefault(int(f[:3]), []).append(int(f[3:6]))
    return sonuc

# ---------------- Türkçe ses denemeleri (araclar/ses-deneme çıktıları) ----------------
DENEME = os.path.join(SES, "deneme")

@router.get("/api/ses/deneme")
def deneme_liste():
    if not os.path.isdir(DENEME): return []
    return sorted(f for f in os.listdir(DENEME) if f.endswith((".wav", ".mp3")))

@router.get("/api/ses/deneme/{ad}")
def deneme_dosya(ad: str):
    yol = os.path.join(DENEME, os.path.basename(ad))
    if not os.path.exists(yol): raise HTTPException(404, "yok")
    return FileResponse(yol, media_type="audio/mpeg" if ad.endswith(".mp3") else "audio/wav", headers={"Cache-Control": "no-cache"})

# ---------------- Sessizlik (kilit ekranında beklemeler için) ----------------
# iOS kilit ekranında sayfa zamanlayıcılarını durdurur; tekrarlar arası bekleme sessiz ses çalınarak yapılır.
from fastapi.responses import Response
import struct as _st
_sessiz = {}

@router.get("/api/ses/sessiz/{ms}.wav")
def sessiz(ms: int):
    ms = max(100, min(10000, ms))
    if ms not in _sessiz:
        sr = 8000; n = sr * ms // 1000
        _sessiz[ms] = (b"RIFF" + _st.pack("<I", 36 + n) + b"WAVEfmt " + _st.pack("<IHHIIHH", 16, 1, 1, sr, sr, 1, 8)
                       + b"data" + _st.pack("<I", n) + b"\x80" * n)
    return Response(_sessiz[ms], media_type="audio/wav", headers={"Cache-Control": "public, max-age=31536000"})

# ---------------- Ahmet Deniz (Hamdi Döndüren meali), sure sure ----------------
# Kaynak: hasenat.net; ticari olmayan kişisel kullanım, kopyalama ve dağıtım serbest. araclar/ahmet-deniz/bol.sh ile M4B'den bölünür.
AHMET_DENIZ = os.path.join(SES, "ahmetdeniz")

# Sure sure kayıtlar (her surenin tek dosyası): araclar/ahmet-deniz/bol.sh ile M4B'den bölünür
SURE_KAYNAKLAR = {"ahmetdeniz": "Ahmet Deniz (Döndüren meali)", "zahir": "Türkçe meal (makine sesi)"}

def _sure_dosya(k, s):
    kl = os.path.join(SES, k)
    for uz in (".m4a", ".mp3"):
        yol = os.path.join(kl, f"{s:03d}{uz}")
        if os.path.exists(yol): return yol
    return None

@router.get("/api/ses/sure/{k}/var")
def sure_kaynak_var(k: str):
    kl = os.path.join(SES, k)
    if k not in SURE_KAYNAKLAR or not os.path.isdir(kl): return []
    return sorted({int(f[:3]) for f in os.listdir(kl) if f[:3].isdigit() and f.endswith((".m4a", ".mp3")) and ".part" not in f})

@router.get("/api/ses/sure/{k}/{s}.ses")
def sure_kaynak_ses(k: str, s: int):
    yol = _sure_dosya(k, s) if k in SURE_KAYNAKLAR and 1 <= s <= 114 else None
    if not yol: raise HTTPException(404, "Bu surenin kaydı sunucuda yok")
    # no-cache: kayıt yeniden seslendirilip bölününce tarayıcı eskisini çalmasın (ETag ile denetler, değişmediyse yeniden indirmez)
    return FileResponse(yol, media_type="audio/mp4" if yol.endswith(".m4a") else "audio/mpeg", headers={"Cache-Control": "no-cache"})

@router.get("/api/ses/sure/{k}/{s}.json")
def sure_kaynak_zaman(k: str, s: int):
    """Varsa ayet başlangıç zamanları (saniye): {"1": 3.2, "2": 9.8, …} — yoksa uygulama süreyi ayet uzunluğuna göre paylaştırır."""
    yol = os.path.join(SES, k, f"{s:03d}.json")
    if k not in SURE_KAYNAKLAR or not os.path.exists(yol): raise HTTPException(404, "zamanlama yok")
    return FileResponse(yol, media_type="application/json")

@router.get("/api/ses/ahmetdeniz/var")
def ahmet_deniz_var():
    if not os.path.isdir(AHMET_DENIZ): return []
    return sorted(int(f[:3]) for f in os.listdir(AHMET_DENIZ) if f.endswith(".m4a") and f[:3].isdigit() and ".part" not in f)

@router.get("/api/ses/ahmetdeniz/{s}.m4a")
def ahmet_deniz(s: int):
    yol = os.path.join(AHMET_DENIZ, f"{s:03d}.m4a")
    if not 1 <= s <= 114 or not os.path.exists(yol): raise HTTPException(404, "Ahmet Deniz kaydı sunucuda yok")
    return FileResponse(yol, media_type="audio/mp4", headers={"Cache-Control": "public, max-age=31536000"})
