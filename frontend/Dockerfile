FROM node:24-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM node:24-alpine
WORKDIR /app
ENV NODE_ENV=production
# The server has no runtime dependencies.
COPY package.json ./
COPY server ./server
COPY --from=build /app/dist ./dist
USER node
CMD ["node", "server/index.js"]
