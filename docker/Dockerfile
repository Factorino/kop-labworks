# syntax=docker/dockerfile:1

# --- Client container image --------------------------------------------------
#
# Builds the Vite bundle with locked npm dependencies and serves dist/
# with an unprivileged Nginx process on port 8080.
#
# Related files
#   - .node-version selects the Node major used in CI.
#   - package.json and package-lock.json define the build command and dependencies.
#   - ../.dockerignore selects build inputs.
#   - default.conf defines routes and docker-compose.yml binds the port locally.
#   - web-client.yml checks the runtime image and publish.yml publishes it.
#
# Recipes
#   `just build-image`, `just check-image`, `just run-container`.

# --- Stage: build ------------------------------------------------------------
# Keep installation separate from source changes to reuse the npm layer.

FROM node:24.20.0-bookworm-slim@sha256:ba849c60be29959425b8734d57b8b4b7d56f98edd9504c9af091d5281095a71e AS build

WORKDIR /app

COPY package.json package-lock.json ./
RUN --mount=type=cache,target=/root/.npm npm ci

COPY index.html tsconfig.json vite.config.ts ./
COPY src/ src/
RUN npm run build

# --- Stage: runtime ----------------------------------------------------------
# The upstream image supplies the non-root user and writable temp paths.

FROM nginxinc/nginx-unprivileged:1.30-alpine@sha256:f5116ed4606f3eb015dd4a8e28cb9b351476dc0ad4bc6e9f93b19cec130cdf03 AS runtime

COPY docker/default.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist/ /usr/share/nginx/html/

ARG VERSION=local
ARG VCS_REF=unknown

LABEL org.opencontainers.image.title="kop-web-client" \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.revision="${VCS_REF}"

EXPOSE 8080
