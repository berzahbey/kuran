"""Ezber: bir bölümün (ya da pekiştirme grubunun) bütün adımlarını tekrarları ve aradaki sessizlikle birlikte
tek bir MP3 dosyasına birleştirir. Kilit ekranında bölüm tek bir parça gibi çalar; ileri/geri sarma doğal çalışır.

Dönüştürme yapılmaz (ffmpeg gerekmez): kârinin ayet MP3'lerinin çerçeveleri arka arkaya eklenir,
sessizlik aynı biçimde boş çerçevelerle yapılır, başa toplam süreyi bildiren bir Xing çerçevesi konur.
"""
import hashlib, json, os, re, struct
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
import ses as S
import veri as V

router = APIRouter()
ONBELLEK = os.path.join(S.SES, "ezber-onbellek")

_BR = {(1, 3): [0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320],
       (2, 3): [0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160]}
_SR = {1: [44100, 48000, 32000], 2: [22050, 24000, 16000], 25: [11025, 12000, 8000]}

def _baslik(b):
    """4 baytlık MPEG ses çerçevesi başlığını çözer; geçersizse None."""
    if len(b) < 4 or b[0] != 0xFF or (b[1] & 0xE0) != 0xE0: return None
    vb = (b[1] >> 3) & 3; katman = (b[1] >> 1) & 3
    if vb == 1 or katman != 1: return None          # yalnız Layer III
    surum = {3: 1, 2: 2, 0: 25}[vb]
    bi = b[2] >> 4; si = (b[2] >> 2) & 3; dolgu = (b[2] >> 1) & 1
    if bi in (0, 15) or si == 3: return None
    br = _BR[(1 if surum == 1 else 2, 3)][bi] * 1000; sr = _SR[surum][si]
    ornek = 1152 if surum == 1 else 576
    uzun = ornek // 8 * br // sr + dolgu
    mono = (b[3] >> 6) == 3
    yan = (17 if mono else 32) if surum == 1 else (9 if mono else 17)
    return {"surum": surum, "sr": sr, "ornek": ornek, "uzun": uzun, "yan": yan, "crc": not (b[1] & 1), "br": br}

def cerceveler(veri):
    """(çerçeve baytları listesi, örnekleme hızı, çerçeve başına örnek, ilk başlık) — ID3 ve Xing/Info/VBRI çerçeveleri atlanır."""
    i = 0
    if veri[:3] == b"ID3":
        i = 10 + ((veri[6] & 0x7F) << 21 | (veri[7] & 0x7F) << 14 | (veri[8] & 0x7F) << 7 | (veri[9] & 0x7F))
    son = len(veri) - (128 if veri[-128:-125] == b"TAG" else 0)
    l, ilk = [], None
    while i + 4 <= son:
        h = _baslik(veri[i:i + 4])
        if not h or i + h["uzun"] > son:
            i += 1; continue
        c = veri[i:i + h["uzun"]]
        o = 4 + (2 if h["crc"] else 0) + h["yan"]
        if not l and (c[o:o + 4] in (b"Xing", b"Info") or c[36:40] == b"VBRI"):
            i += h["uzun"]; continue
        if ilk is None: ilk = h
        elif h["sr"] != ilk["sr"]: i += h["uzun"]; continue
        l.append(c); i += h["uzun"]
    return l, ilk

def _bos(ornek_baslik, h):
    """Sessiz çerçeve: aynı başlık (CRC'siz, dolgusuz), yan bilgi ve veri sıfır."""
    b = bytearray(ornek_baslik[:4]); b[1] |= 1; b[2] &= ~2 & 0xFF
    hh = _baslik(bytes(b))
    return bytes(b) + b"\x00" * (hh["uzun"] - 4)

def _xing(bos, h, n, toplam):
    c = bytearray(bos); o = 4 + h["yan"]
    c[o:o + 16] = b"Xing" + struct.pack(">III", 3, n, toplam)
    return bytes(c)

def _plan_coz(p):
    """'1x10;2x10;1-2x10' → [([1],10),([2],10),([1,2],10)]"""
    adim = []
    for k in p.split(";"):
        m = re.fullmatch(r"(\d+)(?:-(\d+))?x(\d+)", k.strip())
        if not m: raise HTTPException(400, "plan")
        a, b, n = int(m[1]), int(m[2] or m[1]), int(m[3])
        if b < a or b - a > 60 or not 1 <= n <= 50: raise HTTPException(400, "plan")
        adim.append((list(range(a, b + 1)), n))
    if not adim or len(adim) > 80: raise HTTPException(400, "plan")
    return adim

@router.get("/api/ses/ezber/{kari}/{s}.json")
def ezber_parca(kari: str, s: int, p: str, ara: int = 600, gecis: int = 1500):
    """Bölümü tek dosyada birleştirir; dosya adresini ve zaman çizelgesini verir.
    parca: [başlangıç sn, bitiş sn, adım sırası, tekrar, adımdaki ayet sırası, ayet]"""
    if kari not in S.KARILER or not 1 <= s <= 114: raise HTTPException(404, "yok")
    adim = _plan_coz(p); ara = max(0, min(5000, ara)); gecis = max(0, min(5000, gecis))
    anahtar = hashlib.sha1(f"{kari}|{s}|{p}|{ara}|{gecis}|1".encode()).hexdigest()[:20]
    yol = os.path.join(ONBELLEK, anahtar + ".mp3"); jy = yol[:-4] + ".json"
    if os.path.exists(yol) and os.path.exists(jy):
        return json.load(open(jy, encoding="utf-8"))
    ayetler = sorted({a for l, _ in adim for a in l})
    if any(not S._gecerli(s, a) for a in ayetler): raise HTTPException(400, "ayet")
    parca = {}
    h = None; ornek_b = None
    for a in ayetler:
        if not os.path.exists(S._yol(kari, s, a)) and not S._cek(kari, s, a):
            raise HTTPException(503, "Tilavet indirilemedi (internet bağlantısı?)")
        c, hh = cerceveler(open(S._yol(kari, s, a), "rb").read())
        if not c: raise HTTPException(500, f"ses okunamadı {s}:{a}")
        if h is None: h, ornek_b = hh, c[0]
        elif hh["sr"] != h["sr"]: raise HTTPException(500, "kâri dosyaları farklı biçimde")
        parca[a] = c
    cs = h["ornek"] / h["sr"]          # bir çerçevenin süresi
    bos = _bos(ornek_b, h)
    def sessiz(ms): return [bos] * round(ms / 1000 / cs)
    govde, zc, n = [], [], 0
    for ai, (l, tekrar) in enumerate(adim):
        for t in range(tekrar):
            for j, a in enumerate(l):
                zc.append([round(n * cs, 3), round((n + len(parca[a])) * cs, 3), ai, t, j, a])
                govde.extend(parca[a]); n += len(parca[a])
            ek = sessiz(gecis if t == tekrar - 1 and ai < len(adim) - 1 else ara) if not (t == tekrar - 1 and ai == len(adim) - 1) else []
            govde.extend(ek); n += len(ek)
    toplam = sum(len(x) for x in govde) + len(bos)
    os.makedirs(ONBELLEK, exist_ok=True)
    gecici = yol + ".part"
    with open(gecici, "wb") as f:
        f.write(_xing(bos, _baslik(bos), n, toplam))
        for x in govde: f.write(x)
    os.replace(gecici, yol)
    sonuc = {"url": f"/api/ses/ezber/dosya/{anahtar}.mp3", "sure": round(n * cs, 3), "parca": zc}
    json.dump(sonuc, open(jy, "w", encoding="utf-8"))
    _temizle()
    return sonuc

def _temizle(sinir=2_000_000_000):
    """Önbellek 2 GB'ı aşarsa en eski dosyaları siler."""
    try:
        l = sorted((os.path.getmtime(os.path.join(ONBELLEK, f)), os.path.join(ONBELLEK, f)) for f in os.listdir(ONBELLEK))
        top = sum(os.path.getsize(y) for _, y in l)
        for _, y in l:
            if top <= sinir: break
            top -= os.path.getsize(y); os.remove(y)
    except Exception: pass

@router.get("/api/ses/ezber/dosya/{ad}.mp3")
def ezber_dosya(ad: str):
    if not re.fullmatch(r"[0-9a-f]{20}", ad): raise HTTPException(404, "yok")
    yol = os.path.join(ONBELLEK, ad + ".mp3")
    if not os.path.exists(yol): raise HTTPException(404, "yok")
    return FileResponse(yol, media_type="audio/mpeg", headers={"Cache-Control": "public, max-age=31536000"})
