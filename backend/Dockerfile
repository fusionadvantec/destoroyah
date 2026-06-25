FROM node:20-alpine
ENV NODE_TLS_REJECT_UNAUTHORIZED=0
WORKDIR /app
COPY package.json .
RUN npm config set strict-ssl false && \
    npm install
COPY src ./src
CMD ["node", "src/index.js"]
