"""Layer 1: Deterministic system-design simulators for grounded tutor numbers.

Zero external imports: pure math matching every interactive widget in
DeepTutor System Design so the AI tutor and UI always agree on exact numbers.
"""

from __future__ import annotations

import math
from typing import Any


def simulate_napkin(
    *,
    dau: float = 10_000_000,
    req_per_user: float = 20,
    write_ratio_pct: float = 10,
    record_kb: float = 2,
    replicas: int = 3,
) -> dict[str, Any]:
    dau = max(0.0, float(dau))
    req_per_user = max(0.0, float(req_per_user))
    write_ratio = min(1.0, max(0.0, float(write_ratio_pct) / 100.0))
    record_kb = max(0.1, float(record_kb))
    replicas = max(1, min(10, int(replicas)))

    req_per_day = dau * req_per_user
    qps_avg = req_per_day / 86_400.0
    qps_peak = qps_avg * 3.0
    qps_write = qps_avg * write_ratio
    storage_year_bytes = req_per_day * write_ratio * record_kb * 1e3 * 365.0 * replicas
    peak_bandwidth_mbps = (qps_peak * record_kb * 1e3 * 8.0) / 1e6

    if qps_peak < 1_000:
        verdict = "Một database tốt cộng cache là đủ."
    elif qps_peak < 20_000:
        verdict = "Cần cache, read replica và nhiều app server sau load balancer."
    else:
        verdict = "Vượt một node: tính đến sharding, hàng đợi và CDN."

    return {
        "simulator": "napkin",
        "qps_avg": round(qps_avg, 2),
        "qps_peak": round(qps_peak, 2),
        "qps_write": round(qps_write, 2),
        "storage_year_tb": round(storage_year_bytes / 1e12, 3),
        "peak_bandwidth_mbps": round(peak_bandwidth_mbps, 2),
        "verdict": verdict,
    }


def simulate_cache(
    *,
    hit_ratio_pct: float = 90.0,
    read_qps: float = 10_000.0,
    db_capacity_qps: float = 3_000.0,
) -> dict[str, Any]:
    hit = min(0.9999, max(0.0, float(hit_ratio_pct) / 100.0))
    read_qps = max(0.0, float(read_qps))
    db_capacity_qps = max(1.0, float(db_capacity_qps))

    db_qps = read_qps * (1.0 - hit)
    avg_latency_ms = hit * 1.0 + (1.0 - hit) * 21.0
    db_load_pct = (db_qps / db_capacity_qps) * 100.0

    return {
        "simulator": "cache",
        "cache_qps": round(read_qps * hit, 1),
        "db_qps": round(db_qps, 1),
        "avg_latency_ms": round(avg_latency_ms, 2),
        "db_load_pct": round(db_load_pct, 1),
        "overloaded": db_load_pct > 100.0,
    }


def simulate_queue(
    *,
    producer_rate: float = 200.0,
    workers: int = 8,
    worker_rate: float = 25.0,
    burst: bool = True,
    seconds: int = 60,
) -> dict[str, Any]:
    producer_rate = max(0.0, float(producer_rate))
    workers = max(1, int(workers))
    worker_rate = max(1.0, float(worker_rate))
    seconds = max(10, min(300, int(seconds)))

    capacity = workers * worker_rate
    backlog = 0.0
    max_backlog = 0.0
    samples: list[dict[str, Any]] = []

    for sec in range(seconds):
        incoming = producer_rate * 3.0 if (burst and 20 <= sec < 30) else producer_rate
        backlog = max(0.0, backlog + incoming - capacity)
        max_backlog = max(max_backlog, backlog)
        if sec % 5 == 4:
            samples.append({"second": sec + 1, "backlog": round(backlog, 1)})

    growing = len(samples) >= 3 and samples[-1]["backlog"] > samples[-3]["backlog"]
    return {
        "simulator": "queue",
        "capacity_msg_s": round(capacity, 1),
        "producer_msg_s": round(producer_rate, 1),
        "max_backlog": round(max_backlog, 1),
        "max_wait_s": round(max_backlog / capacity, 2),
        "stable": not growing and capacity >= producer_rate,
        "samples": samples,
    }


def simulate_rate_limiter(
    *,
    bucket_capacity: int = 20,
    refill_per_sec: int = 8,
    pattern: str = "burst",
) -> dict[str, Any]:
    patterns = {
        "burst": [45, 30, 0, 0, 5, 5, 40, 0, 0, 0, 10, 10],
        "even": [12] * 12,
        "ramp": [2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 22, 24],
    }
    traffic = patterns.get(pattern, patterns["burst"])
    cap = max(1, int(bucket_capacity))
    refill = max(1, int(refill_per_sec))

    tokens = float(cap)
    accepted = 0
    rejected = 0
    timeline: list[dict[str, int]] = []
    for idx, reqs in enumerate(traffic):
        if idx > 0:
            tokens = min(float(cap), tokens + refill)
        allow = min(int(math.floor(tokens)), reqs)
        tokens -= allow
        deny = reqs - allow
        accepted += allow
        rejected += deny
        timeline.append({"second": idx + 1, "requests": reqs, "accepted": allow, "rejected": deny})

    total = max(1, accepted + rejected)
    return {
        "simulator": "limiter",
        "pattern": pattern if pattern in patterns else "burst",
        "accepted": accepted,
        "rejected_429": rejected,
        "pass_rate_pct": round((accepted / total) * 100),
        "timeline": timeline,
    }


def simulate_replication(
    *,
    mode: str = "quorum",
    replicas: int = 5,
    write_quorum: int = 3,
    read_quorum: int = 3,
) -> dict[str, Any]:
    ack_ms = [2, 5, 9, 15, 40, 80, 120]
    n = max(3, min(7, int(replicas)))
    w = max(1, min(n, int(write_quorum)))
    r = max(1, min(n, int(read_quorum)))
    normalized = mode if mode in {"async", "sync", "quorum"} else "quorum"

    need = 1 if normalized == "async" else (n if normalized == "sync" else w)
    write_latency_ms = ack_ms[need - 1]
    strong_reads = normalized == "sync" or (normalized == "quorum" and (r + w) > n)
    can_lose_write = normalized == "async"
    tolerates_down = 0 if normalized == "sync" else (n - w if normalized == "quorum" else n - 1)

    return {
        "simulator": "replica",
        "mode": normalized,
        "n": n,
        "w": w,
        "r": r,
        "write_latency_ms": write_latency_ms,
        "strong_reads": strong_reads,
        "can_lose_write": can_lose_write,
        "tolerates_down_replicas": tolerates_down,
    }


def simulate_rag_budget(*, chunk_tokens: int = 500, top_k: int = 5, doc_tokens: int = 100_000) -> dict[str, Any]:
    chunk_tokens = max(100, min(4000, int(chunk_tokens)))
    top_k = max(1, min(20, int(top_k)))
    doc_tokens = max(1000, int(doc_tokens))

    chunk_count = math.ceil(doc_tokens / chunk_tokens)
    prompt_tokens = chunk_tokens * top_k
    focus_pct = max(5.0, 100.0 - math.log2(chunk_tokens / 100.0) * 15.0)
    return {
        "simulator": "rag",
        "chunk_tokens": chunk_tokens,
        "top_k": top_k,
        "chunk_count": chunk_count,
        "prompt_tokens": prompt_tokens,
        "focus_pct": round(focus_pct),
        "context_heavy": prompt_tokens > 16_000,
    }


def simulate_orchestration(*, pattern: str = "parallel") -> dict[str, Any]:
    task_durations = [8, 12, 6, 10, 9, 7]
    mode = pattern if pattern in {"sequential", "parallel", "hierarchical"} else "parallel"
    if mode == "sequential":
        total_s = sum(task_durations)
        tokens_k = len(task_durations) * 2
    elif mode == "parallel":
        total_s = max(task_durations) + 5
        tokens_k = len(task_durations) * 5 + 3
    else:
        total_s = 2 + max(task_durations) + 7
        tokens_k = len(task_durations) * 5 + 2 * 4 + 3
    return {
        "simulator": "multi",
        "pattern": mode,
        "total_seconds": total_s,
        "estimated_tokens_k": tokens_k,
    }


SIMULATORS = {
    "napkin": simulate_napkin,
    "cache": simulate_cache,
    "queue": simulate_queue,
    "limiter": simulate_rate_limiter,
    "replica": simulate_replication,
    "rag": simulate_rag_budget,
    "multi": simulate_orchestration,
}


def run_simulator(sim_type: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a deterministic simulator by canonical type id."""
    fn = SIMULATORS.get(sim_type)
    if fn is None:
        raise ValueError(f"Unknown simulator '{sim_type}'. Available: {sorted(SIMULATORS)}")
    kwargs = dict(params or {})
    return fn(**kwargs)
