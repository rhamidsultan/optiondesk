# syntax=docker/dockerfile:1
# One image per version (PBI S0-05, #19): built once by .github/workflows/release.yml, run unchanged in test,
# staging and live. The broker SDK is not installed here; it arrives with the v1.0 broker adapter, live only.
FROM python:3.12-slim AS build
ARG OD_VERSION=0.0.0-dev
ARG OD_COMMIT=unknown
WORKDIR /src
COPY pyproject.toml ./
COPY src ./src
# The version and commit go into the package itself; /version never reads them from the environment.
RUN python - <<'EOF'
import os, re, pathlib
v, c = os.environ["OD_VERSION"], os.environ["OD_COMMIT"]
assert re.fullmatch(r"\d+\.\d+\.\d+(-(rc\.[1-9]\d*|ci|dev))?", v), f"bad OD_VERSION {v!r}"
assert re.fullmatch(r"[0-9a-f]{40}|unknown", c), f"bad OD_COMMIT {c!r}"
pathlib.Path("src/optiondesk/_build.py").write_text(f"VERSION = {v!r}\nCOMMIT = {c!r}\n")
EOF
RUN pip install --no-cache-dir build==1.2.2 && python -m build --wheel --outdir /dist

FROM python:3.12-slim
ARG OD_VERSION=0.0.0-dev
ARG OD_COMMIT=unknown
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
LABEL org.opencontainers.image.source="https://github.com/rhamidsultan/optiondesk" \
      org.opencontainers.image.version="${OD_VERSION}" \
      org.opencontainers.image.revision="${OD_COMMIT}" \
      optiondesk.parts="app backtest paper alerts"
# optiondesk.parts: the containers of this version. deploy.sh reads it; a version without it (up to 0.1.0-rc.6) is one.
COPY --from=build /dist/*.whl /tmp/
RUN pip install --no-cache-dir /tmp/*.whl && rm -f /tmp/*.whl \
 && useradd --system --uid 10001 --no-create-home --shell /usr/sbin/nologin optiondesk \
 && install -d -o root -g root -m 0755 /etc/optiondesk \
 && install -d -o optiondesk -m 0700 /live && install -d -o optiondesk -m 0755 /prices
# Servers mount their root-owned env file at /etc/optiondesk (S0-06), a volume for today's prices at /live (P-01)
# and the stored prices at /prices.
USER 10001
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --retries=3 \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)"]
CMD ["uvicorn", "optiondesk.web.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
