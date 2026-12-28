from decimal import Decimal
from cartera.vendedor import leer_vendedores, normalizar


EMPRESAS = (
    "comercializadora",
    "fabrilar"
)

PERIODOS = (
    "POR VENCER",
    "30 DIAS",
    "60 DIAS",
    "90 DIAS",
    "120 DIAS",
    "ANTERIOR"
)

CERO = Decimal("0.00")


def consultar_cobranza_ambas(consulta):

    busqueda = normalizar(consulta)

    if not busqueda:
        return {
            "error": "ESCRIBA UN VENDEDOR",
            "empresas": {},
            "consolidado": None,
            "avisos": []
        }

    datos = {}
    avisos = []
    codigo_unico = None

    for empresa in EMPRESAS:

        try:
            vendedores = leer_vendedores(empresa)

        except Exception as error:
            avisos.append(
                empresa.upper() + ": " + str(error)
            )
            continue

        encontrados = [
            vendedor
            for vendedor in vendedores.values()
            if (
                busqueda in normalizar(
                    vendedor["codigo"]
                )
                or busqueda in normalizar(
                    vendedor["nombre"]
                )
            )
        ]

        if len(encontrados) > 1:

            opciones = [
                vendedor["codigo"] + " - "
                + vendedor["nombre"]
                for vendedor in encontrados
            ]

            return {
                "error": (
                    "VARIOS VENDEDORES EN "
                    + empresa.upper()
                    + ". CONSULTE POR CODIGO:\n"
                    + "\n".join(opciones)
                ),
                "empresas": {},
                "consolidado": None,
                "avisos": avisos
            }

        if not encontrados:
            continue

        vendedor = encontrados[0]

        codigo = normalizar(
            vendedor["codigo"]
        )

        if (
            codigo_unico is not None
            and codigo != codigo_unico
        ):

            return {
                "error": (
                    "CODIGOS DIFERENTES ENTRE "
                    "EMPRESAS. NO SE CONSOLIDAN."
                ),
                "empresas": {},
                "consolidado": None,
                "avisos": avisos
            }

        codigo_unico = codigo
        datos[empresa] = vendedor

    if not datos:

        return {
            "error": (
                "VENDEDOR NO ENCONTRADO\n"
                + "\n".join(avisos)
            ),
            "empresas": {},
            "consolidado": None,
            "avisos": avisos
        }

    resultados = {}
    sumas = [CERO] * 6

    consolidado_valido = (
        len(datos) == 2
        and not avisos
    )

    for empresa in EMPRESAS:

        vendedor = datos.get(empresa)

        if vendedor is None:

            resultados[empresa] = None
            consolidado_valido = False
            continue

        total = vendedor.get("total")
        bandas = vendedor.get("bandas")
        error = vendedor.get("error")

        valido = (
            total is not None
            and bandas is not None
            and not error
            and len(bandas) == 6
        )

        if valido:

            try:
                valido = sum(bandas) == total

            except (TypeError, ValueError):
                valido = False

        resultados[empresa] = {
            "nombre": vendedor["nombre"],
            "codigo": vendedor["codigo"],
            "clientes": len(vendedor["clientes"]),
            "facturas": len(vendedor["facturas"]),
            "corte": vendedor["corte"],
            "total": total,
            "bandas": bandas,
            "valido": valido,
            "error": error
        }

        if not valido:

            consolidado_valido = False
            continue

        sumas = [
            anterior + actual
            for anterior, actual in zip(
                sumas,
                bandas
            )
        ]

    consolidado = None

    if consolidado_valido:

        consolidado = {
            "bandas": sumas,
            "total": sum(sumas)
        }

    return {
        "error": None,
        "empresas": resultados,
        "consolidado": consolidado,
        "avisos": avisos
    }
def consultar_cobranza(
    consulta,
    empresa="comercializadora"
):

    if empresa not in EMPRESAS:
        return "EMPRESA NO VALIDA"

    resultado = consultar_cobranza_ambas(
        consulta
    )

    if resultado["error"]:
        return resultado["error"]

    datos = resultado["empresas"].get(
        empresa
    )

    if datos is None:
        return (
            "VENDEDOR SIN REGISTRO "
            "EN ESTA EMPRESA"
        )

    if not datos["valido"]:
        return "DESGLOSE DE CARTERA NO VALIDADO"

    salida = [
        "COBRANZA",
        "",
        "EMPRESA: " + empresa.upper(),
        "",
        "VENDEDOR: " + datos["nombre"],
        "CODIGO: " + datos["codigo"],
        "",
        "CLIENTES: " + str(datos["clientes"]),
        "FACTURAS: " + str(datos["facturas"]),
        "",
        "CARTERA POR PERIODOS:"
    ]

    for periodo, valor in zip(
        PERIODOS,
        datos["bandas"]
    ):

        salida.append("")
        salida.append(periodo)

        salida.append(
            "${:,.2f}".format(valor)
        )

    salida.append("")
    salida.append("CARTERA TOTAL")

    salida.append(
        "${:,.2f}".format(datos["total"])
    )

    salida.append("")
    salida.append("SUMA COMPROBADA CONTRA TOTAL")

    return "\n".join(salida)


if __name__ == "__main__":

    while True:

        consulta = input(
            "\nVendedor (SALIR para terminar): "
        ).strip()

        if normalizar(consulta) == "SALIR":
            break

        resultado = consultar_cobranza_ambas(
            consulta
        )

        if resultado["error"]:

            print(resultado["error"])
            continue

        for empresa in EMPRESAS:

            datos = resultado["empresas"].get(
                empresa
            )

            print()
            print("==========================")
            print(empresa.upper())
            print("==========================")

            if datos is None:

                print("SIN REGISTRO")
                continue

            print("VENDEDOR:", datos["nombre"])
            print("CODIGO:", datos["codigo"])
            print("CLIENTES:", datos["clientes"])
            print("FACTURAS:", datos["facturas"])

            if not datos["valido"]:

                print("DESGLOSE NO VALIDADO")
                print(datos["error"])
                continue

            print()

            for periodo, valor in zip(
                PERIODOS,
                datos["bandas"]
            ):

                print(
                    periodo,
                    "${:,.2f}".format(valor)
                )

            print()
            print(
                "TOTAL CARTERA:",
                "${:,.2f}".format(
                    datos["total"]
                )
            )

        print()
        print("==========================")
        print("CONSOLIDADO")
        print("==========================")

        consolidado = resultado["consolidado"]

        if consolidado is not None:

            for periodo, valor in zip(
                PERIODOS,
                consolidado["bandas"]
            ):

                print(
                    periodo,
                    "${:,.2f}".format(valor)
                )

            print()
            print(
                "TOTAL GRUPO:",
                "${:,.2f}".format(
                    consolidado["total"]
                )
            )

        else:

            print(
                "CONSOLIDADO PENDIENTE "
                "DE VALIDAR AMBAS EMPRESAS"
            )

        for aviso in resultado.get("avisos", []):

            print("AVISO:", aviso)
