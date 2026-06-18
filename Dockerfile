FROM python:3.12-slim

WORKDIR /app

# System deps for lxml
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential libxml2-dev libxslt1-dev \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY src ./src
COPY config.example.yaml ./
RUN pip install --no-cache-dir -e .

# Mount your config.yaml + data volume at runtime.
VOLUME ["/app/data"]
ENV CW_DB_PATH=/app/data/whisperer.db

ENTRYPOINT ["whisperer"]
CMD ["run"]
