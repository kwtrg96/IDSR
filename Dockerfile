# IDSR Bulletin Agent: container for the sign-off app (and the tests).
# Build:  docker build -t idsr-bulletin .
# Run:    docker run --rm -p 8501:8501 idsr-bulletin
#         then open http://localhost:8501
# The LLM is optional: Ollama runs on the host computer, outside the container.
# Without it, the app uses the stub drafter.
FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    OLLAMA_HOST=http://host.docker.internal:11434

WORKDIR /app

# Install the pinned packages first, so this layer is reused when only code changes
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy the project (see .dockerignore for what is left out)
COPY . .

# Run as a normal user, not root
RUN useradd --create-home appuser && chown -R appuser /app
USER appuser

EXPOSE 8501
HEALTHCHECK CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8501/_stcore/health')" || exit 1

CMD ["streamlit", "run", "src/app_signoff.py", "--server.address=0.0.0.0", "--server.port=8501", "--server.headless=true"]
