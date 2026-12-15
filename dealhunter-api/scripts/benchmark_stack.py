"""Run a read-only HTTP/PostgreSQL load test plus Redis and Celery checks."""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from typing import Any, Callable
from urllib.parse import urlparse
from uuid import uuid4

import redis
import requests
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOT = PROJECT_ROOT / "src"
if str(SOURCE_ROOT) not in sys.path:
    sys.path.insert(0, str(SOURCE_ROOT))

load_dotenv(PROJECT_ROOT / ".env")


_thread_state = threading.local()
_sessions: list[requests.Session] = []
_sessions_lock = threading.Lock()


@dataclass(frozen=True)
class BenchmarkResult:
    name: str
    operations: int
    failures: int
    failure_types: dict[str, int]
    duration_seconds: float
    operations_per_second: float
    latency_ms: dict[str, float]


def _percentile(samples: list[float], percentile: float) -> float:
    if not samples:
        return 0.0
    ordered = sorted(samples)
    index = max(0, min(len(ordered) - 1, int((len(ordered) * percentile) + 0.999999) - 1))
    return round(ordered[index], 3)


def _measure(
    *,
    name: str,
    operation_count: int,
    concurrency: int,
    operation: Callable[[int], None],
) -> BenchmarkResult:
    latencies: list[float] = []
    failures = 0
    failure_types: dict[str, int] = {}
    started = perf_counter()

    def run_one(index: int) -> tuple[float, str | None]:
        begin = perf_counter()
        try:
            operation(index)
            return (perf_counter() - begin) * 1000, None
        except Exception as exc:
            return (perf_counter() - begin) * 1000, type(exc).__name__

    with ThreadPoolExecutor(max_workers=concurrency) as executor:
        for latency, error_type in executor.map(run_one, range(operation_count)):
            latencies.append(latency)
            if error_type is not None:
                failures += 1
                failure_types[error_type] = failure_types.get(error_type, 0) + 1

    duration = perf_counter() - started
    return BenchmarkResult(
        name=name,
        operations=operation_count,
        failures=failures,
        failure_types=failure_types,
        duration_seconds=round(duration, 3),
        operations_per_second=round(operation_count / duration, 2) if duration else 0.0,
        latency_ms={
            "p50": _percentile(latencies, 0.50),
            "p95": _percentile(latencies, 0.95),
            "p99": _percentile(latencies, 0.99),
            "max": round(max(latencies, default=0.0), 3),
        },
    )


def _http_session() -> requests.Session:
    session = getattr(_thread_state, "http_session", None)
    if session is None:
        session = requests.Session()
        session.headers.update({"Accept": "application/json"})
        _thread_state.http_session = session
        with _sessions_lock:
            _sessions.append(session)
    return session


def _format_result(result: BenchmarkResult) -> str:
    latency = result.latency_ms
    return (
        f"{result.name}: {result.operations} ops, {result.failures} errors, "
        f"{result.operations_per_second:.2f} ops/s, "
        f"p50/p95/p99={latency['p50']:.3f}/{latency['p95']:.3f}/"
        f"{latency['p99']:.3f} ms, max={latency['max']:.3f} ms"
        + (
            f", error types={result.failure_types}"
            if result.failure_types
            else ""
        )
    )


def _postgres_engine(database_url: str, timeout: float, concurrency: int) -> Engine:
    parsed = urlparse(database_url)
    if parsed.scheme not in {"postgresql", "postgresql+psycopg2"}:
        raise ValueError("DATABASE_URL must point to PostgreSQL for this benchmark.")
    return create_engine(
        database_url,
        pool_size=concurrency,
        max_overflow=0,
        pool_pre_ping=True,
        connect_args={"connect_timeout": max(1, int(timeout))},
    )


def run_benchmark(args: argparse.Namespace) -> dict[str, Any]:
    benchmark_started = datetime.now(timezone.utc)
    api_base = args.base_url.rstrip("/")
    voucher_url = f"{api_base}/vouchers"
    parsed_base = urlparse(api_base)
    if parsed_base.scheme not in {"http", "https"} or not parsed_base.netloc:
        raise ValueError("--base-url must be an absolute http(s) URL.")

    redis_url = args.redis_url or os.getenv("CELERY_BROKER_URL", "redis://localhost:6379/0")
    parsed_redis = urlparse(redis_url)
    if parsed_redis.scheme not in {"redis", "rediss", "unix"}:
        raise ValueError("Redis URL scheme must be redis, rediss, or unix.")

    database_url = args.database_url or os.getenv("DATABASE_URL")
    if not database_url:
        raise ValueError("Set DATABASE_URL or pass --database-url for PostgreSQL benchmarking.")
    postgres_engine = _postgres_engine(database_url, args.timeout, args.concurrency)
    postgres_query = text(
        "SELECT id, title, discount_type, discount_value, min_order_value "
        "FROM vouchers WHERE status = :status "
        "ORDER BY created_at DESC, id ASC LIMIT :page_size OFFSET 0"
    )

    def query_postgres() -> None:
        with postgres_engine.connect() as connection:
            connection.execute(
                postgres_query, {"status": "ACTIVE", "page_size": args.page_size}
            ).all()

    try:
        for _ in range(3):
            query_postgres()
    except SQLAlchemyError:
        postgres_engine.dispose()
        raise

    # Warm the API client and validate that the public, read-only catalogue route
    # is backed by a reachable application/database before collecting timings.
    for _ in range(3):
        response = _http_session().get(
            voucher_url,
            params={"status": "ACTIVE", "page": 1, "page_size": args.page_size},
            timeout=args.timeout,
        )
        response.raise_for_status()
        payload = response.json()
        if payload.get("success") is not True or not isinstance(payload.get("data"), list):
            raise RuntimeError("Voucher API returned an unexpected response envelope.")

    redis_client = redis.Redis.from_url(
        redis_url,
        decode_responses=True,
        socket_connect_timeout=args.timeout,
        socket_timeout=args.timeout,
        health_check_interval=30,
    )
    try:
        if redis_client.ping() is not True:
            raise RuntimeError("Redis PING did not return PONG.")

        celery_result: dict[str, Any] | None = None
        if not args.skip_celery:
            from api.tasks.celery_app import celery_app

            started = perf_counter()
            replies = celery_app.control.ping(timeout=args.celery_timeout, limit=1)
            celery_result = {
                "workers_responded": len(replies),
                "latency_ms": round((perf_counter() - started) * 1000, 3),
            }
            if not replies:
                raise RuntimeError(
                    "Redis is reachable, but no Celery worker replied to ping."
                )

        def request_vouchers(_: int) -> None:
            response = _http_session().get(
                voucher_url,
                params={
                    "status": "ACTIVE",
                    "page": 1,
                    "page_size": args.page_size,
                },
                timeout=args.timeout,
            )
            response.raise_for_status()
            payload = response.json()
            if payload.get("success") is not True or not isinstance(
                payload.get("data"), list
            ):
                raise RuntimeError(
                    "Voucher API returned an unexpected response envelope."
                )

        def redis_round_trip(index: int) -> None:
            key = f"dealhunter:benchmark:{args.run_id}:{index}"
            value = uuid4().hex
            with redis_client.pipeline(transaction=False) as pipeline:
                pipeline.ping()
                pipeline.set(key, value, ex=60)
                pipeline.get(key)
                pipeline.delete(key)
                results = pipeline.execute()
            if results[0] is not True or results[2] != value or results[3] != 1:
                raise RuntimeError(
                    "Redis benchmark round-trip returned unexpected data."
                )

        api_result = _measure(
            name="API GET /vouchers (PostgreSQL-backed)",
            operation_count=args.requests,
            concurrency=args.concurrency,
            operation=request_vouchers,
        )
        postgres_result = _measure(
            name="PostgreSQL SELECT active vouchers (direct)",
            operation_count=args.requests,
            concurrency=args.concurrency,
            operation=lambda _: query_postgres(),
        )
        redis_result = _measure(
            name="Redis PING + SET/GET/DELETE pipeline",
            operation_count=args.redis_operations,
            concurrency=args.concurrency,
            operation=redis_round_trip,
        )
    finally:
        redis_client.close()
        postgres_engine.dispose()
        with _sessions_lock:
            sessions = list(_sessions)
            _sessions.clear()
        for session in sessions:
            session.close()

    return {
        "started_at": benchmark_started.isoformat(),
        "api_endpoint": f"{parsed_base.path.rstrip('/')}/vouchers",
        "page_size": args.page_size,
        "concurrency": args.concurrency,
        "results": [asdict(api_result), asdict(postgres_result), asdict(redis_result)],
        "celery_worker_ping": celery_result,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--base-url",
        default=os.getenv(
            "DEALHUNTER_BENCH_BASE_URL",
            "http://127.0.0.1:8000/api/v1",
        ),
        help="API base URL, ending in /api/v1.",
    )
    parser.add_argument(
        "--redis-url",
        default=os.getenv("DEALHUNTER_BENCH_REDIS_URL"),
        help="Redis URL; defaults to CELERY_BROKER_URL.",
    )
    parser.add_argument(
        "--database-url",
        default=os.getenv("DEALHUNTER_BENCH_DATABASE_URL"),
        help="PostgreSQL URL; defaults to DATABASE_URL.",
    )
    parser.add_argument("--requests", type=int, default=200, help="Voucher API requests.")
    parser.add_argument(
        "--redis-operations",
        type=int,
        default=200,
        help="Redis round-trip operations.",
    )
    parser.add_argument("--concurrency", type=int, default=10, help="Concurrent clients (1-100).")
    parser.add_argument("--page-size", type=int, default=20, help="Voucher rows per API request (1-100).")
    parser.add_argument("--timeout", type=float, default=5.0, help="HTTP/Redis timeout in seconds.")
    parser.add_argument("--celery-timeout", type=float, default=5.0, help="Celery worker ping timeout.")
    parser.add_argument("--skip-celery", action="store_true", help="Skip the Celery worker ping.")
    parser.add_argument("--output", type=Path, help="Optional path to save the JSON report.")
    args = parser.parse_args()

    if not 1 <= args.requests <= 100_000:
        parser.error("--requests must be between 1 and 100000.")
    if not 1 <= args.redis_operations <= 100_000:
        parser.error("--redis-operations must be between 1 and 100000.")
    if not 1 <= args.concurrency <= 100:
        parser.error("--concurrency must be between 1 and 100.")
    if not 1 <= args.page_size <= 100:
        parser.error("--page-size must be between 1 and 100.")
    if args.timeout <= 0 or args.celery_timeout <= 0:
        parser.error("Timeouts must be positive.")
    args.run_id = uuid4().hex
    return args


def main() -> int:
    args = parse_args()
    try:
        report = run_benchmark(args)
    except (
        requests.RequestException,
        redis.RedisError,
        SQLAlchemyError,
        RuntimeError,
        ValueError,
    ) as exc:
        print(f"Benchmark failed: {exc}", file=sys.stderr)
        return 1

    print("DealHunter PostgreSQL/API + Redis/Celery benchmark")
    print(f"API route: {report['api_endpoint']}")
    print(f"Concurrency: {report['concurrency']}; page size: {report['page_size']}")
    for result in report["results"]:
        print(_format_result(BenchmarkResult(**result)))
    if report["celery_worker_ping"] is not None:
        celery = report["celery_worker_ping"]
        print(
            "Celery worker ping: "
            f"{celery['workers_responded']} worker(s), "
            f"{celery['latency_ms']:.3f} ms"
        )
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        print(f"JSON report saved to {args.output}")
    if any(result["failures"] for result in report["results"]):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
