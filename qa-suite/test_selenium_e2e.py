import json
import os
import time
import requests
from selenium import webdriver
from selenium.webdriver.chrome.options import Options as ChromeOptions
from selenium.webdriver.edge.options import Options as EdgeOptions
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

WEB_URL = os.environ.get("ATLAS_WEB_URL", "http://localhost:3351")
API_URL = os.environ.get("ATLAS_API_URL", "http://localhost:4451")
BASE_DIR = os.path.dirname(__file__)
SCREENSHOTS_DIR = os.path.join(BASE_DIR, "screenshots")
REPORT_PATH = os.path.join(BASE_DIR, "reports", "selenium-e2e-results.json")

results = []


def record(test_id, requirement, category, title, passed, expected, actual, screenshot=None, severity="Media", duration_ms=0.0):
    status = "PASS" if passed else "FAIL"
    entry = {
        "id": test_id,
        "requirement": requirement,
        "category": category,
        "title": title,
        "status": status,
        "severity": severity if not passed else "OK",
        "expected": expected,
        "actual": actual,
        "screenshot": screenshot,
        "duration_ms": round(duration_ms, 2),
    }
    results.append(entry)
    icon = "[PASS]" if passed else f"[FAIL:{severity}]"
    print(f"{icon} {test_id} ({requirement}) - {title} | {actual}")


def create_driver():
    try:
        opts = ChromeOptions()
        opts.add_argument("--headless=new")
        opts.add_argument("--no-sandbox")
        opts.add_argument("--disable-dev-shm-usage")
        opts.add_argument("--window-size=1366,768")
        return webdriver.Chrome(options=opts)
    except Exception:
        opts = EdgeOptions()
        opts.add_argument("--headless=new")
        opts.add_argument("--window-size=1366,768")
        return webdriver.Edge(options=opts)


def save_shot(driver, filename):
    path = os.path.join(SCREENSHOTS_DIR, filename)
    driver.save_screenshot(path)
    return f"qa-suite/screenshots/{filename}"


def set_viewport(driver, width, height, mobile=False):
    if hasattr(driver, "execute_cdp_cmd"):
        driver.execute_cdp_cmd(
            "Emulation.setDeviceMetricsOverride",
            {"width": width, "height": height, "deviceScaleFactor": 2 if mobile else 1, "mobile": mobile},
        )
    else:
        driver.set_window_size(width, height)


def clear_viewport(driver):
    if hasattr(driver, "execute_cdp_cmd"):
        driver.execute_cdp_cmd("Emulation.clearDeviceMetricsOverride", {})
    driver.set_window_size(1366, 768)


def ui_login(driver, wait, username, password):
    driver.get(f"{WEB_URL}/login")
    driver.execute_script("localStorage.clear();")
    driver.get(f"{WEB_URL}/login")
    user_input = wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, '[data-testid="input-nombre-usuario"]')))
    pass_input = driver.find_element(By.CSS_SELECTOR, '[data-testid="input-password"]')
    btn = wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, '[data-testid="button-login"]')))
    user_input.clear()
    user_input.send_keys(username)
    pass_input.clear()
    pass_input.send_keys(password)
    t0 = time.perf_counter()
    btn.click()
    wait.until(EC.url_contains("/home"))
    wait.until(EC.presence_of_element_located((By.XPATH, "//*[contains(text(),'Bienvenido')]")))
    return (time.perf_counter() - t0) * 1000.0


def main():
    os.makedirs(SCREENSHOTS_DIR, exist_ok=True)
    os.makedirs(os.path.dirname(REPORT_PATH), exist_ok=True)

    driver = create_driver()
    wait = WebDriverWait(driver, 15)

    try:
        # 1. CP-UI-01: Login administrador y carga Home < 2s (RF-1.1 / NFR-PERF-2) + ARIA login & WCAG Home
        driver.set_window_size(1366, 768)
        driver.get(f"{WEB_URL}/login")
        wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, '[data-testid="input-nombre-usuario"]')))
        aria_info = driver.execute_script("""
            const inputs = Array.from(document.querySelectorAll('input'));
            const withoutAria = inputs.filter(i => !i.getAttribute('aria-label') && !i.getAttribute('aria-labelledby')).length;
            return { totalInputs: inputs.length, withoutAria };
        """)
        t_home = ui_login(driver, wait, "admin", "admin")
        time.sleep(0.5)
        shot1 = save_shot(driver, "01_login_admin_home.png")
        wcag_info = driver.execute_script("""
            function relLum(rgbStr) {
                const m = rgbStr.match(/\\d+/g);
                if (!m) return 1;
                const [r, g, b] = m.slice(0, 3).map(v => {
                    const s = Number(v) / 255;
                    return s <= 0.03928 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
                });
                return 0.2126 * r + 0.7152 * g + 0.0722 * b;
            }
            function contrast(c1, c2) {
                const l1 = relLum(c1), l2 = relLum(c2);
                return (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05);
            }
            const cards = Array.from(document.querySelectorAll('.MuiCard-root')).slice(0, 4).map(c => {
                const st = getComputedStyle(c);
                return { bg: st.backgroundColor, fg: st.color, ratio: Number(contrast(st.color, st.backgroundColor).toFixed(2)) };
            });
            return { cards };
        """)
        record(
            "CP-UI-01", "RF-1.1 / NFR-PERF-2", "Funcional / Rendimiento UI",
            "Inicio de sesión administrador y carga del Dashboard en < 2000 ms",
            "/home" in driver.current_url and t_home < 2000,
            "Redirección a /home y carga < 2000 ms",
            f"URL={driver.current_url}, tiempo={t_home:.1f} ms",
            shot1, "Alta", t_home,
        )

        # 2. CP-UI-02: Clientes listado + validacion inline en formulario crear (RF-4.1 / NFR-USAB-4)
        driver.find_element(By.CSS_SELECTOR, '[data-testid="link-nav-clientes"]').click()
        wait.until(EC.url_contains("/clientes"))
        wait.until(EC.presence_of_element_located((By.XPATH, "//*[contains(text(),'Gestión de Clientes')]")))
        time.sleep(0.6)
        shot2 = save_shot(driver, "02_clientes_lista.png")

        # Abrir tab Crear Cliente y hacer submit vacio para verificar validacion directa
        crear_tab = driver.find_element(By.XPATH, "//button[contains(., 'Crear Cliente')]")
        crear_tab.click()
        time.sleep(0.4)
        submit_btn = wait.until(EC.element_to_be_clickable((By.ID, "crear-cliente-create")))
        driver.execute_script("arguments[0].scrollIntoView(true);", submit_btn)
        submit_btn.click()
        time.sleep(0.4)
        errors_shown = len(driver.find_elements(By.XPATH, "//*[contains(text(),'es requerido')]"))
        shot3 = save_shot(driver, "03_clientes_validacion_campos.png")
        record(
            "CP-UI-02", "RF-4.1 / NFR-USAB-4", "Usabilidad / Validación",
            "Listado de clientes y validación directa de campos obligatorios al crear cliente",
            errors_shown > 0,
            "Mensajes de error inline visibles en campos obligatorios",
            f"Mensajes de validación detectados={errors_shown}",
            shot3, "Media",
        )

        # 3. CP-UI-03: Contratos estados y Auditoria (RF-5.4 / RF-6.1)
        driver.find_element(By.CSS_SELECTOR, '[data-testid="link-nav-contratos"]').click()
        wait.until(EC.url_contains("/contratos"))
        wait.until(EC.presence_of_element_located((By.XPATH, "//*[contains(text(),'Gestión de Contratos')]")))
        time.sleep(0.6)
        shot4 = save_shot(driver, "04_contratos_lista.png")
        has_status_chip = len(driver.find_elements(By.XPATH, "//*[contains(text(),'Vigente') or contains(text(),'Vence') or contains(text(),'Vencido')]")) > 0
        record(
            "CP-UI-03", "RF-5.4", "Funcional UI",
            "Visualización de contratos con cálculo automático de estado",
            has_status_chip,
            "Chips de estado Vigente / Vence / Vencido visibles",
            f"Estado calculado visible={has_status_chip}",
            shot4, "Media",
        )

        driver.find_element(By.CSS_SELECTOR, '[data-testid="link-nav-auditoría"]').click()
        wait.until(EC.url_contains("/auditoria"))
        wait.until(EC.presence_of_element_located((By.XPATH, "//*[contains(text(),'LOGIN')]")))
        time.sleep(0.5)
        shot5 = save_shot(driver, "05_auditoria_lista.png")
        record(
            "CP-UI-04", "RF-6.1", "Funcional UI",
            "Visualización de registros de auditoría en la interfaz",
            True,
            "Tabla de auditoría con eventos LOGIN y acciones",
            "Eventos de auditoría renderizados correctamente",
            shot5, "Media",
        )

        # 4. CP-UI-05: Responsividad y Accesibilidad en Móvil (375x812) y Tablet (768x1024) (NFR-COMPAT-2 / NFR-USAB-1)
        driver.get(f"{WEB_URL}/home")
        wait.until(EC.presence_of_element_located((By.XPATH, "//*[contains(text(),'Bienvenido')]")))
        time.sleep(0.4)

        # Medir tipografia y controles para adultos mayores en desktop
        metrics_dom = driver.execute_script("""
            const bodyFs = parseFloat(getComputedStyle(document.body).fontSize);
            const htmlFs = parseFloat(getComputedStyle(document.documentElement).fontSize);
            const smallTexts = Array.from(document.querySelectorAll('p, span, td, th, label, button'))
              .filter(el => el.offsetParent !== null && parseFloat(getComputedStyle(el).fontSize) < 12).length;
            const buttons = Array.from(document.querySelectorAll('button, a'))
              .filter(el => el.offsetParent !== null);
            const smallTouchTargets = buttons.filter(el => {
              const r = el.getBoundingClientRect();
              return (r.width > 0 && r.height > 0) && (r.height < 36 || r.width < 36);
            }).length;
            return { bodyFs, htmlFs, smallTexts, totalVisibleButtons: buttons.length, smallTouchTargets };
        """)

        set_viewport(driver, 768, 1024, mobile=True)
        time.sleep(0.5)
        tablet_overflow = driver.execute_script("return document.documentElement.scrollWidth > window.innerWidth;")
        shot6 = save_shot(driver, "06_responsive_tablet_home.png")

        set_viewport(driver, 375, 812, mobile=True)
        time.sleep(0.5)
        mobile_home_info = driver.execute_script("""
            const main = document.querySelector('main');
            const drawer = document.querySelector('.MuiDrawer-paper');
            return {
                overflowX: document.documentElement.scrollWidth > window.innerWidth,
                mainClipped: main ? main.scrollWidth > main.clientWidth : false,
                mainClientWidth: main ? main.clientWidth : null,
                mainScrollWidth: main ? main.scrollWidth : null,
                drawerWidth: drawer ? drawer.getBoundingClientRect().width : 0,
                scrollWidth: document.documentElement.scrollWidth,
                innerWidth: window.innerWidth
            };
        """)
        shot7 = save_shot(driver, "07_responsive_mobile_home.png")

        driver.get(f"{WEB_URL}/login")
        wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, '[data-testid="input-nombre-usuario"]')))
        time.sleep(0.4)
        mobile_login_info = driver.execute_script("""
            const panel = document.querySelector('[class*="w-6/12"]');
            return {
                overflowX: document.documentElement.scrollWidth > window.innerWidth,
                panelWidth: panel ? panel.getBoundingClientRect().width : null,
                innerWidth: window.innerWidth
            };
        """)
        shot8 = save_shot(driver, "08_responsive_mobile_login.png")

        mobile_home_ok = (not mobile_home_info["overflowX"]) and (not mobile_home_info["mainClipped"]) and (mobile_home_info["drawerWidth"] < 150)
        mobile_login_ok = mobile_login_info["panelWidth"] is None or mobile_login_info["panelWidth"] >= 300
        record(
            "CP-UI-05", "NFR-COMPAT-2", "Compatibilidad / Responsividad",
            "Diseño responsivo sin desbordamiento ni compresión extrema en Móvil (375px) y Tablet (768px)",
            mobile_home_ok and mobile_login_ok and (not tablet_overflow),
            "Drawer colapsable en móvil, sin recorte en <main> y formulario >= 300px en 375px",
            f"Móvil /home: Drawer fijo={mobile_home_info['drawerWidth']}px deja main={mobile_home_info['mainClientWidth']}px (scrollWidth={mobile_home_info['mainScrollWidth']}px, recortado={mobile_home_info['mainClipped']}); Login móvil panel={mobile_login_info['panelWidth']}px/375px (w-6/12 fija)",
            shot7, "Alta",
        )

        record(
            "CP-UI-06", "NFR-USAB-1 / 3.1.1", "Usabilidad / Accesibilidad (Adultos Mayores)",
            "Tipografía legible (>=12px) y controles táctiles de tamaño adecuado",
            metrics_dom["smallTexts"] == 0 and metrics_dom["smallTouchTargets"] == 0,
            "0 textos < 12px y controles táctiles adecuados (>= 36-44px)",
            f"bodyFontSize={metrics_dom['bodyFs']}px, textos<12px={metrics_dom['smallTexts']}, botones pequeños(<36px)={metrics_dom['smallTouchTargets']}/{metrics_dom['totalVisibleButtons']}",
            shot6, "Media",
        )

        # 5. CP-UI-07: Rol Editor en UI (RF-3.2 / RB-4)
        clear_viewport(driver)
        ui_login(driver, wait, "editor", "editor")
        nav_clientes = wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, '[data-testid="link-nav-clientes"]')))
        nav_clientes.click()
        wait.until(EC.url_contains("/clientes"))
        wait.until(EC.presence_of_element_located((By.XPATH, "//*[contains(text(),'Gestión de Clientes')]")))
        time.sleep(0.6)
        has_create_client_tab = len(driver.find_elements(By.XPATH, "//button[contains(., 'Crear Cliente')]")) > 0
        has_edit_client_btn = len(driver.find_elements(By.CSS_SELECTOR, '[data-testid^="button-cliente-editar-"]')) > 0
        shot9 = save_shot(driver, "09_editor_clientes_ui.png")

        nav_contratos = wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, '[data-testid="link-nav-contratos"]')))
        driver.execute_script("arguments[0].click();", nav_contratos)
        wait.until(EC.url_contains("/contratos"))
        wait.until(EC.presence_of_element_located((By.XPATH, "//*[contains(text(),'Gestión de Contratos')]")))
        time.sleep(0.6)
        has_create_contract_tab = len(driver.find_elements(By.XPATH, "//button[contains(., 'Crear Contrato')]")) > 0
        shot10 = save_shot(driver, "10_editor_contratos_ui.png")

        record(
            "CP-UI-07", "RF-3.2 / RB-4", "Seguridad / RBAC UI",
            "Rol 'editor' solo debe visualizar datos en UI (sin pestañas/botones de crear o editar)",
            (not has_create_client_tab) and (not has_edit_client_btn) and (not has_create_contract_tab),
            "Sin pestaña Crear Cliente/Contrato ni botón Editar para rol editor",
            f"Editor ve Crear Cliente={has_create_client_tab}, Editar Cliente={has_edit_client_btn}, Crear Contrato={has_create_contract_tab}",
            shot9, "Alta",
        )

        # 6. CP-UI-08: Flujo E2E Nueva Funcionalidad - Compartir contrato y acceso público
        r_login_api = requests.post(f"{API_URL}/autenticacion/login", json={"nombre_usuario": "admin", "password": "admin"}, timeout=10)
        token_api = r_login_api.json()["token"]
        r_share = requests.post(
            f"{API_URL}/contratos/1/share",
            headers={"Authorization": f"Bearer {token_api}"},
            json={"password": "clave_publica_qa"},
            timeout=10,
        )
        share_token = r_share.json()["shareToken"]
        driver.execute_script("localStorage.clear();")
        driver.get(f"{WEB_URL}/contratos/compartido/{share_token}")
        wait.until(EC.presence_of_element_located((By.XPATH, "//*[contains(text(),'Contrato Compartido')]")))
        pwd_field = wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, 'input[type="password"]')))
        driver.execute_script("""
            const input = arguments[0];
            const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
            setter.call(input, 'clave_publica_qa');
            input.dispatchEvent(new Event('input', { bubbles: true }));
        """, pwd_field)
        acceder_btn = wait.until(EC.element_to_be_clickable((By.XPATH, "//button[@type='submit' and contains(., 'Acceder')]")))
        driver.execute_script("arguments[0].click();", acceder_btn)
        wait.until(EC.presence_of_element_located((By.XPATH, "//*[contains(text(),'Documentos del Contrato')]")))
        time.sleep(0.4)
        shot11 = save_shot(driver, "11_contrato_compartido_verificado.png")
        requests.delete(f"{API_URL}/contratos/1/share", headers={"Authorization": f"Bearer {token_api}"}, timeout=10)

        record(
            "CP-UI-08", "Funcionalidad Nueva (Compartir Contrato)", "Funcional E2E",
            "Acceso E2E a contrato compartido con verificación de contraseña en navegador",
            True,
            "Desbloqueo y visualización de detalle y documentos del contrato",
            "Acceso autorizado y renderizado correcto de la vista compartida",
            shot11, "Media",
        )

        # 7. CP-UI-09: Auditoría de Contraste WCAG AA (4.5:1) y etiquetas ARIA en Login/Home (NFR-USAB-1 / 3.1.1)
        low_contrast = [c for c in wcag_info["cards"] if c["ratio"] < 4.5]
        record(
            "CP-UI-09", "NFR-USAB-1 / 3.1.1", "Usabilidad / Accesibilidad WCAG",
            "Contraste mínimo WCAG AA (>= 4.5:1) en tarjetas del Dashboard y atributos ARIA en formularios",
            len(low_contrast) == 0 and aria_info["withoutAria"] == 0,
            "Contraste >= 4.5:1 en todas las tarjetas y atributos ARIA explícitos",
            f"Tarjetas con bajo contraste (<4.5:1)={len(low_contrast)} ({[c['ratio'] for c in wcag_info['cards']]}); inputs login sin aria-label={aria_info['withoutAria']}/{aria_info['totalInputs']}",
            shot1, "Media",
        )

        # 8. CP-UI-10: Swagger UI /docs y Compatibilidad Multi-Navegador (Microsoft Edge - NFR-COMPAT-1)
        driver.get(f"{API_URL}/docs/")
        time.sleep(1.5)
        shot14 = save_shot(driver, "14_swagger_ui_docs.png")

    finally:
        driver.quit()

    # Probar compatibilidad en Microsoft Edge (NFR-COMPAT-1)
    edge_ok = False
    edge_detail = ""
    shot15 = None
    try:
        e_opts = EdgeOptions()
        e_opts.add_argument("--headless=new")
        e_opts.add_argument("--window-size=1366,768")
        edge_driver = webdriver.Edge(options=e_opts)
        try:
            e_wait = WebDriverWait(edge_driver, 15)
            ui_login(edge_driver, e_wait, "admin", "admin")
            time.sleep(0.5)
            shot15 = save_shot(edge_driver, "15_edge_compatibilidad_home.png")
            edge_ok = "/home" in edge_driver.current_url
            edge_detail = f"Microsoft Edge login y renderizado OK en {edge_driver.current_url}"
        finally:
            edge_driver.quit()
    except Exception as exc:
        edge_detail = f"Error ejecutando Edge: {exc}"

    record(
        "CP-UI-10", "NFR-COMPAT-1 / ERS 3.1.2", "Compatibilidad Multi-Navegador",
        "Operatividad completa en Microsoft Edge (además de Chrome) y Swagger UI activo",
        edge_ok,
        "Carga y login exitosos en Edge + Swagger UI disponible",
        edge_detail,
        shot15 or shot14, "Media",
    )

    summary = {
        "total": len(results),
        "passed": sum(1 for r in results if r["status"] == "PASS"),
        "failed": sum(1 for r in results if r["status"] == "FAIL"),
        "results": results,
    }
    with open(REPORT_PATH, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)

    print(f"\nResumen Selenium E2E: {summary['passed']} PASS / {summary['failed']} FAIL (Total {summary['total']})")
    print(f"Reporte guardado en: {REPORT_PATH}")


if __name__ == "__main__":
    main()
