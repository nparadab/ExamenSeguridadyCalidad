import json
import pathlib
import time
import requests
from selenium import webdriver
from selenium.webdriver.chrome.options import Options

BASE = "https://sonarcloud.io/api"
COMP = "nparadab_ExamenSeguridadyCalidad"
REPORTS_DIR = pathlib.Path(__file__).resolve().parent / "reports"
SHOTS_DIR = pathlib.Path(__file__).resolve().parent / "screenshots"


def main():
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    SHOTS_DIR.mkdir(parents=True, exist_ok=True)

    metrics = (
        "alert_status,bugs,vulnerabilities,code_smells,security_hotspots,"
        "security_rating,reliability_rating,sqale_rating,duplicated_lines_density,ncloc"
    )
    m = requests.get(f"{BASE}/measures/component", params={"component": COMP, "metricKeys": metrics}, timeout=15).json()
    issues = requests.get(f"{BASE}/issues/search", params={"componentKeys": COMP, "ps": 100}, timeout=15).json()
    hotspots = requests.get(f"{BASE}/hotspots/search", params={"projectKey": COMP, "ps": 100}, timeout=15).json()

    out = {
        "projectKey": COMP,
        "measures": m.get("component", {}).get("measures", []),
        "issues_total": issues.get("total", 0),
        "issues": issues.get("issues", []),
        "hotspots_total": hotspots.get("paging", {}).get("total", 0),
        "hotspots": hotspots.get("hotspots", []),
    }
    out_path = REPORTS_DIR / "sonarcloud-results.json"
    out_path.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")

    print("=== MÉTRICAS SONARCLOUD ===")
    for ms in out["measures"]:
        print(f"  {ms['metric']}: {ms['value']}")
    print(f"\nTotal Issues: {out['issues_total']} | Hotspots: {out['hotspots_total']}")
    for i in out["issues"]:
        comp_name = i.get("component", "").split(":")[-1]
        print(f"  [{i.get('severity')}] {i.get('type')} | {comp_name}:{i.get('line')} | {i.get('rule')} | {i.get('message')}")

    # Capturar vista publica de SonarCloud si carga sin login
    opts = Options()
    opts.add_argument("--headless=new")
    opts.add_argument("--window-size=1366,900")
    driver = webdriver.Chrome(options=opts)
    try:
        driver.get(f"https://sonarcloud.io/project/overview?id={COMP}")
        time.sleep(5)
        driver.save_screenshot(str(SHOTS_DIR / "12_sonarcloud_overview.png"))
        driver.get(f"https://sonarcloud.io/project/issues?id={COMP}&resolved=false")
        time.sleep(4)
        driver.save_screenshot(str(SHOTS_DIR / "13_sonarcloud_issues.png"))
        print("Capturas SonarCloud guardadas en qa-suite/screenshots/12_sonarcloud_overview.png y 13_sonarcloud_issues.png")
    finally:
        driver.quit()


if __name__ == "__main__":
    main()
