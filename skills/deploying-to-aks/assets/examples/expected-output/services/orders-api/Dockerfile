# Build context: repo root (orders-api depends on file:../../libs/common).
ARG NODE_VERSION=20

FROM node:${NODE_VERSION}-alpine AS deps
WORKDIR /repo
COPY libs/common ./libs/common
COPY services/orders-api/package.json services/orders-api/package-lock.json ./services/orders-api/
WORKDIR /repo/services/orders-api
RUN npm ci --omit=dev --ignore-scripts --install-links

FROM node:${NODE_VERSION}-alpine AS runtime
ENV NODE_ENV=production
WORKDIR /app
RUN addgroup -S -g 10001 app && adduser -S -u 10001 -G app app
COPY --from=deps --chown=10001:10001 /repo/services/orders-api/node_modules ./node_modules
COPY --chown=10001:10001 services/orders-api/package.json ./
COPY --chown=10001:10001 services/orders-api/src ./src
USER 10001
EXPOSE 3000
CMD ["node", "src/server.js"]
