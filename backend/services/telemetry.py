import os
import time
import logging
import json
from datetime import datetime, timezone

from dotenv import load_dotenv

load_dotenv()

ENABLE_OTEL = os.getenv("ENABLE_OTEL", "true").lower() == "true"


# ── Structured JSON logging (Loki-compatible) ─────────────────────────────────

class JsonFormatter(logging.Formatter):
    def format(self, record):
        log_entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "module": record.module,
        }
        if record.exc_info and record.exc_info[0]:
            log_entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(log_entry)


def setup_logging():
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.handlers = [handler]

    # Also write to file for Promtail to scrape
    log_dir = os.getenv("LOG_DIR", "/tmp/village-logs")
    os.makedirs(log_dir, exist_ok=True)
    fh = logging.FileHandler(f"{log_dir}/village-api.log")
    fh.setFormatter(JsonFormatter())
    root.addHandler(fh)


# ── Prometheus metrics ─────────────────────────────────────────────────────────

_metrics = {}


def _get_metrics():
    global _metrics
    if _metrics:
        return _metrics
    try:
        from prometheus_client import Counter, Histogram, Gauge, Info

        _metrics = {
            "requests_total": Counter(
                "village_http_requests_total",
                "Total HTTP requests",
                ["method", "endpoint", "status"],
            ),
            "request_duration": Histogram(
                "village_http_request_duration_seconds",
                "HTTP request duration",
                ["method", "endpoint"],
            ),
            "active_agents": Gauge(
                "village_active_agents",
                "Number of active agents",
            ),
            "active_apps": Gauge(
                "village_active_apps",
                "Number of active deployed apps",
            ),
            "healing_events_total": Counter(
                "village_healing_events_total",
                "Total healing events",
                ["error_type", "outcome"],
            ),
            "healing_duration": Histogram(
                "village_healing_duration_seconds",
                "Time to heal a broken app",
            ),
            "watchdog_probes_total": Counter(
                "village_watchdog_probes_total",
                "Total watchdog health probes",
                ["result"],
            ),
            "llm_calls_total": Counter(
                "village_llm_calls_total",
                "Total LLM API calls",
                ["purpose"],
            ),
            "info": Info("village", "Village API info"),
        }
        _metrics["info"].info({"version": "0.7.0", "week": "7"})
    except ImportError:
        pass
    return _metrics


def record_request(method: str, endpoint: str, status: int, duration: float):
    m = _get_metrics()
    if "requests_total" in m:
        m["requests_total"].labels(method=method, endpoint=endpoint, status=str(status)).inc()
        m["request_duration"].labels(method=method, endpoint=endpoint).observe(duration)


def record_healing(error_type: str, outcome: str, duration: float = 0):
    m = _get_metrics()
    if "healing_events_total" in m:
        m["healing_events_total"].labels(error_type=error_type, outcome=outcome).inc()
        if duration > 0:
            m["healing_duration"].observe(duration)


def update_gauges(active_agents: int, active_apps: int):
    m = _get_metrics()
    if "active_agents" in m:
        m["active_agents"].set(active_agents)
        m["active_apps"].set(active_apps)


def record_probe(result: str):
    m = _get_metrics()
    if "watchdog_probes_total" in m:
        m["watchdog_probes_total"].labels(result=result).inc()


def record_llm_call(purpose: str):
    m = _get_metrics()
    if "llm_calls_total" in m:
        m["llm_calls_total"].labels(purpose=purpose).inc()


# ── OpenTelemetry instrumentation ──────────────────────────────────────────────

def setup_langsmith():
    """Configure LangSmith tracing if LANGCHAIN_API_KEY is set."""
    api_key = os.getenv("LANGCHAIN_API_KEY", "")
    if not api_key:
        print("  ⚠ LangSmith not configured (set LANGCHAIN_API_KEY, LANGCHAIN_PROJECT)")
        return

    os.environ.setdefault("LANGCHAIN_TRACING_V2", "true")
    os.environ.setdefault("LANGCHAIN_PROJECT", "pixel-village")
    os.environ.setdefault("LANGCHAIN_ENDPOINT", "https://api.smith.langchain.com")
    print(f"✓ LangSmith tracing enabled (project={os.getenv('LANGCHAIN_PROJECT')})")


def setup_otel(app):
    if not ENABLE_OTEL:
        return

    setup_langsmith()

    try:
        from opentelemetry import trace
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

        resource = Resource.create({"service.name": "pixel-village-api"})
        provider = TracerProvider(resource=resource)
        trace.set_tracer_provider(provider)

        FastAPIInstrumentor.instrument_app(app)
        print("✓ OpenTelemetry instrumentation active")
    except ImportError:
        print("  ⚠ OpenTelemetry packages not installed, skipping instrumentation")


# ── Prometheus /metrics endpoint ───────────────────────────────────────────────

def metrics_response():
    try:
        from prometheus_client import generate_latest, CONTENT_TYPE_LATEST
        return generate_latest(), CONTENT_TYPE_LATEST
    except ImportError:
        return b"# prometheus_client not installed\n", "text/plain"
