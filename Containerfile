# docker.io/library/node:22.16.0-bookworm-slim
FROM docker.io/library/node@sha256:048ed02c5fd52e86fda6fbd2f6a76cf0d4492fd6c6fee9e2c463ed5108da0e34 AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/engine.mjs web/build.mjs ./
RUN npm run build

# docker.io/library/python:3.12.12-slim-bookworm
FROM docker.io/library/python@sha256:593bd06efe90efa80dc4eee3948be7c0fde4134606dd40d8dd8dbcade98e669c
# ghcr.io/astral-sh/uv:0.13.10
COPY --from=ghcr.io/astral-sh/uv@sha256:a3ea1357342c1a4bf9a0c53a3deb1b55379aefa037338d8113d5771efa01774f /uv /usr/local/bin/uv
COPY --from=web /generated/shape-engine.js /usr/local/share/keyboard/shape-engine.js
COPY requirements.txt /tmp/requirements.txt
RUN uv pip install --system --no-cache --no-deps --require-hashes --only-binary :all: -r /tmp/requirements.txt
ENV PYTHONDONTWRITEBYTECODE=1 KEYBOARD_3D_BUNDLE=/usr/local/share/keyboard/shape-engine.js
WORKDIR /work
