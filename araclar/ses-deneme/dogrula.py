"""Seslendirme doğrulaması: ayet seslerini Whisper ile yazıya döker, mealle kelime kelime karşılaştırır.

Kullanım (konteyner içinde): python dogrula.py meal.json <parça klasörü> [dosya önekleri…]
Parça adları: <tür>-<model>-<ses>-<sure>-<ayet>.pcm (24 kHz, 16 bit, mono)
"""
import difflib, json, os, re, sys, unicodedata

ESIK = float(os.environ.get("DOGRULA_ESIK", "0.92"))   # kelime benzerliği bunun altındaysa ayet hatalı sayılır


def sade(t):
    """Karşılaştırma için: küçük harf, şapkasız, noktalamasız, parantez içi korunur ama işaretleri atılır."""
    t = t.replace("I", "ı").replace("İ", "i").lower()
    t = unicodedata.normalize("NFD", t)
    t = "".join(c for c in t if unicodedata.category(c) != "Mn" or c in "̇")   # â→a, û→u (ç, ş, ğ, ö, ü korunur: onlar ayrı harf)
    t = unicodedata.normalize("NFC", t).replace("i̇", "i")
    t = re.sub(r"\[\d+\]", " ", t)
    t = re.sub(r"['’‘`]", "", t)
    t = re.sub(r"[^\w\s]", " ", t)
    return t.split()


def karsilastir(beklenen, duyulan):
    a, b = sade(beklenen), sade(duyulan)
    sm = difflib.SequenceMatcher(None, a, b)
    farklar = []
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal": continue
        farklar.append(f"{op}: «{' '.join(a[i1:i2])}» → «{' '.join(b[j1:j2])}»")
    return sm.ratio(), farklar


if __name__ == "__main__":
    import wave, tempfile
    from faster_whisper import WhisperModel
    meal = json.load(open(sys.argv[1], encoding="utf-8"))["ayetler"]
    klasor = sys.argv[2]; onekler = sys.argv[3:]
    model = WhisperModel(os.environ.get("WHISPER_MODEL", "medium"), device="cpu", compute_type="int8")
    dosyalar = sorted(f for f in os.listdir(klasor) if f.endswith(".pcm") and (not onekler or any(f.startswith(o) for o in onekler)))
    hatali = 0
    for f in dosyalar:
        s, a = map(int, f[:-4].split("-")[-2:])
        with tempfile.NamedTemporaryFile(suffix=".wav") as g:
            with wave.open(g.name, "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(open(os.path.join(klasor, f), "rb").read())
            parcalar, _ = model.transcribe(g.name, language="tr", beam_size=5, vad_filter=False)
            duyulan = " ".join(p.text for p in parcalar).strip()
        oran, farklar = karsilastir(meal[str(s)][str(a)]["metin"], duyulan)
        durum = "✓" if oran >= ESIK else "✗"
        if oran < ESIK: hatali += 1
        print(f"{durum} {f[:-4]}  benzerlik %{oran*100:.0f}", flush=True)
        if farklar and oran < 1:
            print(f"     duyulan: {duyulan}", flush=True)
            for x in farklar: print(f"     {x}", flush=True)
    print(f"\n{len(dosyalar)} ayetten {hatali} tanesi eşik (%{ESIK*100:.0f}) altında.", flush=True)
