FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml ./
COPY roleminer/ roleminer/
RUN pip install --no-cache-dir ".[report]"
ENTRYPOINT ["python", "-m", "roleminer.cli"]
