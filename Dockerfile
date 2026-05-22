FROM python:3.11-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# system deps (bake in only what the service truly needs)
RUN apt-get update && apt-get install -y --no-install-recommends \
      curl \
    && rm -rf /var/lib/apt/lists/*

# install python deps first for layer caching
COPY requirements.txt ./
RUN pip install --upgrade pip && pip install -r requirements.txt

# copy the full project — every sub-module is part of the one engine
COPY coding_loop_base ./coding_loop_base
COPY decision_gym ./decision_gym
COPY failure_injection_harness ./failure_injection_harness
COPY pre_IPO_move_trigger ./pre_IPO_move_trigger
COPY wealth_empire_planner ./wealth_empire_planner
COPY monitoring ./monitoring
COPY README.md ./

# non-root
RUN useradd --create-home --uid 10001 svc && chown -R svc:svc /app
USER svc

EXPOSE 9001

HEALTHCHECK --interval=10s --timeout=2s --start-period=10s --retries=3 \
  CMD curl -fsS http://localhost:9001/health || exit 1

CMD ["uvicorn", "coding_loop_base.app.main:app", "--host", "0.0.0.0", "--port", "9001", "--workers", "2"]
