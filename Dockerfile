# ds-tool — CLI-only Docker image
# Build:  docker build -t ds-tool .
# Run:    docker run --rm -v /data/input:/input:ro -v /data/output:/output ds-tool run --input /input --output /output

FROM python:3.10-slim AS base

# opencv-python-headless requires libglib2.0-0 at runtime
RUN apt-get update \
    && apt-get install -y --no-install-recommends libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install dependencies first (layer cache)
COPY pyproject.toml ./
COPY src/ src/
RUN pip install --no-cache-dir .

# Verify installation
RUN ds-tool --help

ENTRYPOINT ["ds-tool"]
CMD ["--help"]
