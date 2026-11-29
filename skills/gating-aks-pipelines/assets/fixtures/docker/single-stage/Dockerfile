FROM node:20.17-alpine
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci && npm run build
USER 10001
CMD ["node", "dist/server.js"]
