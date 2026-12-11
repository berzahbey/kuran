"""Türkçe meal için ses motoru denemesi: aynı ayetleri her motorla seslendirir.
Kullanım (konteyner içinde): python dene.py <motor> <meal.json> <çıktı klasörü>
Çıktı: <çıktı>/<motor-ses>.wav  (ayetler arasında kısa sessizlik)"""
import json, os, re, sys, wave, struct

ORNEK = [(1, a) for a in range(1, 8)] + [(67, a) for a in range(1, 5)] + [(68, 4)]
SESSIZLIK = 0.7  # ayetler arası saniye

def metinler(meal_yolu):
    d = json.load(open(meal_yolu, encoding="utf-8"))["ayetler"]
    sonuc = []
    for s, a in ORNEK:
        t = d[str(s)][str(a)]["metin"]
        t = re.sub(r"\[\d+\]", "", t).replace("’", "'").replace("‘", "'").strip()
        sonuc.append(t)
    return sonuc

def wav_yaz(yol, parcalar, sr):
    """parcalar: int16 bayt dizileri listesi"""
    bos = b"\x00\x00" * int(sr * SESSIZLIK)
    with wave.open(yol, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        for i, p in enumerate(parcalar):
            if i: w.writeframes(bos)
            w.writeframes(p)

def f32_int16(x):
    import numpy as np
    x = np.clip(np.asarray(x, dtype="float32").reshape(-1), -1, 1)
    return (x * 32767).astype("<i2").tobytes()

def piper(metin, cikti):
    import urllib.request
    from piper import PiperVoice
    HF = "https://huggingface.co/rhasspy/piper-voices/resolve/main/tr/tr_TR"
    for ad in ("dfki",):   # fahrettin ve fettah piper-voices deposundan kaldırıldı
        m = f"/tmp/tr_TR-{ad}-medium.onnx"
        for uz in ("", ".json"):
            if not os.path.exists(m + uz): urllib.request.urlretrieve(f"{HF}/{ad}/medium/tr_TR-{ad}-medium.onnx{uz}", m + uz)
        v = PiperVoice.load(m)
        parcalar, sr = [], v.config.sample_rate
        for t in metin:
            g = f"/tmp/p.wav"
            with wave.open(g, "wb") as w: v.synthesize_wav(t, w)
            with wave.open(g) as w: parcalar.append(w.readframes(w.getnframes()))
        wav_yaz(f"{cikti}/piper-{ad}.wav", parcalar, sr); print("tamam: piper", ad, flush=True)

def mms(metin, cikti):
    import torch
    from transformers import VitsModel, AutoTokenizer
    tok = AutoTokenizer.from_pretrained("facebook/mms-tts-tur"); mod = VitsModel.from_pretrained("facebook/mms-tts-tur")
    parcalar = []
    for t in metin:
        with torch.no_grad(): y = mod(**tok(t, return_tensors="pt")).waveform
        parcalar.append(f32_int16(y.numpy()))
    wav_yaz(f"{cikti}/mms.wav", parcalar, mod.config.sampling_rate); print("tamam: mms", flush=True)

def xtts(metin, cikti):
    from TTS.api import TTS
    tts = TTS("tts_models/multilingual/multi-dataset/xtts_v2")
    sr = tts.synthesizer.output_sample_rate
    ref = REF   # varsa bu sesin kopyasıyla da okur
    sesler = [("damien", {"speaker": "Damien Black"})]   # yalnız erkek sesi
    if os.path.exists(ref): sesler.insert(0, ("referans", {"speaker_wav": ref}))
    for ad, k in sesler:
        try:
            parcalar = [f32_int16(tts.tts(text=t, language="tr", **k)) for t in metin]
            wav_yaz(f"{cikti}/xtts-{ad}.wav", parcalar, sr); print("tamam: xtts", ad, flush=True)
        except Exception as e: print("xtts", ad, "olmadı:", e, flush=True)

def freya(metin, cikti):
    sys.path.insert(0, "/tmp/FreyaTTS")
    from freyatts import FreyaTTS
    tts = FreyaTTS.from_pretrained("freyavoice/freya-tts", device="cpu")
    parcalar = [f32_int16(tts.synthesize(t)) for t in metin]
    wav_yaz(f"{cikti}/freya.wav", parcalar, 48000); print("tamam: freya", flush=True)

def edge(metin, cikti):
    import asyncio, edge_tts, subprocess
    async def bir(ses):
        mp3 = f"{cikti}/edge-{ses.split('-')[2].replace('Neural','').lower()}.mp3"
        await edge_tts.Communicate("\n\n".join(metin), ses, rate="-5%").save(mp3)
        print("tamam: edge", ses, flush=True)
    for s in ("tr-TR-AhmetNeural",): asyncio.run(bir(s))   # yalnız erkek sesi

REF = "/is/referans.wav"   # 6-15 sn temiz, tek konuşmacılı ERKEK sesi (Türkçe okuma)

def _ref_gerek(ad):
    if not os.path.exists(REF):
        print(f"{ad}: referans.wav yok — bu motor ses kopyalayarak çalışır, atlandı", flush=True); return False
    return True

def chatterbox(metin, cikti):
    """Resemble AI Chatterbox Multilingual (MIT), referans sesi kopyalar."""
    if not _ref_gerek("chatterbox"): return
    from chatterbox.mtl_tts import ChatterboxMultilingualTTS
    m = ChatterboxMultilingualTTS.from_pretrained(device="cpu")
    parcalar = [f32_int16(m.generate(t, language_id="tr", audio_prompt_path=REF, exaggeration=0.4, cfg_weight=0.5).numpy()) for t in metin]
    wav_yaz(f"{cikti}/chatterbox.wav", parcalar, m.sr); print("tamam: chatterbox", flush=True)

def pocket(metin, cikti):
    """Kyutai Pocket TTS'in Türkçe sesli kitap verisiyle eğitilmiş sürümü (CC BY 4.0), referans sesi kopyalar."""
    if not _ref_gerek("pocket"): return
    from pocket_tts import TTSModel
    m = TTSModel.load_model("kaanhgunay/pocket-tts-tr")
    ses = m.get_state_for_audio_prompt(REF)
    parcalar = [f32_int16(m.generate_audio(ses, t).numpy()) for t in metin]
    wav_yaz(f"{cikti}/pocket.wav", parcalar, m.sample_rate); print("tamam: pocket", flush=True)

if __name__ == "__main__":
    motor, meal, cikti = sys.argv[1:4]
    os.makedirs(cikti, exist_ok=True)
    globals()[motor](metinler(meal), cikti)
