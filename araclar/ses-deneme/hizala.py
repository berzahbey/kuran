"""Pasaj sesini Whisper ile ayetlere böler ve doğrular.

Whisper kelime zamanlarını verir; duyulan kelimeler mealin kelimeleriyle eşleştirilir, her ayetin ilk ve son kelimesinin
zamanından kesilir. Atlanan ayet "eksik", yanlış okunan ayet "hatalı" olarak işaretlenir; sessizliğe göre bölmedeki
kayma sorunu olmaz.

Kullanım (konteyner içinde): python hizala.py meal.json <ses klasörü> <parça klasörü> [dosya önekleri…]
Pasaj dosyası: <tür>-<model>-<ses>-<pasaj>.wav  (pasaj adı ton.py'deki PASAJLAR'dan)
Çıktı: doğru ayetler <parça klasörü>/<tür>-<model>-<ses>-<sure>-<ayet>.pcm, rapor <ses klasörü>/hizala-rapor.json
"""
import difflib, json, os, sys, wave
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dogrula import sade, karsilastir, ESIK

PASAJLAR = {"tekvir": (81, range(1, 15)), "duha": (93, range(1, 12)), "yusuf": (12, range(4, 7)), "fatiha": (1, range(1, 8))}


def hizala(kelimeler, ayet_metinleri):
    """kelimeler: [(metin, başlangıç, bitiş)], ayet_metinleri: [str] -> her ayet için (başlangıç, bitiş, kapsama) ya da None"""
    duyulan, zaman = [], []
    for w, b, s in kelimeler:
        for p in sade(w):
            duyulan.append(p); zaman.append((b, s))
    beklenen, sahibi = [], []
    for i, m in enumerate(ayet_metinleri):
        for p in sade(m):
            beklenen.append(p); sahibi.append(i)
    sm = difflib.SequenceMatcher(None, beklenen, duyulan, autojunk=False)
    eslesen = [[] for _ in ayet_metinleri]   # her ayetin eşleşen duyulan kelime sıraları
    for a, b, n in sm.get_matching_blocks():
        for k in range(n):
            eslesen[sahibi[a + k]].append(b + k)
    sonuc = []
    for i, m in enumerate(ayet_metinleri):
        toplam = len(sade(m))
        if not eslesen[i] or len(eslesen[i]) < max(1, toplam * 0.4):
            sonuc.append(None); continue
        sonuc.append([min(eslesen[i]), max(eslesen[i]), len(eslesen[i]) / toplam])
    return sonuc, duyulan, zaman


if __name__ == "__main__":
    from faster_whisper import WhisperModel
    meal = json.load(open(sys.argv[1], encoding="utf-8"))["ayetler"]
    ses_kl, parca_kl = sys.argv[2], sys.argv[3]; onekler = sys.argv[4:]
    os.makedirs(parca_kl, exist_ok=True)
    model = WhisperModel(os.environ.get("WHISPER_MODEL", "medium"), device="cpu", compute_type="int8")
    rapor_yol = os.path.join(ses_kl, "hizala-rapor.json")
    rapor = json.load(open(rapor_yol)) if os.path.exists(rapor_yol) else {}
    dosyalar = sorted(f for f in os.listdir(ses_kl) if f.endswith(".wav") and "KESIK" not in f
                      and f.rsplit("-", 1)[-1][:-4] in PASAJLAR and (not onekler or any(f.startswith(o) for o in onekler)))
    for f in dosyalar:
        on, ad = f[:-4].rsplit("-", 1)
        s, ayetler = PASAJLAR[ad]; ayetler = list(ayetler)
        metinler = [meal[str(s)][str(a)]["metin"] for a in ayetler]
        with wave.open(os.path.join(ses_kl, f)) as w:
            sr = w.getframerate(); pcm = w.readframes(w.getnframes())
        parcalar, _ = model.transcribe(os.path.join(ses_kl, f), language="tr", beam_size=5, word_timestamps=True, vad_filter=False)
        kelimeler = [(w.word, w.start, w.end) for p in parcalar for w in (p.words or [])]
        konum, duyulan, zaman = hizala(kelimeler, metinler)
        print(f"\n== {f}  ({len(kelimeler)} kelime duyuldu)", flush=True)
        # kesim noktaları: bir ayetin son kelimesi ile sonraki bulunan ayetin ilk kelimesi arasının ortası
        bulunan = [i for i, k in enumerate(konum) if k]
        sinir = {}
        for n, i in enumerate(bulunan):
            bas_k, son_k, _ = konum[i]
            bas = zaman[bas_k][0]; son = zaman[son_k][1]
            if n > 0:
                onceki_son = zaman[konum[bulunan[n - 1]][1]][1]; bas = (onceki_son + bas) / 2
            else:
                bas = max(0.0, bas - 0.15)
            if n < len(bulunan) - 1:
                sonraki_bas = zaman[konum[bulunan[n + 1]][0]][0]; son = (son + sonraki_bas) / 2
            else:
                son = son + 0.4
            sinir[i] = (bas, son)
        sonuc = {}
        for i, a in enumerate(ayetler):
            if not konum[i]:
                print(f"   ✗ {s}:{a}  EKSİK (okunmamış)", flush=True); sonuc[a] = "eksik"; continue
            bas_k, son_k, _ = konum[i]
            oran, farklar = karsilastir(metinler[i], " ".join(duyulan[bas_k:son_k + 1]))
            iyi = oran >= ESIK
            print(f"   {'✓' if iyi else '✗'} {s}:{a}  %{oran*100:.0f}  {sinir[i][0]:.1f}-{sinir[i][1]:.1f} sn", flush=True)
            for x in farklar: print(f"        {x}", flush=True)
            sonuc[a] = "dogru" if iyi else "hatali"
            b, e = int(sinir[i][0] * sr) * 2, int(sinir[i][1] * sr) * 2
            yol = os.path.join(parca_kl, f"{on}-{s}-{a}.pcm")
            if iyi: open(yol, "wb").write(pcm[b:e])
            elif os.path.exists(yol): os.remove(yol)
        rapor[f] = sonuc
        json.dump(rapor, open(rapor_yol, "w"), indent=1)
        d = sum(1 for v in sonuc.values() if v == "dogru")
        print(f"   → {d}/{len(ayetler)} ayet doğru", flush=True)
