import json
import os
import subprocess
import time

CONTAINER = os.environ.get("ATLAS_PG_CONTAINER", "atlas-postgres-et")
PG_USER = os.environ.get("POSTGRES_USER", "postgres")
PG_DB = os.environ.get("POSTGRES_DB", "atlas")
TEST_RESTORE_DB = "atlas_restore_verify"
BASE_DIR = os.path.dirname(__file__)
BACKUP_FILE = os.path.join(BASE_DIR, "reports", "atlas_backup_test.sql")
REPORT_PATH = os.path.join(BASE_DIR, "reports", "rto-rpo-results.json")

TABLES = [
    "usuarios",
    "empresas",
    "clientes",
    "contratos",
    "documentos_contrato",
    "auditoria",
    "roles",
    "empresa_usuarios",
]


def run_cmd(cmd, stdin_bytes=None):
    return subprocess.run(cmd, input=stdin_bytes, capture_output=True, check=True)


def get_row_counts(db_name):
    counts = {}
    for tbl in TABLES:
        res = run_cmd([
            "docker", "exec", CONTAINER,
            "psql", "-U", PG_USER, "-d", db_name, "-t", "-A",
            "-c", f"SELECT COUNT(*) FROM public.{tbl};",
        ])
        counts[tbl] = int(res.stdout.decode("utf-8").strip())
    return counts


def main():
    os.makedirs(os.path.dirname(REPORT_PATH), exist_ok=True)

    # 1. Conteo base en BD productiva
    source_counts = get_row_counts(PG_DB)

    # 2. Medir Backup (pg_dump)
    t_b0 = time.perf_counter()
    dump_res = run_cmd(["docker", "exec", CONTAINER, "pg_dump", "-U", PG_USER, "-d", PG_DB, "--clean", "--if-exists"])
    backup_duration_s = time.perf_counter() - t_b0
    with open(BACKUP_FILE, "wb") as f:
        f.write(dump_res.stdout)
    backup_size_kb = round(len(dump_res.stdout) / 1024.0, 2)

    # 3. Medir RTO (creacion de BD destino + restauracion completa desde dump)
    run_cmd([
        "docker", "exec", CONTAINER,
        "psql", "-U", PG_USER, "-d", "postgres", "-c", f"DROP DATABASE IF EXISTS {TEST_RESTORE_DB};",
    ])
    t_r0 = time.perf_counter()
    run_cmd([
        "docker", "exec", CONTAINER,
        "psql", "-U", PG_USER, "-d", "postgres", "-c", f"CREATE DATABASE {TEST_RESTORE_DB};",
    ])
    run_cmd(
        ["docker", "exec", "-i", CONTAINER, "psql", "-U", PG_USER, "-d", TEST_RESTORE_DB],
        stdin_bytes=dump_res.stdout,
    )
    rto_seconds = time.perf_counter() - t_r0

    # 4. Verificar integridad de filas restauradas
    restored_counts = get_row_counts(TEST_RESTORE_DB)
    integrity_ok = source_counts == restored_counts

    # Limpieza BD de prueba
    run_cmd([
        "docker", "exec", CONTAINER,
        "psql", "-U", PG_USER, "-d", "postgres", "-c", f"DROP DATABASE IF EXISTS {TEST_RESTORE_DB};",
    ])

    report = {
        "requirement": "NFR-SEG-7 / NFR-DIS-1 / NFR-DIS-2",
        "container": CONTAINER,
        "backup_file_size_kb": backup_size_kb,
        "backup_duration_s": round(backup_duration_s, 3),
        "rto_measured_s": round(rto_seconds, 3),
        "rto_target_policy_s": 900,  # 15 minutos objetivo recomendado para PyME / 99.5% disponibilidad
        "rpo_target_policy_s": 3600, # 1 hora con respaldos incrementales / WAL archiving (actualmente 0 respaldos automaticos en codigo)
        "automated_backup_exists_in_repo": False,
        "integrity_verified": integrity_ok,
        "source_counts": source_counts,
        "restored_counts": restored_counts,
    }

    with open(REPORT_PATH, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)

    print("=== PRUEBA DE RESPALDO Y RECUPERACIÓN (RTO / RPO) ===")
    print(f"Tamaño backup pg_dump : {backup_size_kb} KB")
    print(f"Duración backup       : {report['backup_duration_s']} s")
    print(f"RTO medido (restore)  : {report['rto_measured_s']} s")
    print(f"Integridad de tablas  : {'OK (100% coincidente)' if integrity_ok else 'ERROR'}")
    print(f"Filas origen/destino  : {source_counts}")
    print(f"Reporte guardado en   : {REPORT_PATH}")


if __name__ == "__main__":
    main()
