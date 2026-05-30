FROM python:3.11-slim

WORKDIR /app

# Install dependencies in a separate layer so it's cached between code changes
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy source
COPY . .

# Ensure the data directory exists (SQLite file lives here when using the volume)
RUN mkdir -p /app/data

CMD ["python", "-m", "bot.main"]
