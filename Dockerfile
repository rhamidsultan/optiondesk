# syntax=docker/dockerfile:1
# One image per version (PBI S0-05, #19): built once by .github/workflows/release.yml, run unchanged in test,
# staging and live. The broker SDK is not installed here; it arrives with the v1.0 broker adapter, live only.
FROM python:3.12-slim AS build
WORKDIR /src
COPY pyproject.toml ./
COPY src ./src
RUN pip install --no-cache-dir build==1.2.2 && python -m build --wheel --outdir /dist

FROM python:3.12-slim
ARG OD_VERSION=0.0.0-dev
ARG OD_COMMIT=unknown
ENV OD_VERSION=${OD_VERSION} OD_COMMIT=${OD_COMMIT} PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
LABEL org.opencontainers.image.source="https://github.com/rhamidsultan/optiondesk" \
      org.opencontainers.image.version="${OD_VERSION}" \
      org.opencontainers.image.revision="${OD_COMMIT}"
COPY --from=build /dist/*.whl /tmp/
RUN pip install --no-cache-dir /tmp/*.whl && rm -f /tmp/*.whl \
 && useradd --system --uid 10001 --no-create-home --shell /usr/sbin/nologin optiondesk
USER 10001
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --retries=3 \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)"]
CMD ["uvicorn", "optiondesk.web.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
