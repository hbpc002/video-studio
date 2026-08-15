FROM python:3.11-slim

WORKDIR /app

COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# graph module (imported by task service for draft helper)
COPY video_studio/ /app/video_studio/

COPY backend/app/ /app/app/

ENV PYTHONPATH=/app
ENV AEGRA_URL=http://aegra:2026
ENV OUTPUT_DIR=/app/output
ENV BGM_DIR=/app/bgm

EXPOSE 8080

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080"]
