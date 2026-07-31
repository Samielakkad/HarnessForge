FROM python:3.12-slim@sha256:57cd7c3a7a273101a6485ba99423ee568157882804b1124b4dd04266317710de

WORKDIR /app
COPY pyproject.toml README.md ./
COPY apps/api apps/api
COPY packages packages
RUN pip install --no-cache-dir .

RUN groupadd --gid 10001 harnessforge \
    && useradd --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin harnessforge \
    && mkdir -p /data/artifacts /data/workspaces \
    && chown -R 10001:10001 /data
USER 10001:10001
ENV HARNESSFORGE_DATABASE_URL=sqlite:////data/harnessforge.db \
    HARNESSFORGE_ARTIFACT_ROOT=/data/artifacts \
    HARNESSFORGE_WORKSPACE_ROOT=/data/workspaces \
    HARNESSFORGE_PROJECT_ROOT=/app
EXPOSE 8000
CMD ["uvicorn", "harnessforge_api.main:app", "--host", "0.0.0.0", "--port", "8000"]
