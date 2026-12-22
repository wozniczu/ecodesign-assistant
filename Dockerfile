FROM python:3.13-slim

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir . && mkdir /models && chown nobody /models

USER nobody
ENV HOME=/tmp
EXPOSE 8000
CMD ["sh", "-c", "ecodesign index && exec uvicorn ecodesign.api:app --host 0.0.0.0 --port 8000"]
