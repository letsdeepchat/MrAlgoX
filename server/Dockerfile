FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:0.11.32 /uv /usr/local/bin/uv
WORKDIR /app/server
COPY server/pyproject.toml server/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY server/mralgox ./mralgox
COPY rules /app/rules
COPY research/registry /app/research/registry
RUN uv sync --frozen --no-dev --no-editable
# The package reads /app/rules, so run it from the source tree.
ENV PYTHONPATH=/app/server MRALGOX_DATA_DIR=/data
RUN useradd --uid 10001 mralgox && mkdir /data && chown mralgox /data
USER mralgox
VOLUME /data
# Not `uv run`: it needs a writable cache, and this container runs read-only.
ENTRYPOINT ["/app/server/.venv/bin/python", "-m", "mralgox.cli"]
CMD ["shadow"]
