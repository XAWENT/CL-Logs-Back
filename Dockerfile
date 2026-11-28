FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 CL_LOGS_DATA_DIR=/data
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --system --uid 10001 --home-dir /nonexistent clogs && mkdir -p /data && chown clogs:clogs /data
COPY --chown=clogs:clogs . .
USER clogs
VOLUME ["/data"]
EXPOSE 8042
CMD ["gunicorn", "--workers", "2", "--threads", "4", "--timeout", "30", "--bind", "0.0.0.0:8042", "app:app"]
