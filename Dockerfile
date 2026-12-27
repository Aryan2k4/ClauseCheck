FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 CC_DATA=/data CC_MODELS=/models CC_HOST=0.0.0.0 CC_PORT=8000 OMP_THREAD_LIMIT=1 OPENBLAS_NUM_THREADS=1
WORKDIR /app
RUN apt-get -o Acquire::Retries=4 update && apt-get install -y --no-install-recommends tesseract-ocr-eng tesseract-ocr && rm -rf /var/lib/apt/lists/*
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir --retries 7 --timeout 120 -r requirements.txt
COPY models.lock.json fetch_models.py ./
RUN python fetch_models.py && mkdir -p /data && chown 10001 /data
COPY . .
USER 10001
EXPOSE 8000
CMD ["python","run_local.py"]
