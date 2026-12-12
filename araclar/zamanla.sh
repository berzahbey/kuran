#!/bin/bash
# Sure kayıtlarında (veri/ses/<k>/NNN.m4a) her ayetin başladığı saniyeyi bulur ve NNN.json yazar.
# Uygulama bu dosyayla seçilen ayete atlar ve okunan ayeti işaretler; dosya yoksa süreyi metin uzunluğuna göre tahmin eder.
# Yöntem: ffmpeg silencedetect ile sessizlikler bulunur; ayet sınırları, ayet uzunluğu ve cümle sayısına göre
# en uygun sessizliklere yerleştirilir (paragraf arası duraklamalar cümle arasından uzunsa sonuç kesinleşir).
#   bash zamanla.sh                 (bizim meal, tüm sureler)
#   bash zamanla.sh zahir 2,36      (yalnız bu sureler)
# bol.sh sure dosyalarını yeniden ayırınca eski NNN.json'ları siler: bölmeden sonra bu betik yeniden çalıştırılmalı.
K="${1:-zahir}"; L="${2:-}"
HEDEF="${VERI:-/DATA/AppData/kuran-calisma/veri}/ses/$K"
[ -d "$HEDEF" ] || { echo "Klasör yok: $HEDEF"; exit 1; }
[ "$K" = "zahir" ] || echo "Uyarı: metin uzunlukları bizim mealden alınır; $K kaydının metni farklıysa sonuç yaklaşık olur."
docker run --rm --entrypoint bash -e L="$L" -v "$HEDEF":/o linuxserver/ffmpeg -c '
  if [ -n "$L" ]; then LS=$(echo "$L" | tr , " "); else LS=$(ls /o | sed -n "s/^\([0-9][0-9][0-9]\)\.m4a$/\1/p"); fi
  for s in $LS; do f=$(printf "/o/%03d.m4a" $((10#$s))); [ -s "$f" ] || continue; b=${f%.m4a}
    ffmpeg -nostdin -hide_banner -i "$f" -af silencedetect=noise=-35dB:d=0.15 -f null - 2>&1 | grep -o "silence_[se][a-z]*: [0-9.]*" > "$b.sessiz"
    ffmpeg -nostdin -hide_banner -i "$f" -af silencedetect=noise=-30dB:d=0.07 -f null - 2>&1 | grep -o "silence_[se][a-z]*: [0-9.]*" > "$b.sessiz2"
    ffprobe -v quiet -show_entries format=duration -of csv=p=0 "$f" > "$b.sure"; done'
docker exec -i -e K="$K" kuran-calisma python3 - <<'PY'
import os, re, json, sqlite3
import math, bisect
def hizala(w, sessiz, T, B=1.0, cumle=None, C=0.6):
    """w: birim uzunlukları (başlık, besmele, ayetler); sessiz: [(bas, son)]; T: süre.
    Dönüş: her birimin başlangıç zamanı (ilk birim 0) ya da None."""
    K = len(w); S = [(b, e) for b, e in sessiz if 0.05 < b and e < T - 0.05]
    M = len(S)
    if K < 2: return [0.0]
    if M < K - 1: return None
    W = float(sum(w)); rate = T / W
    mid = [(b + e) / 2 for b, e in S]; dur = [e - b for b, e in S]
    ds = sorted(dur, reverse=True); Dref = max(ds[K - 2], 0.05)
    bonus = [B * (1 - min(1.0, d / Dref)) for d in dur]
    INF = float("inf")
    cumle = cumle or [None] * K
    def cc(q, m, j):   # iki kesim arasındaki sessizlik sayısı ~ birimin iç cümle sonu sayısı
        n = cumle[j]
        return 0.0 if n is None else C * abs((m - q - 1) - (n - 1))
    def bc(t, wi):
        if t <= 0: return INF
        x = math.log(t / (rate * wi)); return x * x
    # dp[j][m]: j. kesim (1..K-1) m. sessizlikte; birim j-1 = [kesim j-1, kesim j]
    prev = [bc(mid[m], w[0]) + bonus[m] + cc(-1, m, 0) for m in range(M)]
    arka = [[-1] * M]
    for j in range(2, K):
        cur = [INF] * M; bk = [-1] * M
        lo_f, hi_f = 0.25 * rate * w[j - 1], 4.0 * rate * w[j - 1]
        for m in range(M):
            t = mid[m]
            i0 = bisect.bisect_left(mid, t - hi_f); i1 = bisect.bisect_right(mid, t - lo_f)
            best = INF; bi = -1
            for q in range(i0, min(i1, m)):
                v = prev[q]
                if v == INF: continue
                v += bc(t - mid[q], w[j - 1]) + cc(q, m, j - 1)
                if v < best: best = v; bi = q
            if bi >= 0: cur[m] = best + bonus[m]; bk[m] = bi
        prev = cur; arka.append(bk)
    son = [prev[m] + bc(T - mid[m], w[K - 1]) + cc(m, M, K - 1) if prev[m] < INF else INF for m in range(M)]
    m = min(range(M), key=lambda i: son[i])
    if son[m] == INF: return None
    kes = [m]
    for j in range(K - 2, 0, -1):
        m = arka[j][m]; kes.append(m)
    kes.reverse()
    return [0.0] + [S[i][1] for i in kes], sum(1 for i in kes if dur[i] >= 0.8 * Dref) / len(kes)

KL = os.path.join("/veri/ses", os.environ["K"]); c = sqlite3.connect("/veri/kuran.db")
def metin(s, a):
    r = c.execute("SELECT metin FROM yalin_meal WHERE s=? AND a=? AND metin IS NOT NULL AND metin!=''", (s, a)).fetchone() \
        or c.execute("SELECT metin FROM meal WHERE id='zahir' AND s=? AND a=?", (s, a)).fetchone()
    return re.sub(r"\[\d+\]", "", r[0] if r else "").strip()
def cumle(t):   # seslendirme EPUB'unda her ayet cümle sonuyla biter (epub_yap.py --dipnotsuz gizli nokta ekler)
    n = len(re.findall(r"[.!?…]+[\"”’)]*(?=\s|$)", t))
    return n + (0 if re.search(r"[.!?…][\"”’)]*\s*$", t) else 1)
for f in sorted(os.listdir(KL)):
    m = re.fullmatch(r"(\d{3})\.sessiz", f)
    if not m: continue
    s = int(m.group(1)); b = os.path.join(KL, m.group(1))
    try: T = float(open(b + ".sure").read().strip())
    except Exception: continue
    def oku(yol):
        S, bas = [], None
        try: sat = open(yol).read().splitlines()
        except Exception: return S
        for l in sat:
            k, v = l.split(":"); v = float(v)
            if k.strip() == "silence_start": bas = v
            elif bas is not None: S.append((bas, v)); bas = None
        return S
    S1, S2 = oku(b + ".sessiz"), oku(b + ".sessiz2")
    if s > 114: continue
    ay = [r[0] for r in c.execute("SELECT DISTINCT a FROM meal WHERE id='zahir' AND s=? ORDER BY a", (s,))] \
        or [r[0] for r in c.execute("SELECT a FROM yalin_meal WHERE s=? ORDER BY a", (s,))]
    tm = [metin(s, a) for a in ay]
    w = [15] + ([40] if s not in (1, 9) else []) + [max(8, len(t)) for t in tm]
    cu = [1] + ([1] if s not in (1, 9) else []) + [cumle(t) for t in tm]
    # önce sıkı ölçüt (belirgin duraklamalar); kısa surelerde duraklama azsa daha hassas ölçüt
    S = S1 if len(S1) >= 1.3 * (len(w) - 1) or len(S2) < len(w) - 1 else S2
    r = hizala(w, S, T, B=3.0, cumle=cu, C=0.6)
    for u in (".sessiz", ".sessiz2", ".sure"):
        if os.path.exists(b + u): os.remove(b + u)
    if not r: print(f"{s:03d}: sessizlik yetersiz ({len(S)}), zamanlama yazılmadı"); continue
    bs, q = r; off = len(w) - len(ay)
    json.dump({str(a): round(bs[off + i], 2) for i, a in enumerate(ay)}, open(b + ".json", "w"))
    print(f"{s:03d}: {len(ay)} ayet, {len(S)} sessizlik, uzun duraklama oranı %{round(q * 100)}")
PY
echo "Bitti: $HEDEF/NNN.json"
