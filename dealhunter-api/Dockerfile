FROM node:20-slim AS frontend-build

WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
ENV VITE_BACKEND_URL=https://hk1-2627-int3505e-1-group-6.onrender.com
RUN npm run build

FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    DEALHUNTER_SEMANTIC_BACKEND=tfidf

WORKDIR /app

COPY requirements.txt ./requirements.txt
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

COPY . .
COPY --from=frontend-build /build/frontend/dist ./frontend/dist

EXPOSE 8000

CMD ["uvicorn", "manage:connexion_app", "--host", "0.0.0.0", "--port", "8000"]
