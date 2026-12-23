FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
# Unit tests testam o codigo, nao os dados: ja rodaram no CI
ENV DBT_ENGINE_EXCLUDE_RESOURCE_TYPES=unit_test
ENV DBT_PROFILES_DIR=/app
ENTRYPOINT ["dbt"]
CMD ["--version"]
