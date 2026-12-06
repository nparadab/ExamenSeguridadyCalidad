import json
import pathlib
import subprocess
import sys

BASE_DIR = pathlib.Path(__file__).resolve().parent
REPORTS_DIR = BASE_DIR / "reports"

SCRIPTS = [
    ("Pruebas API & Seguridad", "test_api_security.py"),
    ("Pruebas E2E Selenium", "test_selenium_e2e.py"),
    ("Pruebas de Estrés (200u)", "test_stress.py"),
    ("Pruebas de Respaldo y Recuperación (RTO/RPO)", "test_rto_rpo.py"),
]


def main():
    for label, script in SCRIPTS:
        print(f"\n{'=' * 60}\n>>> Ejecutando: {label} ({script})\n{'=' * 60}")
        subprocess.run([sys.executable, str(BASE_DIR / script)], check=False)

    consolidated = {}
    for name in [
        "api-security-results.json",
        "selenium-e2e-results.json",
        "stress-results.json",
        "rto-rpo-results.json",
    ]:
        p = REPORTS_DIR / name
        if p.exists():
            consolidated[name] = json.loads(p.read_text(encoding="utf-8"))

    out = REPORTS_DIR / "consolidated-qa-report.json"
    out.write_text(json.dumps(consolidated, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nReporte consolidado guardado en: {out}")


if __name__ == "__main__":
    main()
