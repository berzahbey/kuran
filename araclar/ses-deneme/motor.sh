#!/bin/bash
# Tek motoru kendi konteynerinde kurar ve çalıştırır (calistir.sh çağırır).
set -e
M="$1"; cd /is
pip -q install --root-user-action=ignore numpy
case "$M" in
  piper) pip -q install --root-user-action=ignore piper-tts ;;
  mms)   pip -q install --root-user-action=ignore torch --index-url https://download.pytorch.org/whl/cpu
         pip -q install --root-user-action=ignore "transformers<5" ;;
  xtts)  pip -q install --root-user-action=ignore "torch==2.8.*" "torchaudio==2.8.*" --index-url https://download.pytorch.org/whl/cpu
         pip -q install --root-user-action=ignore coqui-tts; export COQUI_TOS_AGREED=1 ;;   # XTTS lisansı: yalnız ticari olmayan kullanım
  freya) apt-get -qq update && apt-get -qq install -y git >/dev/null
         git clone -q --depth 1 https://github.com/freyavoiceai/FreyaTTS /tmp/FreyaTTS
         pip -q install --root-user-action=ignore torch torchaudio --index-url https://download.pytorch.org/whl/cpu
         pip -q install --root-user-action=ignore -r /tmp/FreyaTTS/requirements.txt ;;
  edge)  pip -q install --root-user-action=ignore edge-tts ;;
  chatterbox) pip -q install --root-user-action=ignore torch torchaudio --index-url https://download.pytorch.org/whl/cpu
         pip -q install --root-user-action=ignore chatterbox-tts ;;
  pocket) pip -q install --root-user-action=ignore torch --index-url https://download.pytorch.org/whl/cpu
         pip -q install --root-user-action=ignore pocket-tts scipy ;;
esac
python dene.py "$M" /is/meal.json "$CIKTI"
