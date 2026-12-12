FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/* \
 && pip install --no-cache-dir faster-whisper
WORKDIR /is
COPY seslendir.py zamanla_w.py ton.py hizala.py dogrula.py /is/
ENV HF_HOME=/veri/ses/hf-onbellek PYTHONUNBUFFERED=1
ENTRYPOINT ["python", "/is/seslendir.py"]
