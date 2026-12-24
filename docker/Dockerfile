ARG PYTHON_VERSION=3.11

FROM python:${PYTHON_VERSION}-slim
# Patch only the inherited Debian libraries. Bookworm slim uses libssl3;
# Trixie slim uses libssl3t64 and splits out the legacy OpenSSL provider.
# Keep the installed libc tools and their matching runtime updated together.
RUN set -eu; \
    if [ "$(dpkg-query -W -f='${db:Status-Status}' libssl3t64 2>/dev/null)" = installed ]; then \
        set -- libssl3t64 libzstd1 openssl openssl-provider-legacy; \
    else \
        set -- libssl3 libzstd1 openssl; \
    fi; \
    set -- "$@" libc-bin libc6; \
    for package in "$@"; do \
        test "$(dpkg-query -W -f='${db:Status-Status}' "$package")" = installed; \
    done; \
    apt-get update --error-on=any; \
    apt-get install -y --no-install-recommends --only-upgrade "$@"; \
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
