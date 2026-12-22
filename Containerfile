# Canopy for a team. Runs as any user, with a read-only root and no privileges. Everything it keeps is in /data.
# Build it with: podman build -t canopy .      How to run it: docs/shared.md
ARG NODE_IMAGE=docker.io/library/node:22-bookworm-slim
ARG PYTHON_IMAGE=docker.io/library/python:3.12-slim-bookworm

FROM ${NODE_IMAGE} AS page
WORKDIR /src/web
COPY web/ ./
RUN npx -y pnpm@12.15.0 install --frozen-lockfile && npx -y pnpm@12.15.0 run build

FROM ${PYTHON_IMAGE} AS base
RUN apt-get update && apt-get install -y --no-install-recommends git openssh-client && rm -rf /var/lib/apt/lists/*

FROM base AS made
COPY --from=page /usr/local /usr/local/node
ENV PATH=/usr/local/bin:/usr/bin:/bin:/usr/local/node/bin UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
RUN pip install --no-cache-dir uv==0.12.4
WORKDIR /src
COPY pyproject.toml uv.lock README.md LICENSE NOTICE THIRD_PARTY_LICENSES.txt ./
COPY src/ src/
COPY --from=page /src/src/canopy/web/ src/canopy/web/
RUN UV_PROJECT_ENVIRONMENT=/opt/canopy uv sync --frozen --no-dev --no-editable --extra shared
# The code parser, in the one version Canopy knows.
RUN CANOPY_HOME=/opt/parser /opt/canopy/bin/canopy doctor

FROM base
COPY --from=page /usr/local/bin/node /usr/local/bin/node
COPY --from=made /opt/canopy /opt/canopy
COPY --from=made /opt/parser/codegraph/node_modules /opt/parser/node_modules
RUN mkdir -m 0770 /data
ENV PATH=/opt/canopy/bin:/usr/local/bin:/usr/bin:/bin \
    CANOPY_HOME=/data \
    CANOPY_CODEGRAPH=/opt/parser/node_modules/.bin/codegraph \
    HOME=/tmp \
    PYTHONDONTWRITEBYTECODE=1
VOLUME /data
EXPOSE 7117
USER 10001:0
CMD ["canopy", "serve", "--shared"]
