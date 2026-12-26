FROM python:3.12-alpine
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY pharmacy.py ai_task_bridge.py quake_objects.py telegram_bridge.py aprs_bridge.py bot.py version.py cities.json index.html /app/
ENV PYTHONUNBUFFERED=1
CMD ["python", "/app/bot.py"]


