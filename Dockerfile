# Runtime has ZERO third-party dependencies (stdlib only); requirements.txt is
# only for the test suite and is fully pinned (including transitive packages).
FROM python:3.12.7-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app/src
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY src ./src
COPY tests ./tests
COPY data ./data
COPY Makefile pyproject.toml ./
# Default: end-to-end demo on sample data (prices, yields, elasticity, benchmark)
CMD ["python", "-m", "bondengine", "demo"]
