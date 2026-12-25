"""Mealin yapay zekâ seslendirmesi (asıl Türkçe ses): Gemini TTS + Whisper doğrulaması, ayet ayet MP3.

Akış (her sure, sırayla):
  1. Metin sistemdeki son mealden alınır (yalın meal, dipnotsuz). Sesi bitmiş ve metni değişmemiş ayet atlanır.
  2. Bekleyen ayetler, sure sınırına bakılmadan pasajlara toplanır (en çok PASAJ_HARF harf: günde ~10 istek boşa gitmesin); her pasaja bir dil modeli tek bir okuma notu yazar
     (manaya uygun ton: kıyamet ağır ve ciddi, teselli yumuşak; asla neşeli ya da teatral değil).
  3. Gemini TTS pasajı tek istekte okur (ses: Charon, model: gemini-3.8-flash-lite-tts — Duhâ denemesinde seçilen).
  4. Whisper sesi yazıya döker; kelime zamanlarıyla ayetlere bölünür, her ayet mealle kelime kelime karşılaştırılır.
  5. Eksik ya da yanlış okunan ayetler biriktirilip toplu hâlde yeniden okutulur (en çok DENEME kez); yine olmazsa en iyisi kalır, "şüpheli" işaretlenir.
  6. Her ayet /veri/ses/meal/SSSAAA.mp3 olarak yazılır: uygulama hemen çalar ("Yalnız Türkçe" / "Arapça + Türkçe").
Ücretsiz kota dolunca ertesi gün kaldığı yerden sürer. Durum: /veri/ses/meal-yz/durum.json, günlük: gunluk.txt
Kullanım: python seslendir.py [sure listesi, ör. 93,81]   (boşsa 1..114)
"""
import base64, hashlib, io, json, os, re, sqlite3, subprocess, sys, time, wave, datetime, urllib.request, urllib.error
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ton                      # Gemini TTS ve okuma notu istekleri (ses-deneme/ton.py)
from ton import post, KotaBitti, SesYok
from hizala import hizala
from dogrula import karsilastir, sade

VERI = os.environ.get("VERI", "/veri")
DB = os.path.join(VERI, "kuran.db")
CIKTI = os.path.join(VERI, "ses", "meal")
IS = os.path.join(VERI, "ses", "meal-yz")
MODEL = os.environ.get("TTS_MODEL", "gemini-3.8-flash-lite-tts")
IKINCI = os.environ.get("TTS_MODEL2", "")   # kotası ayrı ikinci Gemini modeli (aynı ses); boşsa kullanılmaz
BILINEN = [MODEL, "gemini-3.8-flash-lite-tts", "gemini-3.8-flash-tts"]   # bunlarla okunmuş ayet yeniden okunmaz
SES = os.environ.get("TTS_SES", "Charon")
PASAJ_HARF = int(os.environ.get("PASAJ_HARF", "3000"))   # ücretsiz katmanda günde ~10 istek: pasaj ne kadar uzunsa o kadar çabuk biter
CHIRP = MODEL.startswith("chirp")   # Google Cloud TTS (Chirp 3 HD): ayda 1 milyon harf ücretsiz; ayet ayet okunur
AYLIK_SINIR = int(os.environ.get("AYLIK_SINIR", "950000"))   # ücretsiz 1 milyonun altında kesin durma sınırı (tekrarlar dahil)
ESIK = float(os.environ.get("DOGRULA_ESIK", "0.92"))
DENEME = int(os.environ.get("TEKRAR", "1" if CHIRP else "3"))
ARA = float(os.environ.get("TTS_ARA", "0.5" if CHIRP else "21"))           # istekler arası saniye (ücretsiz katman dakikada ~3 istek)
TEMEL = ton.TEMEL
NOTLU = os.environ.get("OKUMA_NOTU", "0") == "1"   # pasaja özel okuma notu; Fâtiha denemesinde notsuz okuma daha iyi bulundu
SR = 24000
os.makedirs(CIKTI, exist_ok=True); os.makedirs(IS, exist_ok=True)
DURUM_YOL = os.path.join(IS, "durum.json")
durum = json.load(open(DURUM_YOL)) if os.path.exists(DURUM_YOL) else {}

def log(*x):
    m = time.strftime("%Y-%m-%d %H:%M:%S ") + " ".join(str(i) for i in x)
    print(m, flush=True); open(os.path.join(IS, "gunluk.txt"), "a").write(m + "\n")

def kaydet():
    t = DURUM_YOL + ".tmp"; json.dump(durum, open(t, "w"), ensure_ascii=False); os.replace(t, DURUM_YOL)

def meal(s):
    c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    yl = {a: m for a, m in c.execute("SELECT a, metin FROM yalin_meal WHERE s=? AND metin IS NOT NULL AND metin!=''", (s,))}
    tm = {a: m for a, m in c.execute("SELECT a, metin FROM meal WHERE id='zahir' AND s=?", (s,))}
    c.close()
    ay = sorted(set(yl) | set(tm))
    return {a: re.sub(r"\s+", " ", re.sub(r"\[\d+\]", "", yl.get(a) or tm.get(a))).replace("’", "'").replace("‘", "'").strip() for a in ay}

def imza(t, model=None): return hashlib.sha1(f"{model or MODEL}|{SES}|{t}".encode()).hexdigest()[:12]

def _sessiz_nokta(pcm, a, b):
    """a–b saniye aralığında en sessiz 10 ms'nin ortası (ayet sınırı kelimenin ortasına ya da nefese denk gelmesin)."""
    import array
    a = max(0.0, a); b = max(a, b)
    if b - a < 0.02: return (a + b) / 2
    x = array.array("h"); x.frombytes(pcm[int(a * SR) * 2:int(b * SR) * 2])
    n = int(SR * 0.01); adim = n // 2
    e = [sum(v * v for v in x[i:i + n:4]) for i in range(0, max(1, len(x) - n), adim)]
    if not e: return (a + b) / 2
    esik = min(e) * 2 + 2000 * n // 4
    en_uzun, bas_i, i = (0, 0), None, 0
    for i, v in enumerate(e + [esik + 1]):   # en sessiz uzun aralığın ortası
        if v <= esik and bas_i is None: bas_i = i
        elif v > esik and bas_i is not None:
            if i - bas_i > en_uzun[1] - en_uzun[0]: en_uzun = (bas_i, i)
            bas_i = None
    o = (en_uzun[0] + en_uzun[1]) / 2 if en_uzun[1] > en_uzun[0] else e.index(min(e))
    return a + (o * adim + n / 2) / SR

def sessizler(pcm, a=0.0, b=None, enaz=0.15, esik=330):
    """a–b saniye aralığındaki sessiz bölümler [(başlangıç, bitiş)]."""
    import array
    a = max(0.0, a); b = min(len(pcm) / 2 / SR, b if b is not None else 1e9)
    x = array.array("h"); x.frombytes(pcm[int(a * SR) * 2:int(max(a, b) * SR) * 2])
    n, l, bas = SR // 100, [], None
    s = [sum(v * v for v in x[i:i + n:2]) / (n / 2) < esik * esik for i in range(0, len(x) - n + 1, n)]
    for i, q in enumerate(s + [False]):
        if q and bas is None: bas = i
        elif not q and bas is not None:
            if (i - bas) * 0.01 >= enaz: l.append((a + bas * 0.01, a + i * 0.01))
            bas = None
    return l

def yumusat(pcm, gir=0.012, cik=0.03):
    """Başa ve sona kısa ses açılışı/kapanışı: kesilen yerde çıt/cızırtı olmasın."""
    import array
    x = array.array("h"); x.frombytes(pcm[:len(pcm) // 2 * 2])
    g, c = min(len(x), int(SR * gir)), min(len(x), int(SR * cik))
    for i in range(g): x[i] = int(x[i] * i / g)
    for i in range(c): x[len(x) - 1 - i] = int(x[len(x) - 1 - i] * i / c)
    return x.tobytes()

def kuyruk_temizle(pcm):
    """Gemini bazen sesin sonuna ~150 ms'lik yüksek, hışırtılı bir gürültü patlaması ekliyor (geçişteki cızırtı).
    Son 1,2 sn içinde gürültü imzası (yüksek güç + yüksek sıfır geçiş oranı) varsa, ondan önceki son sessiz yerden keser."""
    import array
    x = array.array("h"); x.frombytes(pcm[:len(pcm) // 2 * 2])
    fr = int(SR * 0.02); bas = max(0, len(x) - int(SR * 1.2)); tepe = None
    for i in range(bas, len(x) - fr, fr):
        p = x[i:i + fr]
        if (sum(v * v for v in p) / fr) ** 0.5 > 9000 and sum(1 for k in range(1, fr) if (p[k] >= 0) != (p[k - 1] >= 0)) / fr > 0.16:
            tepe = i; break
    if tepe is None: return pcm
    f10 = fr // 2; i = tepe - f10
    while i > bas:   # patlamadan geriye: 30 ms'lik sessizlik ara
        if all(max(abs(v) for v in x[j:j + f10]) < 1500 for j in (i, i - f10, i - 2 * f10)):
            return x[:i + f10].tobytes()
        i -= f10
    return x[:max(0, tepe - f10)].tobytes()

def mp3(pcm, yol):
    pcm = yumusat(pcm if CHIRP else kuyruk_temizle(pcm))
    pad = b"\x00\x00" * int(SR * 0.12)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "s16le", "-ar", str(SR), "-ac", "1", "-i", "-",
                    "-b:a", "64k", yol + ".part.mp3"], input=pad + pcm + pad, check=True)
    os.replace(yol + ".part.mp3", yol)

def okuma_notu(s, metinler):
    istem = ("Aşağıda Kur'an'dan bir pasajın Türkçe meali var. Bir erkek okuyucu bunu sesli okuyacak. Pasajı bütün olarak oku, "
             "anlamını ve duygusunu kavra; okuyucuya İNGİLİZCE, en fazla 14 kelimelik TEK bir okuma talimatı yaz: ton, hız, vurgu "
             "(ör. 'grave and solemn, slow, heavy pauses' ya da 'gentle and consoling, warm, unhurried'). Saygılı ve ağırbaşlı kalsın; "
             "asla neşeli ya da teatral olmasın. Yalnızca talimatı yaz.\n\n" + "\n".join(metinler))
    try:
        n = None
        if os.environ.get("NVIDIA_KEY"):
            try:
                y = post("https://integrate.api.nvidia.com/v1/chat/completions",
                         {"model": ton.nvidia_model(), "messages": [{"role": "user", "content": istem}], "temperature": 0.2, "max_tokens": 1500},
                         {"Authorization": "Bearer " + os.environ["NVIDIA_KEY"]}, deneme=2, zaman=300)
                n = (y["choices"][0]["message"].get("content") or "").strip() or None   # düşünen modeller içeriği boş bırakabiliyor
            except Exception as e: log("   NVIDIA okuma notu olmadı, Gemini deneniyor:", e)
        if not n:
            y = post(f"https://generativelanguage.googleapis.com/v1beta/models/{ton.GEMINI_METIN}:generateContent",
                     {"contents": [{"role": "user", "parts": [{"text": istem}]}], "generationConfig": {"temperature": 0.2}},
                     {"x-goog-api-key": os.environ["GEMINI_KEY"]})
            n = y["candidates"][0]["content"]["parts"][0]["text"]
        n = re.sub(r"<think>.*?</think>", "", n, flags=re.S).strip().strip('"').splitlines()[-1].strip().strip('"')
        return n[:160]
    except KotaBitti: raise
    except Exception as e:
        log("   okuma notu alınamadı, yalnız temel üslup:", e); return ""

class AylikBitti(Exception): pass

def harf_say(n):
    """Aylık harf sayacı: istekten ÖNCE yazılır; sınır aşılacaksa istek hiç gönderilmez (ücret çıkmasın)."""
    import fcntl
    ay = (datetime.datetime.utcnow() - datetime.timedelta(hours=8)).strftime("%Y-%m")
    with open(os.path.join(IS, "chirp-harf.json"), "a+") as f:
        fcntl.flock(f, fcntl.LOCK_EX); f.seek(0); d = json.loads(f.read() or "{}")
        if d.get(ay, 0) + n > AYLIK_SINIR: raise AylikBitti(f"{ay}: {d.get(ay, 0)} harf kullanıldı, sınır {AYLIK_SINIR}")
        d[ay] = d.get(ay, 0) + n
        f.seek(0); f.truncate(); f.write(json.dumps(d)); f.flush(); os.fsync(f.fileno())

def chirp(metin):
    veri = json.dumps({"input": {"text": metin}, "voice": {"languageCode": "tr-TR", "name": f"tr-TR-Chirp3-HD-{SES}"},
                       "audioConfig": {"audioEncoding": "LINEAR16", "sampleRateHertz": SR, "speakingRate": float(os.environ.get("TTS_HIZ") or "1.0")}}).encode()
    anahtar = open(os.path.join(VERI, ".google-tts-anahtar")).read().strip()
    for i in range(4):
        harf_say(len(metin))
        try:
            r = urllib.request.Request("https://texttospeech.googleapis.com/v1/text:synthesize", data=veri,
                                       headers={"Content-Type": "application/json", "x-goog-api-key": anahtar})
            with urllib.request.urlopen(r, timeout=120) as y: ham = base64.b64decode(json.loads(y.read())["audioContent"])
            with wave.open(io.BytesIO(ham)) as w: return w.readframes(w.getnframes())
        except urllib.error.HTTPError as e:
            g = e.read().decode(errors="ignore")[:400]
            if e.code in (429, 500, 503) and i < 3: time.sleep(20 * (i + 1)); continue
            raise RuntimeError(f"Google TTS {e.code}: {g}")

_son = [0.0]
def oku(metinler, notu, model=None):
    bekle = ARA - (time.time() - _son[0])
    if bekle > 0: time.sleep(bekle)
    uslup = f"{TEMEL}; {notu.rstrip('.')}" if notu else TEMEL
    try:
        if CHIRP: return chirp(" ".join(metinler))
        return ton.tts(ton.pasaj_metni(metinler, [""] * len(metinler)), SES, uslup, model or MODEL)
    finally: _son[0] = time.time()

WM = []
def whisper():
    if not WM:
        from faster_whisper import WhisperModel
        WM.append(WhisperModel(os.environ.get("WHISPER_MODEL", "medium"), device="cpu", compute_type="int8",
                               cpu_threads=int(os.environ.get("WHISPER_IS", "4"))))
    return WM[0]

def yazıya(pcm):
    b = io.BytesIO()
    with wave.open(b, "wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm)
    b.seek(0)
    p, _ = whisper().transcribe(b, language="tr", beam_size=5, word_timestamps=True, vad_filter=False)
    return [(w.word, w.start, w.end) for x in p for w in (x.words or [])]

def bol(pcm, metinler):
    """Pasaj sesi -> her ayet için (pcm parçası, benzerlik) ya da None (okunmamış)."""
    kel = yazıya(pcm)
    if CHIRP:   # tek ayet: bölme yok, sesin tamamı kullanılır
        oran, fark = karsilastir(metinler[0], " ".join(k[0] for k in kel))
        return [(pcm, oran, fark, iyi_mi(metinler[0], oran, fark))]
    konum, duyulan, zaman = hizala(kel, metinler)
    bulunan = [i for i, k in enumerate(konum) if k]
    sonuc = [None] * len(metinler)
    # Ayet sınırı: Whisper kelime zamanlarını kaydırabildiği için (son hece sonraki ayete kalıyordu) önceki ayetin son kelimesinin
    # başından sonraki ayetin ilk kelimesinin sonuna kadar olan aralıktaki en uzun sessizlik aranır.
    sinir, saglam = {}, {}
    for i, j in zip(bulunan, bulunan[1:]):
        a, b = zaman[konum[i][1]], zaman[konum[j][0]]
        l = sessizler(pcm, a[0], b[1] + 0.3)
        if not l:
            m = _sessiz_nokta(pcm, a[1], b[0]); sinir[i, j] = (m, m); saglam[i, j] = False
        elif j == i + 1:
            u = max(l, key=lambda t: t[1] - t[0]); sinir[i, j] = ((u[0] + u[1]) / 2,) * 2; saglam[i, j] = True
        else:   # arada okunmamış sayılan ayet var: onun sesi iki komşuya da karışmasın
            sinir[i, j] = (sum(l[0]) / 2, sum(l[-1]) / 2); saglam[i, j] = True
    sure_ = len(pcm) / 2 / SR
    for n, i in enumerate(bulunan):
        bk, sk, _ = konum[i]
        if n: bas = sinir[bulunan[n - 1], i][1]
        else:
            l = [t for t in sessizler(pcm, 0, zaman[bk][1], 0.05)]; bas = max(0.0, l[-1][1] - 0.25) if l and i == 0 and l[-1][1] <= zaman[bk][0] + 0.5 else max(0.0, zaman[bk][0] - 0.3)
        if n < len(bulunan) - 1: son = sinir[i, bulunan[n + 1]][0]
        elif i == len(metinler) - 1: son = sure_   # pasajın sonu: son hece kesilmesin
        else: l = sessizler(pcm, zaman[sk][0]); son = sum(l[0]) / 2 if l else sure_
        oran, fark = karsilastir(metinler[i], " ".join(duyulan[bk:sk + 1]))
        temiz = all(saglam.get(k, True) for k in ((bulunan[n - 1], i) if n else None, (i, bulunan[n + 1]) if n < len(bulunan) - 1 else None))
        if not temiz: fark = fark + ["kesim: ayetler arasında sessizlik yok"]
        sonuc[i] = (pcm[int(bas * SR) * 2:int(son * SR) * 2], oran, fark, temiz and iyi_mi(metinler[i], oran, fark))
    return sonuc

def _yazim(x):   # "de/da" bağlacı ve boşluk farkı (Whisper "de"yi "da", "Allah'ın"ı "Allah ın" yazabiliyor)
    # okunuşu aynı, yazılışı farklı olanlar: "Allah ın", tesbih/tespih, fetihden/fetihten, "halkı ile"/halkıyla, -lar ise/-larsa
    x = re.sub(r"\s+i([ls])e\b", r"\1e", x)
    x = re.sub(r"(?<=\w)y?([ls])[ae]\b", r"\1e", x)
    x = re.sub(r"\brasul", "resul", x)
    x = "".join({"da": "de", "ta": "de", "te": "de"}.get(w, w[:1] + w[1:].translate(str.maketrans("bcdg", "pçtk"))) for w in x.split())
    return x.translate(str.maketrans("ç", "c"))

def onemli(fark):
    """Yalnız yazım farkı olanları at: Whisper "Allah'ın"ı "Allah ın" diye ayırıyor (boşluklar atılınca aynı)."""
    k = []
    for f in fark:
        g = re.findall(r"«([^»]*)»", f)
        if len(g) == 2 and _yazim(g[0]) == _yazim(g[1]): continue
        k.append(f)
    return k

def iyi_mi(metin, oran, fark):
    """Kabul: benzerlik eşiğin üstünde ya da kısa ayette en çok bir kelime farkı (Whisper özel adları farklı yazabiliyor)."""
    if oran >= ESIK or not onemli(fark): return True
    n = len(sade(metin))
    yanlis = 0
    for f in onemli(fark):   # "replace: «beklenen» → «duyulan»": farklı kelime sayısı (iki taraftan büyüğü)
        g = re.findall(r"«([^»]*)»", f)
        yanlis += max([len(x.split()) for x in g] + [1])
    return yanlis <= max(1, round(n * 0.08))

def pasajlar(bekleyen, metin):
    grup, harf = [], 0
    for a in bekleyen:
        if grup and (CHIRP or harf + len(metin[a]) > PASAJ_HARF or a != grup[-1] + 1):
            yield grup; grup, harf = [], 0
        grup.append(a); harf += len(metin[a])
    if grup: yield grup

def yarina_kadar_bekle(neden):
    # Gemini ücretsiz kotası Pasifik saatiyle gece yarısı yenilenir (Amsterdam 09:00); 10 dk pay
    simdi = datetime.datetime.utcnow(); hedef = simdi.replace(hour=8, minute=10, second=0, microsecond=0)
    if hedef <= simdi: hedef += datetime.timedelta(days=1)
    log(f"Günlük ücretsiz kota doldu ({neden[:120]}). {hedef:%Y-%m-%d %H:%M} UTC'de sürecek.")
    time.sleep((hedef - simdi).total_seconds())

def gelecek_ayi_bekle(neden):
    simdi = datetime.datetime.utcnow()
    hedef = (simdi - datetime.timedelta(hours=8)).replace(day=1, hour=12, minute=0, second=0) + datetime.timedelta(days=32)
    hedef = hedef.replace(day=1)
    log(f"Aylık ücretsiz harf sınırına gelindi ({neden}). {hedef:%Y-%m-%d} günü sürecek; ücret çıkmaz.")
    time.sleep((hedef - simdi).total_seconds())

def sure_isle(s):
    metin = meal(s)
    def bitti(a):
        d = durum.get(f"{s}:{a}", {})
        return (d.get("imza") == imza(metin[a]) and bool(d.get("not")) == NOTLU
                and os.path.exists(os.path.join(CIKTI, f"{s:03d}{a:03d}.mp3")))
    bekleyen = [a for a in metin if not bitti(a)]
    if not bekleyen: return
    log(f"== {s}. sure: {len(bekleyen)}/{len(metin)} ayet okunacak")
    for grup in pasajlar(bekleyen, metin):
        metinler = [metin[a] for a in grup]
        notu = okuma_notu(s, metinler) if NOTLU else ""
        log(f"   {s}:{grup[0]}-{grup[-1]}  not: {notu}")
        pcm = oku(metinler, notu)
        parca = bol(pcm, metinler)
        for a, m, p in zip(grup, metinler, parca):
            en_iyi = p
            k = 0
            while (en_iyi is None or not en_iyi[3]) and k < DENEME:
                k += 1
                log(f"   {s}:{a} {'okunmamış' if en_iyi is None else 'benzerlik %%%d' % (en_iyi[1] * 100)} → tek başına yeniden ({k})"
                    + ("" if en_iyi is None else "  duyulan fark: " + " | ".join(en_iyi[2])[:300]))
                tek = oku([m], notu)
                yeni = bol(tek, [m])[0]
                if yeni and (en_iyi is None or (yeni[3], yeni[1]) > (en_iyi[3], en_iyi[1])): en_iyi = yeni
            if en_iyi is None:
                log(f"   ✗ {s}:{a} okunamadı, sonra yeniden denenecek"); continue
            mp3(en_iyi[0], os.path.join(CIKTI, f"{s:03d}{a:03d}.mp3"))
            durum[f"{s}:{a}"] = {"imza": imza(m), "oran": round(en_iyi[1], 3), "durum": "tamam" if en_iyi[3] else "şüpheli",
                                 "fark": en_iyi[2][:6], "not": notu, "tarih": time.strftime("%Y-%m-%d %H:%M"), "yumusak": 2}
            if not en_iyi[3]: log(f"   ? {s}:{a} şüpheli kaldı (%{en_iyi[1]*100:.0f}) — dinleyip kontrol edin. Duyulan fark: " + " | ".join(en_iyi[2])[:300])
        kaydet()
    t = [durum.get(f"{s}:{a}", {}).get("durum") for a in metin]
    log(f"   {s}. sure: {t.count('tamam')} tamam, {t.count('şüpheli')} şüpheli, {len(metin) - t.count('tamam') - t.count('şüpheli')} eksik")

def toplu(sureler):
    """Gemini: bütün surelerin bekleyen ayetleri tek kuyrukta; her istek PASAJ_HARF'e kadar doldurulur."""
    metin, sira = {}, []
    for s in sureler:
        for a, t in meal(s).items(): metin[(s, a)] = t; sira.append((s, a))
    ad = lambda k: f"{k[0]}:{k[1]}"
    yol = lambda k: os.path.join(CIKTI, f"{k[0]:03d}{k[1]:03d}.mp3")
    dy = os.path.join(IS, "deneme.json"); say = json.load(open(dy)) if os.path.exists(dy) else {}
    for k in [k for k in say if k not in durum]: del say[k]   # hiç okunamamışlara her başlatmada yeni hak
    kabul = lambda k: {imza(metin[k], m) for m in ([MODEL] if CHIRP else BILINEN)}
    im = {k: kabul(k) for k in sira}
    def hal(k):
        """yeni | tekrar | tamam"""
        d = durum.get(ad(k), {}); n = say.get(ad(k), 0)
        gecerli = d.get("imza") in im[k] and bool(d.get("not")) == NOTLU and os.path.exists(yol(k))
        if gecerli: return "tekrar" if d.get("durum") == "şüpheli" and 0 < n < DENEME else "tamam"   # sayacı olmayan şüpheliler eskiden denenmiş
        if d and d.get("imza") not in im[k]: say.pop(ad(k), None); n = 0   # meal metni değişmiş
        return "yeni" if n == 0 else "tekrar" if n < DENEME + 2 else "tamam"
    def doldur(l):
        g, h = [], 0
        for k in l:
            if g and h + len(metin[k]) > PASAJ_HARF: break
            g.append(k); h += len(metin[k])
        return g
    modeller = [m for m in (MODEL, IKINCI) if m]; bosta = {m: 0 for m in modeller}
    ozel = []   # ses gelmeyen pasajın yarıları
    basla = sum(hal(k) != "tamam" for k in sira)
    log(f"{basla} ayet okunacak, {sum(len(metin[k]) for k in sira if hal(k) != 'tamam')} harf")
    while True:
        yeni = [k for k in sira if hal(k) == "yeni"]; tek = [k for k in sira if hal(k) == "tekrar"]
        if ozel: grup = ozel.pop(0)
        elif tek and (not yeni or sum(len(metin[k]) for k in tek) >= PASAJ_HARF): grup = doldur(tek)
        elif yeni:
            grup = doldur(yeni)
            if len(grup) == len(yeni): grup = doldur(yeni + tek)   # son pasajda boş kalan yer tekrarlarla dolsun
        else: return
        hazir = [m for m in modeller if bosta[m] <= time.time()]
        if not hazir:
            if grup: ozel.insert(0, grup)
            for m in modeller: bosta[m] = 0
            yarina_kadar_bekle("bütün modeller"); continue
        model = hazir[0]; metinler = [metin[k] for k in grup]
        notu = okuma_notu(grup[0][0], metinler) if NOTLU else ""
        log(f"   {ad(grup[0])} … {ad(grup[-1])}: {len(grup)} ayet, {sum(map(len, metinler))} harf [{model}]" + (f"  not: {notu}" if notu else ""))
        try: pcm = oku(metinler, notu, model)
        except KotaBitti as e:
            log(f"   {model}: günlük kota doldu ({str(e)[:100]})"); bosta[model] = time.time() + 1e9; ozel.insert(0, grup); continue
        except SesYok as e:
            log(f"   ses gelmedi ({str(e)[:150]})" + (" → ikiye bölünüyor" if len(grup) > 1 else ""))
            if len(grup) > 1: ozel[:0] = [grup[:len(grup) // 2], grup[len(grup) // 2:]]
            else: say[ad(grup[0])] = say.get(ad(grup[0]), 0) + 1
            json.dump(say, open(dy, "w")); continue
        except Exception:
            ozel.insert(0, grup); log("   istek hatası, 5 dk sonra yeniden:", repr(sys.exc_info()[1])[:300]); time.sleep(300); continue
        iyi = 0
        for k, m, p in zip(grup, metinler, bol(pcm, metinler)):
            say[ad(k)] = say.get(ad(k), 0) + 1; d = durum.get(ad(k), {})
            if p is None:
                log(f"   {ad(k)} okunmamış" + ("" if say[ad(k)] < DENEME + 2 else " ✗ bırakıldı; 'yeniden' ile okutabilirsiniz")); continue
            eski = d.get("oran", 0) if d.get("imza") in im[k] and os.path.exists(yol(k)) else -1
            if p[3]: iyi += 1
            else: log(f"   {ad(k)} %{p[1] * 100:.0f}" + (" → tekrar listesinde" if say[ad(k)] < DENEME else " ? şüpheli kaldı, dinleyin") + "  " + " | ".join(p[2])[:200])
            if p[3] or p[1] > eski:
                mp3(p[0], yol(k))
                durum[ad(k)] = {"imza": imza(m, model), "oran": round(p[1], 3), "durum": "tamam" if p[3] else "şüpheli", "fark": p[2][:6],
                                "not": notu, "tarih": time.strftime("%Y-%m-%d %H:%M"), "yumusak": 2, "model": model}
        json.dump(say, open(dy, "w")); kaydet()
        log(f"   → {iyi}/{len(grup)} tamam; kalan {sum(hal(k) != 'tamam' for k in sira)} ayet")

def tara():
    """Hazır seslerde konuşmanın ortasından kesilmiş ayet sınırlarını bulur; iki yandaki ayetleri yeniden okunacaklar listesine alır
    (yenisi gelene kadar eski ses çalar)."""
    uc = {}
    for f in sorted(os.listdir(CIKTI)):
        if not re.fullmatch(r"\d{6}\.mp3", f): continue
        pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", os.path.join(CIKTI, f), "-f", "s16le", "-ar", str(SR), "-ac", "1", "-"], capture_output=True).stdout
        t = len(pcm) / 2 / SR; l = sessizler(pcm, 0, None, 0.02)
        uc[int(f[:3]), int(f[3:6])] = (l[0][1] if l and l[0][0] < 0.03 else 0, t - l[-1][0] if l and l[-1][1] > t - 0.05 else 0)
    bozuk = set()
    for (s, a), (b, e) in uc.items():
        if e <= 0.155: bozuk.add((s, a))
        if (s, a + 1) in uc and e <= 0.175 and uc[s, a + 1][0] <= 0.175: bozuk |= {(s, a), (s, a + 1)}
    dy = os.path.join(IS, "deneme.json"); say = json.load(open(dy)) if os.path.exists(dy) else {}
    for s, a in bozuk: durum.pop(f"{s}:{a}", None); say.pop(f"{s}:{a}", None)
    json.dump(say, open(dy, "w")); kaydet()
    print(f"{len(uc)} ayet tarandı, {len(bozuk)} ayet yeniden okunacak:", ", ".join(f"{s}:{a}" for s, a in sorted(bozuk)))

def eskileri_yumusat():
    """Önceden yazılmış ayet seslerinin başına/sonuna ses açılışı/kapanışı ekler (yeniden okutmadan, kota harcamadan)."""
    n = 0
    for f in sorted(os.listdir(CIKTI)):
        if not f.endswith(".mp3"): continue
        k = f"{int(f[:3])}:{int(f[3:6])}"; d = durum.get(k)
        if not d or d.get("yumusak") == 2: continue
        y = os.path.join(CIKTI, f)
        pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", y, "-f", "s16le", "-ar", str(SR), "-ac", "1", "-"], capture_output=True, check=True).stdout
        import array
        x = array.array("h"); x.frombytes(pcm[:len(pcm) // 2 * 2])
        esik = 300; i = 0; j = len(x)
        while i < len(x) and abs(x[i]) < esik: i += 1
        while j > i and abs(x[j - 1]) < esik: j -= 1
        if j - i < SR * 0.2: continue
        i = max(0, i - int(SR * 0.01)); j = min(len(x), j + int(SR * 0.01))
        mp3(x[i:j].tobytes(), y)
        d["yumusak"] = 2; n += 1
    taze = json.load(open(DURUM_YOL)) if os.path.exists(DURUM_YOL) else {}   # arada yazılmış kayıtları ezme
    for k, v in durum.items():
        if v.get("yumusak") and k in taze: taze[k]["yumusak"] = v["yumusak"]
    durum.clear(); durum.update(taze); kaydet(); print(f"{n} ayet sesi yumuşatıldı")

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "tara":
    tara(); sys.exit(0)

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "yumusat":
    eskileri_yumusat(); sys.exit(0)

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "ornek2":   # ikinci Gemini modeliyle dinleme örneği
    kl = os.path.join(VERI, "ses", "ornek"); os.makedirs(kl, exist_ok=True)
    for ad, s, ay in (("duha", 93, range(1, 12)), ("tekvir", 81, range(1, 30))):
        m = meal(s); mp3(oku([m[a] for a in ay], "", "gemini-3.8-flash-tts"), os.path.join(kl, f"ikinci-{ad}.mp3")); print("hazır:", f"ikinci-{ad}.mp3", flush=True)
    sys.exit(0)

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "ornek":   # uygulamadaki seslere dokunmadan dinleme örneği
    kl = os.path.join(VERI, "ses", "ornek"); os.makedirs(kl, exist_ok=True)
    for ad, s, ay in (("fatiha", 1, range(1, 8)), ("duha", 93, range(1, 12)), ("tekvir", 81, range(1, 30)), ("bakara", 2, range(1, 8))):
        m = meal(s); bos = b"\x00\x00" * int(SR * 0.6)
        mp3(bos.join(oku([m[a]], "") for a in ay if a in m), os.path.join(kl, f"chirp-{ad}.mp3")); print("hazır:", f"chirp-{ad}.mp3", flush=True)
    sys.exit(0)

if __name__ == "__main__":
    # önceki sürümde yalnız yazım farkı yüzünden "şüpheli" sayılanları düzelt
    for k, v in durum.items():
        if v.get("durum") == "şüpheli" and v.get("fark") is not None and not onemli(v["fark"]): v["durum"] = "tamam"
    kaydet()
    sureler = [int(x) for x in (sys.argv[1] if len(sys.argv) > 1 else "").split(",") if x.strip()] or list(range(114, 0, -1))   # sondan başa: kısa sureler önce biter
    log(f"Başladı: {len(sureler)} sure, model {MODEL}, ses {SES}, {'okuma notlu' if NOTLU else 'notsuz (temel üslup)'}")
    if not CHIRP:
        toplu(sureler); log("Bitti.")
        if len(sys.argv) < 2 or not sys.argv[1]: time.sleep(86400)   # arka planda: günde bir, meal değişmiş mi bakılır
        sys.exit(0)
    for tur in (1, 2):   # ikinci tur: ilk turda okunamayan ayetler
      i = 0
      while i < len(sureler):
        try:
            sure_isle(sureler[i]); i += 1
        except AylikBitti as k:
            kaydet(); gelecek_ayi_bekle(str(k))
        except KotaBitti as k:
            kaydet(); yarina_kadar_bekle(str(k))
        except Exception as e:
            kaydet(); log(f"!!! {sureler[i]}. surede hata: {e!r} — 5 dk sonra yeniden"); time.sleep(300)
    log("Bitti.")
