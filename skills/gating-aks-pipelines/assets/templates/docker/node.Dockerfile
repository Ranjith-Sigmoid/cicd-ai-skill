# Node.js backend service.
# Fill every __PLACEHOLDER__ from the inventory (package.json scripts/engines,
# lockfile, detected port). Delete the build stage if the service has no build script.
ARG NODE_VERSION=__NODE_VERSION__

FROM node:${NODE_VERSION}-alpine AS deps
WORKDIR /app
COPY package.json __LOCKFILE__ ./
RUN npm ci --omit=dev --ignore-scripts

FROM node:${NODE_VERSION}-alpine AS build
WORKDIR /app
COPY package.json __LOCKFILE__ ./
RUN npm ci --ignore-scripts
COPY . .
RUN __BUILD_CMD__

FROM node:${NODE_VERSION}-alpine AS runtime
ENV NODE_ENV=production
WORKDIR /app
RUN addgroup -S -g 10001 app && adduser -S -u 10001 -G app app
COPY --from=deps --chown=10001:10001 /app/node_modules ./node_modules
COPY --from=build --chown=10001:10001 /app/__BUILD_OUTPUT_DIR__ ./__BUILD_OUTPUT_DIR__
COPY --chown=10001:10001 package.json ./
USER 10001
EXPOSE __PORT__
CMD ["node", "__ENTRY_FILE__"]
