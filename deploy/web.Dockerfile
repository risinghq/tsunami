FROM oven/bun:1.4.5

WORKDIR /app

COPY package.json bun.lock ./
COPY apps/web/package.json apps/web/package.json
COPY libs/api-client/package.json libs/api-client/package.json
COPY libs/mail/package.json libs/mail/package.json
RUN bun install --frozen-lockfile

COPY libs ./libs
COPY apps/web ./apps/web
RUN bun --filter web build

WORKDIR /app/apps/web
ENV HOST=0.0.0.0 \
    PORT=3000
EXPOSE 3000

CMD ["bun", "./build/index.js"]
