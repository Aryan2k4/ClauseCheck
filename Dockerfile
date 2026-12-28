FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 CC_DATA=/data CC_MODELS=/models CC_HOST=0.0.0.0 CC_PORT=8000 OMP_THREAD_LIMIT=1 OPENBLAS_NUM_THREADS=1
WORKDIR /app
RUN apt-get -o Acquire::Retries=4 update && apt-get install -y --no-install-recommends tesseract-ocr-eng tesseract-ocr && rm -rf /var/lib/apt/lists/*
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir --retries 7 --timeout 120 -r requirements.txt
COPY models.lock.json fetch_models.py ./
RUN mkdir -p /data /models && chown 10001 /data && python -u fetch_models.py
# Keep the runtime image limited to the portal, migration files and public demo reports.
COPY run_local.py seed_demo.py policies.py alembic.ini ./
COPY clausecheck/ ./clausecheck/
COPY migrations/ ./migrations/
COPY reports/ ./reports/
COPY deploy/probe.py ./deploy/
COPY web/index.html web/theme.js web/app.js web/style.css web/mark.svg web/dm-sans.woff2 web/DM-Sans-LICENSE.txt ./web/
RUN test -s run_local.py && test -s web/app.js && test -s web/index.html && test -s migrations/env.py && test -s deploy/probe.py \
    && python -c "from clausecheck.api import app; from clausecheck.models import load_models; load_models()"
USER 10001
EXPOSE 8000
CMD ["python","run_local.py"]
