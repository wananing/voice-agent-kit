FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim

WORKDIR /app

# libopus0 enables Opus encoding/decoding for Web clients, full-duplex, and xiaozhi-esp32 hardware boards
RUN apt-get update \
    && apt-get install -y --no-install-recommends libopus0 \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml uv.lock README.md LICENSE ./
COPY schemas ./schemas
COPY templates ./templates
COPY clients ./clients
COPY examples ./examples
COPY vak ./vak

RUN uv sync --frozen --no-dev --extra opus --extra openai

# 8765: va/1 WebSocket Gateway & Web Waterfall Inspector
# 8000: Xiaozhi ESP32 Hardware WebSocket Bridge
EXPOSE 8765 8000

CMD ["uv", "run", "--no-sync", "vak", "run", "examples/playground/agent.yaml"]
