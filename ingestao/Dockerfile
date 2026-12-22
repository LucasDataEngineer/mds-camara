FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 RUNTIME__DLTHUB_TELEMETRY=false
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY camara.py .
ENTRYPOINT ["python", "camara.py"]
CMD ["--verificar"]
