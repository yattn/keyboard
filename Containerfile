FROM docker.io/library/node:22.16.0-bookworm-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/engine.mjs web/build.mjs ./
RUN npm run build

FROM docker.io/library/python:3.12.12-slim-bookworm
COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /usr/local/bin/uv
COPY --from=web /generated/shape-engine.js /usr/local/share/keyboard/shape-engine.js
COPY requirements.txt /tmp/requirements.txt
RUN uv pip install --system --no-cache --no-deps --only-binary :all: -r /tmp/requirements.txt
ENV PYTHONDONTWRITEBYTECODE=1 KEYBOARD_3D_BUNDLE=/usr/local/share/keyboard/shape-engine.js
WORKDIR /work
