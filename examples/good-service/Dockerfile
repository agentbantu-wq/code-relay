FROM python:3.12-slim
WORKDIR /app
COPY . .
RUN useradd --uid 10001 appuser
USER 10001
HEALTHCHECK --interval=30s --timeout=3s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8080/healthz', timeout=2)"
CMD ["python", "app.py"]
