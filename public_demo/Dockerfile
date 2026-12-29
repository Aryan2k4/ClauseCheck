FROM python:3.13-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 CC_MODELS=/models CC_THREADS=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false MALLOC_ARENA_MAX=2
COPY requirements.txt .
RUN python -m pip install --no-cache-dir --retries 6 --timeout 120 -r requirements.txt
COPY models.lock.json fetch_models.py ./
RUN python -c "from fetch_models import LOCK,install; [install(name) for name in LOCK if name != 'flan-t5-small']"
COPY policies.py catalog.py ./
COPY clausecheck/ ./clausecheck/
COPY web/mark.svg web/dm-sans.woff2 web/newsreader.woff2 web/subjects.svg web/DM-Sans-LICENSE.txt web/Newsreader-LICENSE.txt ./web/
COPY public_demo/ ./public_demo/
USER 10001
EXPOSE 10000
CMD ["sh","-c","exec python -m uvicorn public_demo.app:app --host 0.0.0.0 --port ${PORT:-10000} --no-access-log --limit-concurrency 32"]
