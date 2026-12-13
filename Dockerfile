FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

# Dependencies first, so code changes do not invalidate this layer.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Filled in by CI from the git tag (e.g. 2.1.0) or "edge" for builds from main.
ARG MMBC_VERSION=dev
ENV MMBC_VERSION=${MMBC_VERSION}

CMD ["python", "mmbc.py"]
