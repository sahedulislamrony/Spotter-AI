FROM node:24-bookworm-slim AS dev
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . .
CMD ["npm","run","dev","--","--host","0.0.0.0"]

FROM dev AS build
RUN npm run build
