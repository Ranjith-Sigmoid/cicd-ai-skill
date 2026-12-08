FROM node:latest
WORKDIR /app
COPY . .
RUN npm install
ENV API_TOKEN=changeme
CMD ["node", "dist/index.js"]
