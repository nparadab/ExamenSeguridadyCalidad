import concurrent.futures
import json
import os
import statistics
import time
import requests

API_URL = os.environ.get("ATLAS_API_URL", "http://localhost:4451")
WEB_URL = os.environ.get("ATLAS_WEB_URL", "http://localhost:3351")
REPORT_PATH = os.path.join(os.path.dirname(__file__), "reports", "stress-results.json")


def percentile(sorted_vals, pct):
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, max(0, int(round((pct / 100.0) * (len(sorted_vals) - 1)))))
    return sorted_vals[idx]


def run_stage(name, concurrency, requests_per_worker, url, headers=None):
    latencies = []
    errors = 0
    status_counts = {}

    def worker(_):
        local_lat = []
        local_err = 0
        local_codes = {}
        session = requests.Session()
        for _ in range(requests_per_worker):
            t0 = time.perf_counter()
            try:
                r = session.get(url, headers=headers, timeout=15)
                ms = (time.perf_counter() - t0) * 1000.0
                local_lat.append(ms)
                local_codes[r.status_code] = local_codes.get(r.status_code, 0) + 1
                if r.status_code >= 400:
                    local_err += 1
            except Exception:
                ms = (time.perf_counter() - t0) * 1000.0
                local_lat.append(ms)
                local_codes["EXC"] = local_codes.get("EXC", 0) + 1
                local_err += 1
        return local_lat, local_err, local_codes

    t_start = time.perf_counter()
    with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as pool:
        for lats, errs, codes in pool.map(worker, range(concurrency)):
            latencies.extend(lats)
            errors += errs
            for k, v in codes.items():
                status_counts[str(k)] = status_counts.get(str(k), 0) + v
    total_s = time.perf_counter() - t_start

    latencies.sort()
    total_req = len(latencies)
    rps = total_req / total_s if total_s > 0 else 0.0
    summary = {
        "stage": name,
        "url": url,
        "concurrency": concurrency,
        "total_requests": total_req,
        "duration_s": round(total_s, 3),
        "rps": round(rps, 2),
        "errors": errors,
        "error_rate_pct": round((errors / total_req) * 100.0, 2) if total_req else 0.0,
        "avg_ms": round(statistics.mean(latencies), 2) if latencies else 0.0,
        "p50_ms": round(percentile(latencies, 50), 2),
        "p95_ms": round(percentile(latencies, 95), 2),
        "p99_ms": round(percentile(latencies, 99), 2),
        "max_ms": round(max(latencies), 2) if latencies else 0.0,
        "status_counts": status_counts,
    }
    print(
        f"[{name}] {concurrency} concurrentes ({total_req} reqs en {summary['duration_s']}s) | "
        f"RPS={summary['rps']} | avg={summary['avg_ms']}ms | p95={summary['p95_ms']}ms | "
        f"max={summary['max_ms']}ms | errores={errors} ({summary['error_rate_pct']}%)"
    )
    return summary


def main():
    os.makedirs(os.path.dirname(REPORT_PATH), exist_ok=True)
    r_login = requests.post(
        f"{API_URL}/autenticacion/login",
        json={"nombre_usuario": "admin", "password": "admin"},
        timeout=10,
    )
    token = r_login.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    stages = [
        # NFR-PERF-2: Frontend < 2000ms
        run_stage("Frontend-CargaNormal", 20, 3, f"{WEB_URL}/"),
        # NFR-PERF-1: CRUD simple < 300ms bajo carga normal
        run_stage("API-Clientes-Normal-20u", 20, 5, f"{API_URL}/clientes", headers),
        run_stage("API-Metricas-Normal-20u", 20, 5, f"{API_URL}/metricas", headers),
        # NFR-PERF-3: Escalado a 100 y 200 usuarios concurrentes
        run_stage("API-Clientes-100u", 100, 3, f"{API_URL}/clientes", headers),
        run_stage("API-Clientes-200u-NFR-PERF-3", 200, 2, f"{API_URL}/clientes", headers),
        run_stage("API-Contratos-200u-NFR-PERF-3", 200, 2, f"{API_URL}/contratos", headers),
        run_stage("Frontend-200u-NFR-PERF-3", 200, 2, f"{WEB_URL}/"),
    ]

    evaluations = {
        "NFR-PERF-1_crud_p95_lt_300ms": stages[1]["p95_ms"] < 300.0,
        "NFR-PERF-2_frontend_p95_lt_2000ms": stages[0]["p95_ms"] < 2000.0,
        "NFR-PERF-3_200_concurrent_zero_errors": stages[4]["errors"] == 0 and stages[5]["errors"] == 0 and stages[6]["errors"] == 0,
    }

    report = {"evaluations": evaluations, "stages": stages}
    with open(REPORT_PATH, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)

    print("\nEvaluación NFR-PERF:", evaluations)
    print(f"Reporte guardado en: {REPORT_PATH}")


if __name__ == "__main__":
    main()
