# Ajuste puntual y reversible del motor oficial cartera/cliente.py.
# No altera reglas comerciales ni estructura de resultados.
from pathlib import Path
import shutil

objetivo = Path(__file__).resolve().parent / "cartera" / "cliente.py"
if not objetivo.is_file():
    raise SystemExit("No se encontro cartera/cliente.py junto a este ajustador. No se cambio nada.")
texto = objetivo.read_text(encoding="utf-8-sig")
if "def _leer_clientes_cache(" in texto:
    raise SystemExit("El motor ya contiene este ajuste. No se cambio nada.")
if texto.count("def leer_clientes(empresa):") != 1 or texto.count("def localizar(") != 1:
    raise SystemExit("Version del motor no reconocida. No se cambio nada.")
if "from rutas_fabrilar import actual as carpeta_actual" not in texto:
    raise SystemExit("Falta la configuracion de rutas esperada. No se cambio nada.")
respaldo = objetivo.with_name("cliente.py.respaldo_antes_cache")
if respaldo.exists():
    raise SystemExit("Ya existe un respaldo de esta operacion. No se cambio nada.")
texto = texto.replace("def leer_clientes(empresa):", "def _leer_clientes_sin_cache(empresa):", 1)
seccion = """
from functools import lru_cache

@lru_cache(maxsize=4)
def _leer_clientes_cache(empresa, ruta, tamano, modificacion_ns):
    return _leer_clientes_sin_cache(empresa)

def leer_clientes(empresa):
    if empresa not in ("comercializadora", "fabrilar"):
        raise ValueError("EMPRESA NO VALIDA")
    carpeta = carpeta_actual("cartera", empresa)
    if not carpeta.is_dir():
        raise FileNotFoundError(str(carpeta))
    archivos = [p for p in carpeta.iterdir() if p.is_file() and p.suffix.lower() == ".pdf"]
    if len(archivos) != 1:
        raise ValueError("DEBE HABER UN SOLO PDF VIGENTE EN " + str(carpeta))
    archivo = archivos[0]
    estado = archivo.stat()
    return _leer_clientes_cache(empresa, str(archivo.resolve()), estado.st_size, estado.st_mtime_ns)

"""
texto = texto.replace("def localizar(", seccion + "def localizar(", 1)
compile(texto, str(objetivo), "exec")
shutil.copy2(objetivo, respaldo)
objetivo.write_text(texto, encoding="utf-8")
print("ACTUALIZADO:", objetivo)
print("RESPALDO:", respaldo)
print("No se han procesado ni cambiado los PDF.")
