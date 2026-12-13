FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py .
COPY templates templates
CMD ["sh", "-c", "gunicorn --preload -b 0.0.0.0:${PORT:-5000} 'app:create_app()'"]
