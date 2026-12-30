# Fabrilar Connect - Cartera por vendedor
# Lectura con cache por contenido SHA-256; conserva bandas y validaciones.
from pathlib import Path
from pypdf import PdfReader
from decimal import Decimal
from statistics import median
from datetime import date
from functools import lru_cache
import hashlib
import re
import unicodedata
from rutas_fabrilar import actual as carpeta_actual

VENDEDOR = re.compile(r"\bVEND:\s*([A-Z]{2}\d{2})\s+(.+?)(?=\s+TODO X VENDEDOR|\s+POR VENDEDOR|$)", re.I)
CLIENTE = re.compile(r"^\s*([A-Z][A-Z .&'\-]{0,8}\d{4})\s+(.+?)\s+(?:[A-Z]\s+)?N\.?\s*I\.?\s*T\.?\s*/\s*C\.?\s*C\.?", re.I)
FACTURA = re.compile(r"^\s*(\d{6})\s+\d{2}\s+([A-Z]{2}\d{2})\s+COP\b", re.I)
DINERO = re.compile(r"-?\d[\d,]*\.\d{2}")
FECHA = re.compile(r"\bFECHA\s+(\d{2})/(\d{2})/(\d{2})", re.I)
PAGINA = re.compile(r"\bPAGINA\s+(\d+)", re.I)
PERIODOS = ["POR VENCER", "30 DIAS", "60 DIAS", "90 DIAS", "120 DIAS", "ANTERIOR"]
CERO = Decimal("0.00")

def normalizar(texto):
    texto = unicodedata.normalize("NFD", str(texto).upper().strip())
    return " ".join("".join(c for c in texto if unicodedata.category(c) != "Mn").split())

def localizar_pdf(empresa):
    if empresa not in ("comercializadora", "fabrilar"):
        raise ValueError("EMPRESA NO VALIDA")
    carpeta = carpeta_actual("cartera", empresa)
    if not carpeta.is_dir():
        raise FileNotFoundError("NO EXISTE CARPETA " + str(carpeta))
    archivos = [p for p in carpeta.iterdir() if p.is_file() and p.suffix.lower() == ".pdf"]
    if len(archivos) != 1:
        raise ValueError("SE NECESITA UN SOLO PDF VIGENTE EN " + str(carpeta))
    return archivos[0]

def huella_pdf(archivo):
    h = hashlib.sha256()
    with archivo.open("rb") as f:
        for bloque in iter(lambda: f.read(1024 * 1024), b""):
            h.update(bloque)
    return h.hexdigest()

@lru_cache(maxsize=4)
def _extraer_pdf(ruta, huella):
    pdf = PdfReader(ruta)
    bloques = []
    for indice, pagina in enumerate(pdf.pages):
        texto = pagina.extract_text(extraction_mode="layout") or ""
        numero = PAGINA.search("\n".join(texto.splitlines()[:7]))
        bloques.append((int(numero.group(1)) if numero else None, indice, texto))
    numeros = [n for n, _, _ in bloques if n is not None]
    if len(numeros) > 1 and numeros[0] > numeros[-1]:
        bloques.reverse()
    elif len(numeros) == len(bloques) and len(set(numeros)) == len(bloques):
        bloques.sort(key=lambda x: x[0])
    return tuple(texto for _, _, texto in bloques)

def leer_pdf(empresa):
    archivo = localizar_pdf(empresa)
    return _extraer_pdf(str(archivo.resolve()), huella_pdf(archivo))

def preparar(paginas):
    muestras = []
    corte = None
    for pagina in paginas:
        for linea in pagina.splitlines():
            if corte is None:
                fecha = FECHA.search(linea)
                if fecha:
                    a, m, d = map(int, fecha.groups())
                    corte = date(2000 + a, m, d)
            if re.match(r"^\s*(?:TOTAL|SUBTOTAL)\s+EDADES\b", linea, re.I):
                numeros = list(DINERO.finditer(linea))
                if len(numeros) == 7:
                    posiciones = [m.end() for m in numeros[1:]]
                    if all(14 <= b-a <= 22 for a, b in zip(posiciones, posiciones[1:])):
                        muestras.append(posiciones)
    if not muestras or corte is None:
        raise ValueError("NO SE RECONOCEN LAS BANDAS O FECHA DEL PDF")
    columnas = [int(median(fila[i] for fila in muestras)) for i in range(6)]
    return columnas, corte

def separar_subtotal(linea, columnas):
    numeros = list(DINERO.finditer(linea))
    if not numeros:
        return None, None, "SUBTOTAL SIN CIFRAS"
    total = Decimal(numeros[0].group().replace(",", ""))
    bandas = [CERO] * 6
    ocupadas = set()
    for numero in numeros[1:]:
        distancias = [abs(numero.end()-x) for x in columnas]
        indice = distancias.index(min(distancias))
        if distancias[indice] > 2 or indice in ocupadas:
            return total, None, "NO SE RECONOCE POSICION DE IMPORTE"
        bandas[indice] = Decimal(numero.group().replace(",", ""))
        ocupadas.add(indice)
    if sum(bandas) != total:
        return total, None, "LAS BANDAS NO SUMAN EL TOTAL"
    return total, bandas, None

@lru_cache(maxsize=4)
def _procesar_vendedores(ruta, huella):
    paginas = _extraer_pdf(ruta, huella)
    columnas, corte = preparar(paginas)
    datos = {}
    activo = None
    for pagina in paginas:
        for original in pagina.splitlines():
            linea = " ".join(original.split())
            cabecera = VENDEDOR.search(linea)
            if cabecera:
                activo = cabecera.group(1).upper()
                datos.setdefault(activo, {
                    "codigo": activo, "nombre": cabecera.group(2).strip(),
                    "clientes": set(), "facturas": set(), "total": None,
                    "bandas": None, "corte": corte, "error": None
                })
                continue
            if activo is None:
                continue
            vendedor = datos[activo]
            if re.match(r"^SUBTOTAL\s+EDADES\b", linea, re.I):
                total, bandas, error = separar_subtotal(original, columnas)
                if vendedor["total"] is not None and vendedor["total"] != total:
                    error = "SUBTOTALES DISTINTOS PARA EL MISMO VENDEDOR"
                    bandas = None
                vendedor.update(total=total, bandas=bandas, error=error)
                activo = None
                continue
            cliente = CLIENTE.match(linea)
            if cliente:
                vendedor["clientes"].add(" ".join(cliente.group(1).split()))
            factura = FACTURA.match(linea)
            if factura:
                vendedor["facturas"].add((factura.group(1), factura.group(2).upper()))
    return datos

def leer_vendedores(empresa="comercializadora"):
    archivo = localizar_pdf(empresa)
    return _procesar_vendedores(str(archivo.resolve()), huella_pdf(archivo))

def consultar_vendedor(busqueda):
    clave = normalizar(busqueda)
    if not clave:
        return "ESCRIBA UN VENDEDOR"
    empresas = ("comercializadora", "fabrilar")
    resultados = {}
    errores = []
    for empresa in empresas:
        try:
            vendedores = leer_vendedores(empresa)
        except (ValueError, FileNotFoundError, OSError) as error:
            errores.append(empresa.upper() + ": " + str(error))
            continue
        encontrados = [datos for datos in vendedores.values()
                      if clave in normalizar(datos["codigo"]) or clave in normalizar(datos["nombre"])]
        if len(encontrados) > 1:
            return "VARIOS VENDEDORES EN " + empresa.upper() + ": " + ", ".join(d["codigo"] for d in encontrados)
        if encontrados:
            resultados[empresa] = encontrados[0]
    if not resultados:
        return "VENDEDOR NO ENCONTRADO\n" + "\n".join(errores)
    codigos = {datos["codigo"] for datos in resultados.values()}
    distintos = len(codigos) > 1
    salida = []
    suma = [CERO] * 6
    consolidar = len(resultados) == 2 and not errores and not distintos
    for empresa in empresas:
        salida.append("\n=== " + empresa.upper() + " ===")
        if empresa not in resultados:
            salida.append("SIN REGISTRO PARA ESTE VENDEDOR")
            consolidar = False
            continue
        datos = resultados[empresa]
        salida.extend([
            "VENDEDOR: " + datos["nombre"],
            "CODIGO: " + datos["codigo"],
            "CLIENTES: " + str(len(datos["clientes"])),
            "FACTURAS: " + str(len(datos["facturas"])),
            "CORTE: " + datos["corte"].strftime("%d/%m/%Y")
        ])
        if datos["error"] or datos["bandas"] is None:
            salida.append("DESGLOSE NO VALIDADO: " + str(datos["error"]))
            consolidar = False
            continue
        for periodo, importe in zip(PERIODOS, datos["bandas"]):
            salida.append(periodo + ": ${:,.2f}".format(importe))
        salida.append("TOTAL: ${:,.2f}".format(datos["total"]))
        suma = [anterior + actual for anterior, actual in zip(suma, datos["bandas"])]
    salida.append("\n=== CONSOLIDADO ===")
    if distintos:
        salida.append("VENDEDORES CON CODIGOS DIFERENTES. RESULTADOS SEPARADOS POR EMPRESA; NO SE CONSOLIDAN.")
    if consolidar:
        for periodo, importe in zip(PERIODOS, suma):
            salida.append(periodo + ": ${:,.2f}".format(importe))
        salida.append("TOTAL GRUPO: ${:,.2f}".format(sum(suma)))
        cortes = {datos["corte"] for datos in resultados.values()}
        if len(cortes) > 1:
            salida.append("AVISO: FECHAS DE CORTE DIFERENTES")
    else:
        salida.append("PENDIENTE DE VALIDAR AMBAS EMPRESAS")
    salida += errores
    return "\n".join(salida)

if __name__ == "__main__":
    while True:
        consulta = input("\nVendedor (SALIR para terminar): ").strip()
        if normalizar(consulta) == "SALIR":
            break
        print(consultar_vendedor(consulta))
