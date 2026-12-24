FROM python:3.12-slim
WORKDIR /app
COPY requirements-service.txt .
RUN pip install --no-cache-dir -r requirements-service.txt
COPY curbcut ./curbcut
RUN useradd --system --uid 10001 curbcut && mkdir -p /app/var && chown curbcut /app/var
USER curbcut
ENV CURBCUT_SERVICE=1 CURBCUT_DB=/app/var/service.db PYTHONDONTWRITEBYTECODE=1
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/readyz', timeout=4)"]
# one process: the worker thread and the audit chain expect a single writer
CMD ["uvicorn", "curbcut.api:app", "--host", "0.0.0.0", "--port", "8000", "--timeout-graceful-shutdown", "30"]
