"""
Vigila cupos DIAN: Persona Natural > Video Atención > Devoluciones.
Solo avisa (WhatsApp y/o correo). No llena datos ni reserva.

Instalar:   pip install playwright requests
            playwright install chromium
Probar:     python bot_citas_dian.py --probar-aviso
Ver pasos:  python bot_citas_dian.py --ver
Vigilar:    python bot_citas_dian.py
"""
import os, random, re, smtplib, sys, time
from datetime import datetime
from email.message import EmailMessage

import requests
from playwright.sync_api import sync_playwright

URL = "https://agendamiento.dian.gov.co/"
MINUTOS = 5  # no bajes de esto: el portal puede bloquearte

# WhatsApp (CallMeBot): ver instrucciones en callmebot.com
WA_TELEFONO = os.getenv("WA_TELEFONO", "")   # ej: +573001234567
WA_APIKEY = os.getenv("WA_APIKEY", "")
# Correo (Gmail con "contraseña de aplicación")
CORREO = os.getenv("CORREO", "")
CORREO_CLAVE = os.getenv("CORREO_CLAVE", "")

PASOS = [r"Agendar\s*cita", r"Persona\s*Natural",
         r"Video\s*-?\s*atenci[oó]n", r"Devoluciones"]
SIN_CUPO = re.compile(r"No se encontraron", re.I)
CON_CUPO = re.compile(r"devoluci[oó]n y/o compensaci[oó]n", re.I)


def avisar(texto):
    print(texto)
    if WA_TELEFONO and WA_APIKEY:
        try:
            r = requests.get("https://api.callmebot.com/whatsapp.php", timeout=30,
                             params={"phone": WA_TELEFONO, "text": texto, "apikey": WA_APIKEY})
            print("WhatsApp:", r.status_code)
        except requests.RequestException as e:
            print("Falló WhatsApp:", type(e).__name__)
    if CORREO and CORREO_CLAVE:
        try:
            m = EmailMessage()
            m["Subject"], m["From"], m["To"] = "Aviso cita DIAN", CORREO, CORREO
            m.set_content(texto)
            with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as s:
                s.login(CORREO, CORREO_CLAVE)
                s.send_message(m)
            print("Correo enviado")
        except (OSError, smtplib.SMTPException) as e:
            print("Falló correo:", e)


def revisar(navegador, ver=False):
    """Devuelve 'hay', 'no_hay', 'bloqueado' o 'duda'."""
    pagina = navegador.new_page()
    try:
        resp = pagina.goto(URL, wait_until="networkidle", timeout=60000)
        if resp and resp.status in (403, 429):
            return "bloqueado"
        for paso in PASOS:
            print("Paso:", paso, flush=True)
            pagina.get_by_text(re.compile(paso, re.I)).locator("visible=true").first.click(timeout=20000)
            pagina.wait_for_timeout(2000)
        pagina.wait_for_timeout(5000)
        texto = pagina.inner_text("body")
        if SIN_CUPO.search(texto):
            return "no_hay"
        if CON_CUPO.search(texto):
            return "hay"
        pagina.screenshot(path="duda.png", full_page=True)
        return "duda"
    except Exception as e:
        print("Error:", str(e).splitlines()[0])
        try:
            pagina.screenshot(path="duda.png", full_page=True)
        except Exception:
            pass
        return "duda"
    finally:
        if ver:
            input("Revisa la ventana y presiona Enter para cerrar...")
        pagina.close()


def main():
    if "--probar-aviso" in sys.argv:
        avisar(f"Prueba del bot DIAN. Link: {URL}")
        return
    ver = "--ver" in sys.argv
    avisado, dudas = False, 0
    with sync_playwright() as p:
        navegador = p.chromium.launch(headless=not ver, slow_mo=500 if ver else 0)
        una_vez = "--una-vez" in sys.argv  # modo nube
        while True:
            estado = revisar(navegador, ver)
            print(datetime.now().strftime("%d/%m %H:%M:%S"), estado)
            if ver:
                break
            if estado == "hay" and not avisado:
                avisar("HAY CITA DIAN - Devoluciones por video atención.\n"
                       f"Entra ya: {URL}\n"
                       "Ruta: Agendar cita > Persona Natural > Video Atención > Devoluciones")
                avisado = True
            elif estado == "no_hay":
                avisado = False
            dudas = dudas + 1 if estado == "duda" else 0
            if dudas == 5:
                avisar("El bot DIAN lleva 5 revisiones sin poder leer el portal. Revisa duda.png")
            if una_vez:
                if estado in ("duda", "bloqueado"):
                    sys.exit(1)  # GitHub marca la corrida como fallida
                break
            espera = 60 if estado == "bloqueado" else MINUTOS
            time.sleep(espera * 60 + random.randint(0, 45))


if __name__ == "__main__":
    main()
