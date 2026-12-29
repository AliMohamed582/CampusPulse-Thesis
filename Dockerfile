FROM python:3.12-slim
WORKDIR /srv
COPY pyproject.toml ./
COPY app ./app
ARG EXTRAS=test
RUN pip install --no-cache-dir ".[${EXTRAS}]"
COPY migrations ./migrations
COPY config ./config
COPY tests ./tests
RUN useradd --uid 10001 --create-home researcher
RUN mkdir -p /models && chown researcher:researcher /models
USER researcher
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
