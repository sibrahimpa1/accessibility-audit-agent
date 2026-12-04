FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir "fastapi<0.130" "uvicorn<0.40"
COPY curbcut ./curbcut
ENV CURBCUT_SERVICE=1 CURBCUT_DB=/app/var/service.db
RUN mkdir -p /app/var
EXPOSE 8000
CMD ["uvicorn", "curbcut.api:app", "--host", "0.0.0.0", "--port", "8000"]
