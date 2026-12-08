FROM node:latest
WORKDIR /app
COPY . .
RUN npm install
ENV API_TOKEN=abc123
CMD ["node", "index.js"]
