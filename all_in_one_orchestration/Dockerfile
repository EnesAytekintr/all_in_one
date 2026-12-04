FROM python:3.12-slim

WORKDIR /app/all_in_one_orchestration

RUN apt-get update && apt-get install -y --no-install-recommends \
    git \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

RUN mkdir -p /app/dagster_home
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 3000

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:3000/server_info', timeout=3)" || exit 1

CMD ["sh", "-c", "mkdir -p /app/dagster_home && cd /app/all_in_one_dbt/hf_models && if [ -f profiles.yml ]; then [ -d dbt_packages ] || dbt deps --profiles-dir .; dbt parse --profiles-dir .; fi && cd /app/all_in_one_orchestration && dagster dev -h 0.0.0.0 -p 3000"]
