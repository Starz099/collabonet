FROM python:3.12-slim
RUN apt-get update \
 && apt-get install -y --no-install-recommends clamav clamav-freshclam file ca-certificates \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
RUN pip install --no-cache-dir "psycopg[binary]>=3.3" "boto3>=1.35,<2" "fastapi>=0.166" "python-dotenv>=1.2" "PyJWT[crypto]>=2.10,<3"
COPY apps/api/ /app/
COPY infra/local/scanner-entrypoint.sh /entrypoint.sh
RUN sed -i 's/\r$//' /entrypoint.sh && chmod +x /entrypoint.sh
ENTRYPOINT ["/entrypoint.sh"]
