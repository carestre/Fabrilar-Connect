from rutas_fabrilar import actual as carpeta_actual
from pathlib import Path
from pypdf import PdfReader
from decimal import Decimal
from statistics import median
from datetime import date
import re
import unicodedata


VENDEDOR = re.compile(
    r"\bVEND:\s*([A-Z]{2}\d{2})\s+(.+?)"
    r"(?=\s+TODO X VENDEDOR|\s+POR VENDEDOR|$)",
    re.I
)

CLIENTE = re.compile(
    r"^\s*([A-Z][A-Z .&'\-]{0,8}\d{4})\s+"
    r"(.+?)\s+(?:[A-Z]\s+)?"
    r"N\.?\s*I\.?\s*T\.?\s*/\s*C\.?\s*C\.?",
    re.I
)

FACTURA = re.compile(
    r"^\s*(\d{6})\s+\d{2}\s+"
    r"([A-Z]{2}\d{2})\s+COP\b",
    re.I
)

DINERO = re.compile(r"-?\d[\d,]*\.\d{2}")

FECHA = re.compile(
    r"\bFECHA\s+(\d{2})/(\d{2})/(\d{2})",
    re.I
)

PAGINA = re.compile(
    r"\bPAGINA\s+(\d+)",
    re.I
)

PERIODOS = [
    "POR VENCER",
    "30 DIAS",
    "60 DIAS",
    "90 DIAS",
    "120 DIAS",
    "ANTERIOR"
]

CERO = Decimal("0.00")


def normalizar(texto):
    texto = unicodedata.normalize(
        "NFD", str(texto).upper().strip()
    )
    return " ".join(
        "".join(
            c for c in texto
            if unicodedata.category(c) != "Mn"
        ).split()
    )


def leer_pdf(empresa):
    carpeta = (
        carpeta_actual("cartera", empresa)
    )

    if not carpeta.is_dir():
        raise FileNotFoundError(
            "NO EXISTE CARPETA " + str(carpeta)
        )

    archivos = [
        p for p in carpeta.iterdir()
        if p.is_file() and p.suffix.lower() == ".pdf"
    ]

    if len(archivos) != 1:
        raise ValueError(
            "SE NECESITA UN SOLO PDF VIGENTE EN "
            + str(carpeta)
        )

    pdf = PdfReader(str(archivos[0]))
    bloques = []

    for indice, pagina in enumerate(pdf.pages):
        texto = (
            pagina.extract_text(
                extraction_mode="layout"
            ) or ""
        )

        numero = PAGINA.search(
            "\n".join(texto.splitlines()[:7])
        )

        bloques.append((
            int(numero.group(1)) if numero else None,
            indice,
            texto
        ))

    numeros = [
        n for n, i, texto in bloques
        if n is not None
    ]

    if len(numeros) > 1 and numeros[0] > numeros[-1]:
        bloques.reverse()

    elif (
        len(numeros) == len(bloques)
        and len(set(numeros)) == len(bloques)
    ):
        bloques.sort(key=lambda x: x[0])

    return [
        texto for n, i, texto in bloques
    ]


def preparar(paginas):
    muestras = []
    corte = None

    for pagina in paginas:
        for linea in pagina.splitlines():

            if corte is None:
                fecha = FECHA.search(linea)

                if fecha:
                    a, m, d = map(
                        int, fecha.groups()
                    )
                    corte = date(2000 + a, m, d)

            if re.match(
                r"^\s*(?:TOTAL|SUBTOTAL)\s+EDADES\b",
                linea,
                re.I
            ):
                numeros = list(DINERO.finditer(linea))

                if len(numeros) == 7:
                    posiciones = [
                        m.end() for m in numeros[1:]
                    ]

                    if all(
                        14 <= b - a <= 22
                        for a, b in zip(
                            posiciones,
                            posiciones[1:]
                        )
                    ):
                        muestras.append(posiciones)

    if not muestras or corte is None:
        raise ValueError(
            "NO SE RECONOCEN LAS BANDAS "
            "O FECHA DEL PDF"
        )

    columnas = [
        int(median(fila[i] for fila in muestras))
        for i in range(6)
    ]

    return columnas, corte


def separar_subtotal(linea, columnas):
    numeros = list(DINERO.finditer(linea))

    if not numeros:
        return None, None, "SUBTOTAL SIN CIFRAS"

    total = Decimal(
        numeros[0].group().replace(",", "")
    )

    bandas = [CERO] * 6
    ocupadas = set()

    for numero in numeros[1:]:
        distancias = [
            abs(numero.end() - x)
            for x in columnas
        ]

        indice = distancias.index(
            min(distancias)
        )

        if (
            distancias[indice] > 2
            or indice in ocupadas
        ):
            return (
                total,
                None,
                "NO SE RECONOCE POSICION DE IMPORTE"
            )

        bandas[indice] = Decimal(
            numero.group().replace(",", "")
        )

        ocupadas.add(indice)

    if sum(bandas) != total:
        return (
            total,
            None,
            "LAS BANDAS NO SUMAN EL TOTAL"
        )

    return total, bandas, None
def leer_vendedores(empresa="comercializadora"):
    if empresa not in ("comercializadora", "fabrilar"):
        raise ValueError("EMPRESA NO VALIDA")

    paginas = leer_pdf(empresa)
    columnas, corte = preparar(paginas)

    datos = {}
    activo = None

    for pagina in paginas:
        for original in pagina.splitlines():

            linea = " ".join(original.split())
            cabecera = VENDEDOR.search(linea)

            if cabecera:
                activo = cabecera.group(1).upper()

                datos.setdefault(
                    activo,
                    {
                        "codigo": activo,
                        "nombre": cabecera.group(2).strip(),
                        "clientes": set(),
                        "facturas": set(),
                        "total": None,
                        "bandas": None,
                        "corte": corte,
                        "error": None
                    }
                )
                continue

            if activo is None:
                continue

            vendedor = datos[activo]

            if re.match(
                r"^SUBTOTAL\s+EDADES\b",
                linea,
                re.I
            ):
                total, bandas, error = separar_subtotal(
                    original,
                    columnas
                )

                if (
                    vendedor["total"] is not None
                    and vendedor["total"] != total
                ):
                    error = (
                        "SUBTOTALES DISTINTOS "
                        "PARA EL MISMO VENDEDOR"
                    )
                    bandas = None

                vendedor.update(
                    total=total,
                    bandas=bandas,
                    error=error
                )

                activo = None
                continue

            cliente = CLIENTE.match(linea)

            if cliente:
                vendedor["clientes"].add(
                    " ".join(cliente.group(1).split())
                )

            factura = FACTURA.match(linea)

            if factura:
                vendedor["facturas"].add((
                    factura.group(1),
                    factura.group(2).upper()
                ))

    return datos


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

        except (
            ValueError,
            FileNotFoundError,
            OSError
        ) as error:
            errores.append(
                empresa.upper() + ": " + str(error)
            )
            continue

        encontrados = [
            datos
            for datos in vendedores.values()
            if (
                clave in normalizar(datos["codigo"])
                or clave in normalizar(datos["nombre"])
            )
        ]

        if len(encontrados) > 1:
            return (
                "VARIOS VENDEDORES EN "
                + empresa.upper()
                + ": "
                + ", ".join(
                    datos["codigo"]
                    for datos in encontrados
                )
            )

        if encontrados:
            resultados[empresa] = encontrados[0]

    if not resultados:
        return (
            "VENDEDOR NO ENCONTRADO\n"
            + "\n".join(errores)
        )

    codigos = {
        datos["codigo"]
        for datos in resultados.values()
    }

    if len(codigos) > 1:
        return (
            "CODIGOS DIFERENTES ENTRE EMPRESAS. "
            "VALIDAR IDENTIDAD ANTES DE CONSOLIDAR."
        )

    salida = []
    suma = [CERO] * 6

    consolidar = (
        len(resultados) == 2
        and not errores
    )

    for empresa in empresas:
        salida.append(
            "\n=== " + empresa.upper() + " ==="
        )

        if empresa not in resultados:
            salida.append(
                "SIN REGISTRO PARA ESTE VENDEDOR"
            )
            consolidar = False
            continue

        datos = resultados[empresa]

        salida.extend([
            "VENDEDOR: " + datos["nombre"],
            "CODIGO: " + datos["codigo"],
            "CLIENTES: " + str(
                len(datos["clientes"])
            ),
            "FACTURAS: " + str(
                len(datos["facturas"])
            ),
            "CORTE: " + datos["corte"].strftime(
                "%d/%m/%Y"
            )
        ])

        if datos["error"] or datos["bandas"] is None:
            salida.append(
                "DESGLOSE NO VALIDADO: "
                + str(datos["error"])
            )
            consolidar = False
            continue

        for periodo, importe in zip(
            PERIODOS,
            datos["bandas"]
        ):
            salida.append(
                periodo
                + ": ${:,.2f}".format(importe)
            )

        salida.append(
            "TOTAL: ${:,.2f}".format(
                datos["total"]
            )
        )

        suma = [
            anterior + actual
            for anterior, actual in zip(
                suma,
                datos["bandas"]
            )
        ]

    salida.append("\n=== CONSOLIDADO ===")

    if consolidar:
        for periodo, importe in zip(
            PERIODOS,
            suma
        ):
            salida.append(
                periodo
                + ": ${:,.2f}".format(importe)
            )

        salida.append(
            "TOTAL GRUPO: ${:,.2f}".format(
                sum(suma)
            )
        )

        cortes = {
            datos["corte"]
            for datos in resultados.values()
        }

        if len(cortes) > 1:
            salida.append(
                "AVISO: FECHAS DE CORTE DIFERENTES"
            )

    else:
        salida.append(
            "PENDIENTE DE VALIDAR AMBAS EMPRESAS"
        )

    salida += errores

    return "\n".join(salida)


if __name__ == "__main__":
    while True:
        consulta = input(
            "\nVendedor (SALIR para terminar): "
        ).strip()

        if normalizar(consulta) == "SALIR":
            break

        print(consultar_vendedor(consulta))
