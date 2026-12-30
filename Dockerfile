# syntax=docker/dockerfile:1
#
# One small image with the four demos. Ollama runs in its own container
# (see docker-compose.yml); the demos talk to it over the private Compose
# network, so no port has to be opened on your PC.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# python3-tk + tk: Tkinter for the windowed demos (A and C).
# fonts-dejavu-core: font fallback for the cover generator (Demo D) on Linux.
RUN apt-get update \
    && apt-get install -y --no-install-recommends python3-tk tk fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Dependencies first, so this layer is cached between builds.
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Run as an unprivileged user.
RUN useradd --create-home --uid 10001 app
COPY --chown=app:app . .
COPY --chown=app:app docker/portfolio.py /usr/local/bin/portfolio

USER app

# `portfolio {a|b|c|d} [args...]` runs the matching demo; no arguments prints the help.
ENTRYPOINT ["python", "-u", "/usr/local/bin/portfolio"]
CMD ["help"]
