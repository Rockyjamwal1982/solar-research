FROM node:22-bookworm-slim AS build
WORKDIR /srv
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
ENV API_INTERNAL_URL=http://api:8000 NEXT_TELEMETRY_DISABLED=1
RUN npm run build
FROM node:22-bookworm-slim
WORKDIR /srv
ENV NODE_ENV=production PORT=3000 HOSTNAME=0.0.0.0
COPY --from=build --chown=node /srv/.next/standalone ./
COPY --from=build --chown=node /srv/.next/static ./.next/static
COPY --from=build --chown=node /srv/public ./public
USER node
EXPOSE 3000
CMD ["node","server.js"]
