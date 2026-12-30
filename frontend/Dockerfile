# The website: built once, then served by nginx, which also forwards the API and Twilio's
# webhooks to the backend (see nginx.conf). Every VITE_ value is public: it is built into the
# page, so never pass a secret here.
FROM node:24-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
# The container talks to the real backend. Other VITE_ values come from frontend/.env, if any.
ARG VITE_BACKEND=live
ENV VITE_BACKEND=${VITE_BACKEND}
RUN npm run build

# Runs as an unprivileged user and listens on 8080.
FROM nginxinc/nginx-unprivileged:stable-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 8080
HEALTHCHECK --interval=10s --timeout=3s --retries=3 CMD wget -q --spider http://127.0.0.1:8080/ || exit 1
