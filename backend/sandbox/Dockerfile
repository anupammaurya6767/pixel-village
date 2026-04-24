FROM python:3.11-slim

# Install common scientific packages (no network in sandbox, pre-baked here)
RUN pip install --no-cache-dir numpy pandas matplotlib requests beautifulsoup4

# Create non-root user
RUN useradd -m -u 1000 sandbox
USER sandbox
WORKDIR /tmp

# Default entrypoint: run a python file
ENTRYPOINT ["python3"]
