FROM node:22-bookworm-slim
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1
COPY package.json package-lock.json ./
COPY apps/web/ apps/web/
COPY packages/contracts/ packages/contracts/
RUN npm ci
ARG NEXT_PUBLIC_API_URL=http://localhost:8000
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL
RUN npm run build:web && chown -R node:node apps/web/.next
ENV NODE_ENV=production
USER node
EXPOSE 3000
CMD ["npm","run","start","--workspace=apps/web","--","-H","0.0.0.0"]
