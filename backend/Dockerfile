FROM python:3.12-slim AS builder

WORKDIR /build

COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

FROM python:3.12-slim

RUN groupadd --gid 1000 appuser && \
    useradd --uid 1000 --gid appuser --shell /bin/sh appuser

COPY --from=builder /install /usr/local

COPY . /backend/

RUN mkdir -p /data/exports && \
    chown -R appuser:appuser /backend /data/exports

USER appuser

WORKDIR /backend

ENV PYTHONPATH=/

EXPOSE 8000

CMD ["uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000"]
