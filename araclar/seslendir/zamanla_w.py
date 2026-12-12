"""Sure kayıtlarında ayet başlangıçlarını Whisper ile bulur (sessizliğe göre tahminden kesin): kayıt yazıya dökülür,
kelimeler meal metniyle eşleştirilir, her ayetin ilk kelimesinin zamanı başlangıç olur. Bulunamayan ayet komşularından
oranlanır. Çıktı: /veri/ses/<k>/NNN.json  {"1": 3.2, "2": 9.8, …}
Kullanım: python zamanla_w.py <k> [sure listesi]"""
import json, os, re, sqlite3, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hizala import hizala
from faster_whisper import WhisperModel

K = sys.argv[1] if len(sys.argv) > 1 else "zahir"
KL = os.path.join("/veri/ses", K)
L = [int(x) for x in (sys.argv[2] if len(sys.argv) > 2 else "").split(",") if x.strip()]
db = sqlite3.connect("file:/veri/kuran.db?mode=ro", uri=True)
model = WhisperModel(os.environ.get("WHISPER_MODEL", "small"), device="cpu", compute_type="int8", cpu_threads=int(os.environ.get("WHISPER_IS", "4")))

def metinler(s):
    yl = {a: m for a, m in db.execute("SELECT a, metin FROM yalin_meal WHERE s=? AND metin IS NOT NULL AND metin!=''", (s,))}
    tm = {a: m for a, m in db.execute("SELECT a, metin FROM meal WHERE id='zahir' AND s=?", (s,))}
    ay = sorted(set(yl) | set(tm))
    return ay, [re.sub(r"\[\d+\]", "", yl.get(a) or tm.get(a)) for a in ay]

sureler = L or sorted(int(f[:3]) for f in os.listdir(KL) if re.fullmatch(r"\d{3}\.m4a", f) and int(f[:3]) <= 114)
for s in sureler:
    bas = time.time(); yol = os.path.join(KL, f"{s:03d}.m4a")
    wav = f"/tmp/{s:03d}.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", yol, "-ac", "1", "-ar", "16000", wav], check=True)
    sure = float(subprocess.run(["ffprobe", "-v", "quiet", "-show_entries", "format=duration", "-of", "csv=p=0", yol], capture_output=True, text=True).stdout or 0)
    ay, tm = metinler(s)
    p, _ = model.transcribe(wav, language="tr", beam_size=1, word_timestamps=True, vad_filter=False, condition_on_previous_text=False)
    kel = [(w.word, w.start, w.end) for x in p for w in (x.words or [])]
    os.remove(wav)
    konum, duyulan, zaman = hizala(kel, tm)
    t = [zaman[k[0]][0] if k else None for k in konum]
    # sıra bozan (öncekinden önce düşen) eşleşmeyi at, bulunamayanları komşulardan oranla
    son = -1
    for i, x in enumerate(t):
        if x is not None and x <= son: t[i] = None
        elif x is not None: son = x
    bil = [i for i, x in enumerate(t) if x is not None]
    if not bil: print(f"{s:03d}: eşleşme yok, atlandı", flush=True); continue
    for i, x in enumerate(t):
        if x is not None: continue
        once = max((j for j in bil if j < i), default=None); sonra = min((j for j in bil if j > i), default=None)
        if once is None: t[i] = t[sonra] * i / max(sonra, 1) if t[sonra] else 0.0
        elif sonra is None: t[i] = t[once] + (sure - t[once]) * (i - once) / (len(t) - once)
        else: t[i] = t[once] + (t[sonra] - t[once]) * (i - once) / (sonra - once)
    json.dump({str(a): round(max(0.0, x - 0.25), 2) for a, x in zip(ay, t)}, open(os.path.join(KL, f"{s:03d}.json"), "w"))
    print(f"{s:03d}: {len(ay)} ayet, {len(bil)} ayet sözden bulundu (%{len(bil)*100//len(ay)}), {round(time.time()-bas)} sn", flush=True)
