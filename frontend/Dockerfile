FROM node:20-alpine AS builder
ENV NODE_TLS_REJECT_UNAUTHORIZED=0
WORKDIR /app
RUN mkdir -p public
COPY package.json .
RUN npm config set strict-ssl false && \
    npm install
COPY . .
RUN npm run build

FROM node:20-alpine
WORKDIR /app
ENV NODE_ENV=production
COPY --from=builder /app/.next/standalone ./
COPY --from=builder /app/.next/static ./.next/static
COPY --from=builder /app/public ./public
EXPOSE 3000
CMD ["node", "server.js"]
