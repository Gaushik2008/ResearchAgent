# Web Dockerfile
FROM node:22-alpine

WORKDIR /app

# Install dependencies
COPY apps/web/package*.json ./
RUN npm ci

# Copy application code
COPY apps/web/ ./
COPY packages/contracts ./packages/contracts

# Build for production (comment out for dev)
# RUN npm run build

EXPOSE 3000

CMD ["npm", "run", "dev"]