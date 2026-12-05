ARG PYTHON_VERSION=3.11

FROM python:${PYTHON_VERSION}-slim
# Patch inherited Debian libraries until the slim base includes the security updates.
RUN apt-get update --error-on=any && \
    apt-get install -y --no-install-recommends --only-upgrade \
        libssl3t64 libzstd1 openssl openssl-provider-legacy && \
    rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements-runtime.txt pyproject.toml README.md LICENSE ./
COPY gabriel ./gabriel
COPY viewer ./viewer
RUN pip install --no-cache-dir --upgrade "setuptools>=82.0.1" "wheel>=0.46.3" && \
    pip install --no-cache-dir -r requirements-runtime.txt . && \
    (pip uninstall -y wheel || true) && \
    useradd -m appuser
USER appuser
ENV GABRIEL_VIEWER_DIR=/app/viewer
ENV PYTHONUNBUFFERED=1
CMD ["python"]
