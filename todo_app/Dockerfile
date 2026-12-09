FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DATA_DIR=/app/data

WORKDIR /app

# Сначала зависимости: этот слой кэшируется, пока requirements.txt не меняется
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Код сервиса (лишнее отсекает .dockerignore)
COPY . .

# Папка для файла базы SQLite; при запуске к ней подключается именованный том
RUN mkdir -p /app/data
VOLUME /app/data

EXPOSE 80

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "80"]
