# Single-page app (React/Vue/Angular/Vite) built to static files and served by
# unprivileged nginx on 8080. Copy nginx-spa.conf next to this Dockerfile.
# Build-time variables (e.g. VITE_*) are baked into the bundle: never put secrets there.
ARG NODE_VERSION=__NODE_VERSION__

FROM node:${NODE_VERSION}-alpine AS build
WORKDIR /app
COPY package.json __LOCKFILE__ ./
RUN npm ci --ignore-scripts
COPY . .
RUN __BUILD_CMD__

FROM nginxinc/nginx-unprivileged:__NGINX_VERSION__-alpine AS runtime
COPY nginx-spa.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/__BUILD_OUTPUT_DIR__ /usr/share/nginx/html
USER 101
EXPOSE 8080
