FROM node:22-slim AS node-toolchain

ARG NPM_VERSION=11.12.1

RUN npm install --global "npm@${NPM_VERSION}" \
    && test "$(npm --version)" = "${NPM_VERSION}"

FROM node-toolchain AS deps

ENV NEXT_TELEMETRY_DISABLED=1

WORKDIR /app

COPY package.json package-lock.json /app/
COPY apps/web/package.json /app/apps/web/package.json

RUN npm ci --workspace web

FROM deps AS development

WORKDIR /app

COPY apps/web /app/apps/web

EXPOSE 3000

CMD ["npm", "run", "dev", "--workspace", "web", "--", "--turbopack", "--hostname", "0.0.0.0"]

FROM development AS test

CMD ["npm", "run", "test", "--workspace", "web"]

FROM node-toolchain AS builder

ENV NEXT_TELEMETRY_DISABLED=1
ARG API_INTERNAL_BASE_URL=http://api:8000
ARG NEXT_PUBLIC_API_BASE_URL
ENV API_INTERNAL_BASE_URL=${API_INTERNAL_BASE_URL}
ENV NEXT_PUBLIC_API_BASE_URL=${NEXT_PUBLIC_API_BASE_URL}

WORKDIR /app

COPY --from=deps /app/node_modules /app/node_modules
COPY package.json package-lock.json /app/
COPY apps/web /app/apps/web

RUN npm run build --workspace web

FROM node-toolchain AS production

ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1
ARG API_INTERNAL_BASE_URL=http://api:8000
ARG NEXT_PUBLIC_API_BASE_URL
ENV API_INTERNAL_BASE_URL=${API_INTERNAL_BASE_URL}
ENV NEXT_PUBLIC_API_BASE_URL=${NEXT_PUBLIC_API_BASE_URL}

WORKDIR /app

COPY --from=builder /app/package.json /app/package-lock.json /app/
COPY --from=builder /app/node_modules /app/node_modules
COPY --from=builder /app/apps/web/package.json /app/apps/web/package.json
COPY --from=builder /app/apps/web/.next /app/apps/web/.next
COPY --from=builder /app/apps/web/public /app/apps/web/public
COPY --from=builder /app/apps/web/next.config.ts /app/apps/web/next.config.ts

RUN chown -R node:node /app/apps/web

EXPOSE 3000

USER node

CMD ["npm", "run", "start", "--workspace", "web", "--", "--hostname", "0.0.0.0"]
