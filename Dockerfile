FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.6 /uv /usr/local/bin/uv

WORKDIR /app
ENV UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PATH="/app/.venv/bin:$PATH"

COPY pyproject.toml uv.lock .python-version ./
COPY schemas ./schemas
RUN uv sync --frozen --no-dev --no-install-project

COPY src ./src

# The run reads source snapshots from data/raw/, so mount data/ with the
# snapshots in place, and mount the output directory to keep the records, e.g.
#   docker run ... jurisdictions --state wa,tx --out /app
ENTRYPOINT ["python", "-m", "src.survey_run"]
