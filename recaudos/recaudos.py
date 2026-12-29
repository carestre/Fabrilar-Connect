from rutas_fabrilar import actual as carpeta_actual, presupuesto as carpeta_presupuesto
from pathlib import Path
from html import escape
import unicodedata
import re
from openpyxl import load_workbook

BASE = Path(__file__).resolve().parent
EMPRESAS = {"comercializadora": "COMERCIALIZADORA", "fabrilar": "FABRILAR"}
EXCLUIDOS = {"DIRECTO", "YEISON", "VENTA DEL ALMACEN"}
SIN_PRESUPUESTO = {"RI01": "RICO MEJIA SANDRO", "ES01": "ESCOBAR LENYS SERGIO DE JESUS"}


def es_jose_barrero(nombre):
    """Reconoce BARRERO/BARRERRO en el presupuesto, sin fijar importes."""
    tokens = normalizar(nombre).split()
    return "JOSE" in tokens and any(t.startswith("BARRER") for t in tokens)



def normalizar(valor):
    if valor is None:
        return ""
    texto = unicodedata.normalize("NFKD", str(valor).upper())
    return " ".join("".join(c for c in texto if not unicodedata.combining(c)).split())


def convertir_numero(valor):
    if valor is None or valor == "":
        return 0
    if isinstance(valor, (int, float)):
        return round(valor)
    texto = str(valor).strip().replace("$", "").replace(" ", "").replace(".", "").replace(",", "")
    if texto in ("", "-"):
        return 0
    return int(texto)


def formato(valor):
    return f"{valor:,.0f}".replace(",", ".")


def buscar_excel(carpeta):
    if not carpeta.is_dir():
        raise FileNotFoundError(f"No existe la carpeta {carpeta}")
    archivos = [a for a in carpeta.iterdir() if a.suffix.lower() == ".xlsx" and not a.name.startswith("~$")]
    if len(archivos) != 1:
        raise ValueError(f"La carpeta {carpeta} debe contener un único Excel vigente. Encontrados: {len(archivos)}")
    return archivos[0]


def nombre_presupuesto(nombre):
    nombre = normalizar(nombre)
    return "DILMA" if nombre == "ALMACEN" else nombre


def excluido(nombre, codigo=""):
    nombre, codigo = normalizar(nombre), normalizar(codigo)
    return codigo in ("DI01", "DI03") or nombre in EXCLUIDOS or "YEISON" in nombre


def leer_presupuestos():
    archivo = buscar_excel(carpeta_presupuesto())
    libro = load_workbook(archivo, read_only=True, data_only=True)
    presupuestos = {empresa: {} for empresa in EMPRESAS}
    anios, encontrados = set(), set()
    excluidos_presupuesto = {empresa: {} for empresa in EMPRESAS}
    try:
        for hoja in libro:
            filas = list(hoja.iter_rows(values_only=True))
            for indice, fila in enumerate(filas):
                for columna, celda in enumerate(fila):
                    titulo = normalizar(celda)
                    if "BIMESTRE" not in titulo:
                        continue
                    coincidencia = re.search(r"20\d{2}", titulo)
                    if not coincidencia:
                        continue
                    if "COMERCIAL" in titulo:
                        empresa = "comercializadora"
                    elif "FABRILAR" in titulo:
                        empresa = "fabrilar"
                    else:
                        continue
                    if empresa in encontrados:
                        continue
                    encontrados.add(empresa)
                    anios.add(int(coincidencia.group()))
                    for siguiente in filas[indice + 1:]:
                        if columna >= len(siguiente):
                            break
                        nombre = normalizar(siguiente[columna])
                        if nombre == "TOTAL":
                            break
                        if not nombre or excluido(nombre) or columna + 1 >= len(siguiente):
                            continue
                        try:
                            valor = convertir_numero(siguiente[columna + 1])
                        except (ValueError, TypeError):
                            continue
                        if valor == 0:
                            continue
                        if empresa == "fabrilar" and es_jose_barrero(nombre):
                            excluidos_presupuesto[empresa][nombre] = (
                                excluidos_presupuesto[empresa].get(nombre, 0) + valor
                            )
                            continue
                        vendedor = nombre_presupuesto(nombre)
                        datos = presupuestos[empresa]
                        datos[vendedor] = datos.get(vendedor, 0) + valor
    finally:
        libro.close()
    if encontrados != set(EMPRESAS):
        raise ValueError("No se encontraron los presupuestos de ambas empresas.")
    if len(anios) != 1:
        raise ValueError("El presupuesto no tiene un año único.")
    return presupuestos, anios.pop(), excluidos_presupuesto


def leer_recaudos(empresa):
    archivo = buscar_excel(carpeta_actual("recaudos", empresa))
    libro = load_workbook(archivo, read_only=True, data_only=True)
    datos, periodos = {}, set()
    try:
        filas = libro.active.iter_rows(values_only=True)
        columnas = None
        for fila in filas:
            nombres = [normalizar(v) for v in fila]
            if all(t in nombres for t in ("VEND", "RECAUDOS MES", "RECAUDO MES ANT")):
                columnas = {nombre: pos for pos, nombre in enumerate(nombres)}
                break
        if columnas is None:
            raise ValueError(f"No se encontraron encabezados en {empresa}")
        for fila in filas:
            codigo = normalizar(fila[columnas["VEND"]])
            if not codigo or codigo.startswith("TOTALES"):
                continue
            nombre = normalizar(fila[columnas["NOMBRE VENDEDOR"]])
            if excluido(nombre, codigo):
                continue
            anio, mes = fila[columnas["ANO"]], fila[columnas["MES"]]
            if not (isinstance(anio, (int, float)) and isinstance(mes, (int, float))):
                continue
            periodos.add((int(anio), int(mes)))
            anterior = convertir_numero(fila[columnas["RECAUDO MES ANT"]])
            corriente = convertir_numero(fila[columnas["RECAUDOS MES"]])
            if codigo not in datos:
                datos[codigo] = {"nombre": nombre, "anterior": 0, "corriente": 0}
            datos[codigo]["anterior"] += anterior
            datos[codigo]["corriente"] += corriente
    finally:
        libro.close()
    if len(periodos) != 1:
        raise ValueError(f"Periodos inconsistentes: {empresa}")
    return datos, periodos.pop()


def palabras(nombre):
    excluir = {"JOSE", "DE", "DEL", "LA", "LAS", "LOS", "Y", "SAS", "SA"}
    return [p for p in normalizar(nombre).split() if len(p) >= 4 and p not in excluir]


def buscar_equivalencia(nombre, presupuestos):
    nombre = normalizar(nombre)
    if "DILMA" in nombre and "DILMA" in presupuestos:
        return "DILMA"
    if nombre in presupuestos:
        return nombre
    tokens, coincidencias = palabras(nombre), []
    if not tokens:
        return None
    for candidato in presupuestos:
        partes = palabras(candidato)
        if partes and all(any(a == b or (len(a) >= 5 and len(b) >= 5 and a[:5] == b[:5]) for b in tokens) for a in partes):
            coincidencias.append(candidato)
    return coincidencias[0] if len(coincidencias) == 1 else None


def calcular_datos():
    presupuestos, anio_presupuesto, excluidos_presupuesto = leer_presupuestos()
    resultados, totales, periodos = {}, {}, set()
    for empresa in EMPRESAS:
        presupuesto = presupuestos[empresa]
        recaudos, periodo = leer_recaudos(empresa)
        periodos.add(periodo)
        registros = {nombre: {"nombre": nombre, "presupuesto": valor, "anterior": 0, "corriente": 0,
                              "codigo": "", "revision": False, "sin_presupuesto": False}
                     for nombre, valor in presupuesto.items()}
        # Ambos se presentan para conciliación, pero no se suman a los resultados operativos.
        for codigo, nombre in SIN_PRESUPUESTO.items():
            registros["SIN_PRESUPUESTO_" + codigo] = {
                "nombre": nombre, "presupuesto": 0, "anterior": 0, "corriente": 0,
                "codigo": codigo, "revision": False, "sin_presupuesto": True
            }
        for codigo, datos in recaudos.items():
            # BA01 es Jose Barrero: sin presupuesto operativo.
            # Su recaudo queda visible para conciliacion, no en el total operativo.
            if empresa == "fabrilar" and (codigo == "BA01" or es_jose_barrero(datos["nombre"])):
                clave = "SIN_PRESUPUESTO_BA01"
                if clave not in registros:
                    registros[clave] = {
                        "nombre": datos["nombre"] or "BARRERO JOSE",
                        "presupuesto": 0, "anterior": 0, "corriente": 0,
                        "codigo": codigo, "revision": False, "sin_presupuesto": True
                    }
                registro = registros[clave]
            elif codigo in SIN_PRESUPUESTO:
                registro = registros["SIN_PRESUPUESTO_" + codigo]
                registro["nombre"] = datos["nombre"] or registro["nombre"]
            else:
                equivalencia = buscar_equivalencia(datos["nombre"], presupuesto)
                if equivalencia is None:
                    identificador = "REVISAR " + codigo
                    registros[identificador] = {
                        "nombre": datos["nombre"], "presupuesto": 0, "anterior": 0, "corriente": 0,
                        "codigo": codigo, "revision": True, "sin_presupuesto": False
                    }
                    registro = registros[identificador]
                else:
                    registro = registros[equivalencia]
            registro["anterior"] += datos["anterior"]
            registro["corriente"] += datos["corriente"]
            registro["codigo"] = codigo
        resultados[empresa] = list(registros.values())
        operativos = [r for r in registros.values() if not r["sin_presupuesto"]]
        conciliacion = [r for r in registros.values() if r["sin_presupuesto"]]
        totales[empresa] = {
            "presupuesto": sum(r["presupuesto"] for r in operativos),
            "anterior": sum(r["anterior"] for r in operativos),
            "corriente": sum(r["corriente"] for r in operativos),
            "conciliacion_anterior": sum(r["anterior"] for r in conciliacion),
            "conciliacion_corriente": sum(r["corriente"] for r in conciliacion),
            "presupuesto_excluido": sum(excluidos_presupuesto[empresa].values()),
            "presupuesto_original": sum(r["presupuesto"] for r in operativos)
                                    + sum(excluidos_presupuesto[empresa].values())
        }
    if len(periodos) != 1:
        raise ValueError("Los informes tienen periodos diferentes.")
    anio, mes = periodos.pop()
    if anio != anio_presupuesto:
        raise ValueError("El año de los recaudos no coincide con el presupuesto.")
    if mes != 12:
        raise ValueError("El presupuesto es bimestral NOV/DIC. Se requiere el informe de diciembre.")
    return resultados, totales, anio


def porcentaje(presupuesto, recaudo):
    return recaudo * 100 / presupuesto if presupuesto > 0 else None


def indicador(presupuesto, recaudo):
    valor = porcentaje(presupuesto, recaudo)
    if valor is None:
        return "➖"
    if valor >= 100:
        return "👍"
    return "🚀" if valor > 60 else "👎"


def texto_porcentaje(presupuesto, recaudo):
    valor = porcentaje(presupuesto, recaudo)
    return "N/A ➖" if valor is None else f"{valor:.2f}".replace(".", ",") + "% " + indicador(presupuesto, recaudo)


def falta_por_recaudar(presupuesto, recaudo):
    return presupuesto - recaudo if presupuesto > 0 else None


def texto_faltante(presupuesto, recaudo):
    faltante = falta_por_recaudar(presupuesto, recaudo)
    return "N/A" if faltante is None else formato(faltante)


ESTILOS_RECAUDOS = """
<style>
.recaudos-corregidos {width:100%;max-width:100%;font-family:Arial,sans-serif}
.recaudos-corregidos .contenedor {width:100%;max-width:100%;overflow-x:auto;margin-bottom:22px}
.recaudos-corregidos .tabla-recaudos {width:100%!important;min-width:1080px;table-layout:fixed!important;border-collapse:collapse;font-size:12px;background:white}
.recaudos-corregidos .tabla-recaudos th,.recaudos-corregidos .tabla-recaudos td {border:1px solid #aab6c4;padding:6px 5px}
.recaudos-corregidos .tabla-recaudos thead th {background:#003366;color:white;text-align:center;white-space:normal}
.recaudos-corregidos .tabla-recaudos th:first-child,.recaudos-corregidos .tabla-recaudos td:first-child {width:12%!important;text-align:left;white-space:normal;overflow-wrap:anywhere}
.recaudos-corregidos .tabla-recaudos td:not(:first-child) {text-align:right;white-space:nowrap}
.recaudos-corregidos .tabla-recaudos tbody tr:nth-child(even) {background:#edf2f7}
.recaudos-corregidos .tabla-recaudos tr.fila-total td {background:#dceaf5;font-weight:bold}
.recaudos-corregidos .pendiente {font-weight:bold}
.recaudos-corregidos .sin-presupuesto td {background:#fff8e8}
</style>
"""


def encabezado_tabla():
    anchos = [12, 16, 13, 13, 16, 17, 13]
    columnas = "".join(f'<col style="width:{valor}%">' for valor in anchos)
    return ('<div class="contenedor"><table class="tabla-recaudos"><colgroup>' + columnas +
            '</colgroup><thead><tr><th>Vendedor / Empresa</th><th>Presupuesto</th>'
            '<th>Mes anterior</th><th>Mes corriente</th><th>Total recaudado</th>'
            '<th>Falta por recaudar</th><th>Cumplimiento</th></tr></thead><tbody>')


def fila_html(nombre, presupuesto, anterior, corriente, es_total=False, revision=False, sin_presupuesto=False):
    acumulado = anterior + corriente
    nombre = escape(str(nombre))
    if revision:
        nombre += " ⚠️ REVISAR"
    if sin_presupuesto:
        nombre += " (sin presupuesto)"
    presupuesto_texto = formato(presupuesto) if presupuesto > 0 else "Sin presupuesto"
    clase = ' class="fila-total"' if es_total else (' class="sin-presupuesto"' if sin_presupuesto else '')
    return (f'<tr{clase}><td>{nombre}</td><td>{presupuesto_texto}</td>'
            f'<td>{formato(anterior)}</td><td>{formato(corriente)}</td><td>{formato(acumulado)}</td>'
            f'<td class="pendiente">{texto_faltante(presupuesto, acumulado)}</td>'
            f'<td>{texto_porcentaje(presupuesto, acumulado)}</td></tr>')


def generar_tabla(nombre_empresa, registros, totales):
    html = '<h3>' + escape(nombre_empresa) + '</h3>' + encabezado_tabla()
    for registro in registros:
        html += fila_html(registro["nombre"], registro["presupuesto"], registro["anterior"],
                         registro["corriente"], revision=registro["revision"],
                         sin_presupuesto=registro["sin_presupuesto"])
    html += fila_html("TOTAL OPERATIVO", totales["presupuesto"], totales["anterior"],
                     totales["corriente"], es_total=True)
    html += '</tbody></table></div>'
    html += (f'<p>Presupuesto original: <b>{formato(totales["presupuesto_original"])}</b> | '
             f'Exclusión José Barrero: <b>{formato(totales["presupuesto_excluido"])}</b> | '
             f'Presupuesto operativo: <b>{formato(totales["presupuesto"])}</b></p>')
    html += ('<p>RI01, ES01 y BA01 (Fabrilar): importes reales visibles para conciliación, '
             'excluidos del total operativo y sin comparación presupuestaria.</p>')
    return html


def generar_resumen(totales):
    html = '<h3>RESUMEN GENERAL DEL GRUPO</h3>' + encabezado_tabla()
    grupo = {"presupuesto": 0, "anterior": 0, "corriente": 0}
    for empresa, nombre in EMPRESAS.items():
        total = totales[empresa]
        html += fila_html(nombre, total["presupuesto"], total["anterior"], total["corriente"])
        for clave in grupo:
            grupo[clave] += total[clave]
    html += fila_html("GRUPO", grupo["presupuesto"], grupo["anterior"], grupo["corriente"], es_total=True)
    html += '</tbody></table></div>'
    original = sum(t["presupuesto_original"] for t in totales.values())
    exclusion = sum(t["presupuesto_excluido"] for t in totales.values())
    html += (f'<p><b>Presupuesto original del grupo:</b> {formato(original)} | '
             f'<b>José Barrero excluido:</b> {formato(exclusion)} | '
             f'<b>Presupuesto operativo:</b> {formato(grupo["presupuesto"])}</p>')
    return html


def consultar_recaudos():
    resultados, totales, anio = calcular_datos()
    html = (ESTILOS_RECAUDOS + '<section class="recaudos-corregidos">'
            + f'<h2>RECAUDOS NOVIEMBRE-DICIEMBRE {anio}</h2>'
            + '<p>👎 Hasta 60% | 🚀 Más de 60% | 👍 100% o más | ➖ Sin presupuesto</p>')
    for empresa, nombre in EMPRESAS.items():
        html += generar_tabla(nombre, resultados[empresa], totales[empresa])
    return html + generar_resumen(totales) + '</section>'


if __name__ == "__main__":
    try:
        resultados, totales, anio = calcular_datos()
        print("\nRECAUDOS BIMESTRE NOV/DIC", anio)
        for empresa, nombre in EMPRESAS.items():
            total = totales[empresa]
            recaudado = total["anterior"] + total["corriente"]
            print("\n", nombre)
            print("PRESUPUESTO ORIGINAL:", formato(total["presupuesto_original"]))
            print("JOSE BARRERO EXCLUIDO:", formato(total["presupuesto_excluido"]))
            print("PRESUPUESTO OPERATIVO:", formato(total["presupuesto"]))
            print("MES ANTERIOR:", formato(total["anterior"]))
            print("MES CORRIENTE:", formato(total["corriente"]))
            print("TOTAL RECAUDADO OPERATIVO:", formato(recaudado))
            print("FALTA POR RECAUDAR:", texto_faltante(total["presupuesto"], recaudado))
            print("CUMPLIMIENTO:", texto_porcentaje(total["presupuesto"], recaudado))
            print("RECAUDOS SIN PRESUPUESTO (fuera del total operativo):")
            for registro in resultados[empresa]:
                if registro["sin_presupuesto"]:
                    print(registro["codigo"], registro["nombre"],
                          "presupuesto 0; recaudado", formato(registro["anterior"] + registro["corriente"]),
                          "cumplimiento N/A")
            pendientes = [r for r in resultados[empresa] if r["revision"]]
            if pendientes:
                print("VENDEDORES POR REVISAR:")
                for registro in pendientes:
                    print(registro["codigo"], registro["nombre"])
        presupuesto_grupo = sum(t["presupuesto"] for t in totales.values())
        recaudo_grupo = sum(t["anterior"] + t["corriente"] for t in totales.values())
        print("\nGRUPO")
        print("PRESUPUESTO ORIGINAL:", formato(sum(t["presupuesto_original"] for t in totales.values())))
        print("JOSE BARRERO EXCLUIDO:", formato(sum(t["presupuesto_excluido"] for t in totales.values())))
        print("PRESUPUESTO OPERATIVO:", formato(presupuesto_grupo))
        print("RECAUDADO OPERATIVO:", formato(recaudo_grupo))
        print("FALTA POR RECAUDAR:", texto_faltante(presupuesto_grupo, recaudo_grupo))
        print("CUMPLIMIENTO:", texto_porcentaje(presupuesto_grupo, recaudo_grupo))
    except Exception as error:
        print("\nERROR EN RECAUDOS:", error)
    input("\nPulse ENTER para terminar...")
