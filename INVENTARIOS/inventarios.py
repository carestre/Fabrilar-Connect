from rutas_fabrilar import actual as carpeta_actual
from pathlib import Path
from html import escape
from difflib import get_close_matches
import re
import pandas as pd


BASE = Path(__file__).resolve().parent

EMPRESAS = {
    "COMERCIALIZADORA FABRILAR": "comercializadora",
    "FABRILAR": "fabrilar"
}


def normalizar_codigo(valor):
    if pd.isna(valor):
        return ""

    return re.sub(
        r"\s+", " ", str(valor).strip()
    ).upper()


def identificar_procedencia(codigo, empresa):
    partes = normalizar_codigo(codigo).split()

    # FABRILAR: TODO ES IMPORTADO

    if empresa == "fabrilar":
        return "IMPORTADO"

    # COMERCIALIZADORA

    if len(partes) < 3:
        return "NACIONAL"

    letra = partes[1]
    color = partes[2]

    if letra == "I":
        return "IMPORTADO"

    if (
        color.isdigit()
        and len(color) == 5
        and color.startswith("0")
    ):
        return "IMPORTADO"

    return "NACIONAL"


UMBRAL_METROS = 200
COMPARTIDAS = {"2714400", "0030086", "0030150", "0005067", "0005105"}

def identificar_proveedor(item, descripcion, empresa):
    partes = normalizar_codigo(item).split()
    codigo = partes[0] if partes else ""
    color = partes[2] if len(partes) > 2 else ""
    d = str(descripcion).upper()
    if empresa == "fabrilar":
        if "INTERLON" in d or "ENTRETELA" in d: return "BRINCO"
        if "DRIL APOLO" in d: return "SAN GIMINIANO"
        if "DRIL" in d or "CAMISERO" in d: return "COLTEANTIOQUIA"
        return "SAN GIMINIANO"
    if codigo in COMPARTIDAS:
        if re.fullmatch(r"0[0-9]{4}", color): return "SAN GIMINIANO"
        if re.fullmatch(r"[0-9]{4}", color): return "TEXTILIA"
        return "VARIOS"
    if codigo in {"0030189", "0005003"}: return "SAN GIMINIANO"
    if codigo in {"0005001", "2209101", "0624173"}: return "TEXTILIA"
    if codigo in {"2424101", "9902042"} or any(x in d for x in ("INTERLON", "LIFOR", "BAYETILLA", "TARTAM", "MAGENTA DYE")): return "FABRICATO"
    if "DRIL" in d or "POPELINA SUPERIOR" in d: return "CORBETA"
    return "VARIOS"

def inventario_operativo(datos, empresa):
    datos = datos.copy()
    datos["Proveedor"] = [identificar_proveedor(i, d, empresa) for i,d in zip(datos["Item"],datos["Descripcion"])]
    datos["Referencia"] = datos["Item"].map(codigo_base)
    metros = datos["Unidad"].eq("METROS")
    total = datos.loc[metros].groupby(["Proveedor", "Referencia"])["Saldo Actual"].transform("sum")
    datos.loc[metros, "Total Referencia"] = total
    # Dos filtros independientes: total por referencia/proveedor y total por color exacto.
    # Agrupamos el mismo Item por si aparece repetido en el informe.
    saldo_color = datos.loc[metros].groupby(["Proveedor", "Referencia", "Item"])["Saldo Actual"].transform("sum")
    datos.loc[metros, "Total Color"] = saldo_color
    filtro = (metros & datos["Total Referencia"].gt(UMBRAL_METROS)
              & datos["Total Color"].gt(UMBRAL_METROS)
              & datos["Saldo Actual"].gt(0))
    return datos.loc[filtro].copy()

def normalizar_unidad(valor):
    if pd.isna(valor):
        return "SIN UNIDAD"

    unidad = str(valor).strip().upper()

    if unidad in ("MTS", "MT", "METR", "METROS"):
        return "METROS"

    if unidad in ("UND", "UNID", "UNIDADES"):
        return "UNIDADES"

    return unidad if unidad else "SIN UNIDAD"


def buscar_archivos(carpeta):
    if not carpeta.exists():
        return []

    archivos = [
        a for a in carpeta.iterdir()
        if a.is_file()
        and a.suffix.lower() == ".xlsx"
        and not a.name.startswith("~$")
    ]

    return sorted(
        archivos,
        key=lambda a: a.stat().st_mtime,
        reverse=True
    )


def leer_inventario(archivo, empresa):
    datos = pd.read_excel(
        archivo,
        header=5,
        dtype={"Item": str},
        engine="openpyxl"
    )

    columnas = [
        "Item",
        "Descripcion",
        "Saldo Actual",
        "Unid"
    ]

    for columna in columnas:
        if columna not in datos.columns:
            raise ValueError(
                f"Falta columna: {columna}"
            )

    datos = datos[columnas].copy()

    datos["Item"] = datos["Item"].apply(
        normalizar_codigo
    )

    datos["Descripcion"] = (
        datos["Descripcion"]
        .fillna("")
        .astype(str)
        .str.strip()
    )

    datos = datos[
        (datos["Item"] != "")
        &
        ~datos["Descripcion"].str.contains(
            "Totales",
            case=False,
            na=False,
            regex=False
        )
    ].copy()

    datos["Saldo Actual"] = pd.to_numeric(
        datos["Saldo Actual"],
        errors="coerce"
    ).fillna(0)

    datos["Unidad"] = datos["Unid"].apply(
        normalizar_unidad
    )

    datos["Procedencia"] = datos["Item"].apply(
        lambda codigo: identificar_procedencia(
            codigo, empresa
        )
    )

    return datos


def codigo_base(codigo):
    partes = normalizar_codigo(codigo).split()

    if not partes:
        return ""

    return partes[0]


def codigo_sin_ceros(codigo):
    codigo = str(codigo).strip().upper()

    if codigo.isdigit():
        return codigo.lstrip("0") or "0"

    return codigo


def filtrar_inventario(datos, consulta):
    consulta = normalizar_codigo(consulta)

    if not consulta:
        return datos.iloc[0:0].copy()

    filtro = (
        datos["Item"].str.contains(
            consulta,
            case=False,
            na=False,
            regex=False
        )
        |
        datos["Descripcion"].str.contains(
            consulta,
            case=False,
            na=False,
            regex=False
        )
        |
        datos["Proveedor"].str.contains(consulta, case=False, na=False, regex=False)
        |
        datos["Procedencia"].str.contains(
            consulta,
            case=False,
            na=False,
            regex=False
        )
    )

    if consulta.isdigit():
        referencia = codigo_sin_ceros(consulta)

        bases = datos["Item"].apply(
            codigo_base
        ).apply(
            codigo_sin_ceros
        )

        filtro = filtro | bases.str.contains(
            referencia,
            regex=False,
            na=False
        )

    return datos.loc[filtro].copy()


def sugerir_referencias(datos, consulta):
    consulta = normalizar_codigo(consulta)

    if not consulta or consulta.isdigit():
        return []

    palabras = set()

    for descripcion in datos["Descripcion"]:
        texto = str(descripcion).upper()

        for palabra in re.findall(
            r"[A-ZÁÉÍÓÚÑ]+", texto
        ):
            if len(palabra) >= 3:
                palabras.add(palabra)

    termino = consulta.split()[0]

    parecidas = get_close_matches(
        termino,
        sorted(palabras),
        n=5,
        cutoff=0.65
    )

    opciones = set()

    for descripcion in datos["Descripcion"]:
        texto = str(descripcion).upper()
        componentes = texto.split()

        if not componentes:
            continue

        if componentes[0] in parecidas:
            if len(componentes) >= 2:
                opciones.add(
                    " ".join(componentes[:2])
                )
            else:
                opciones.add(componentes[0])

    return sorted(opciones)[:20]


def formato_numero(numero):
    texto = f"{numero:,.2f}"

    return (
        texto.replace(",", "X")
        .replace(".", ",")
        .replace("X", ".")
    )


def ordenar_por_procedencia(datos):
    if datos.empty:
        return datos

    resultado = datos.copy()

    resultado["_orden"] = (
        resultado["Procedencia"].map({
            "NACIONAL": 0,
            "IMPORTADO": 1
        }).fillna(2)
    )

    resultado = resultado.sort_values(
        by=[
            "_orden",
            "Descripcion",
            "Item"
        ],
        kind="stable"
    )

    return resultado.drop(
        columns=["_orden"]
    )
def consultar_inventario(texto_busqueda):
    consulta = str(texto_busqueda or "").strip()

    html = """
    <style>
    .empresa {
        max-width: 900px;
        width: 100%;
        background: white;
        border: 1px solid #ccc;
        border-radius: 6px;
        margin: 12px 0;
        overflow: hidden;
    }

    .empresa summary {
        background: #003366;
        color: white;
        padding: 10px;
        font-weight: bold;
        cursor: pointer;
    }

    .tabla-contenedor {
        max-height: 350px;
        overflow: auto;
    }

    .tabla-inventario {
        width: 100%;
        border-collapse: collapse;
        table-layout: fixed;
        font-family: Arial, sans-serif;
        font-size: 12px;
    }

    .tabla-inventario th,
    .tabla-inventario td {
        border: 1px solid #ddd;
        padding: 6px;
        overflow-wrap: anywhere;
        text-align: left;
    }

    .tabla-inventario th {
        background: #e5edf5;
        color: #003366;
        position: sticky;
        top: 0;
    }

    .tabla-inventario th:nth-child(1) {
        width: 25%;
    }

    .tabla-inventario th:nth-child(2) {
        width: 40%;
    }

    .tabla-inventario th:nth-child(3) {
        width: 15%;
    }

    .tabla-inventario th:nth-child(4) {
        width: 20%;
    }

    .tabla-inventario td:nth-child(3) {
        text-align: right;
    }

    .tabla-inventario tr:nth-child(even) {
        background: #f3f6fa;
    }

    .resumen-inventario {
        padding: 10px;
        background: #e8f3ed;
        color: #194d32;
        font-size: 13px;
    }

    .mensaje-inventario {
        padding: 10px;
        font-size: 13px;
    }

    .sugerencias-inventario {
        max-width: 880px;
        padding: 12px;
        margin: 12px 0;
        background: #fff5db;
        border: 1px solid #e5bc57;
        border-radius: 6px;
    }

    .opcion-inventario {
        display: block;
        width: 100%;
        text-align: left;
        padding: 8px;
        margin: 5px 0;
        border: 1px solid #a9b7c6;
        border-radius: 4px;
        background: white;
        color: #003366;
        cursor: pointer;
    }

    .opcion-inventario:hover {
        background: #e5edf5;
    }
    </style>
    """

    datos_completos = []
    resultados = []
    total_resultados = 0

    for nombre_empresa, empresa in EMPRESAS.items():
        carpeta = carpeta_actual("INVENTARIOS", empresa)
        archivos = buscar_archivos(carpeta)

        if not archivos:
            resultados.append(
                (nombre_empresa, None, "Sin Excel")
            )
            continue

        try:
            datos = leer_inventario(
                archivos[0], empresa
            )

            datos = inventario_operativo(datos, empresa)
            datos_completos.append(datos)

            resultado = filtrar_inventario(
                datos, consulta
            )

            # NACIONAL PRIMERO, IMPORTADO DESPUES

            resultado = ordenar_por_procedencia(
                resultado
            )

            total_resultados += len(resultado)

            resultados.append(
                (nombre_empresa, resultado, "")
            )

        except Exception as error:
            print(
                f"ERROR INVENTARIO {nombre_empresa}: {error}"
            )

            resultados.append(
                (nombre_empresa, None, "Error")
            )

    if (
        consulta
        and total_resultados == 0
        and datos_completos
    ):
        todos = pd.concat(
            datos_completos,
            ignore_index=True
        )

        opciones = sugerir_referencias(
            todos, consulta
        )

        if opciones:
            html += """
            <div class="sugerencias-inventario">
                <b>¿Buscabas alguna de estas referencias?</b>
                <p>Selecciona una opción:</p>
            """

            for opcion in opciones:
                valor = escape(opcion, quote=True)

                html += f"""
                <button
                    type="button"
                    class="opcion-inventario"
                    data-consulta="{valor}">
                    {escape(opcion)}
                </button>
                """

            html += "</div>"

    for nombre_empresa, resultado, estado in resultados:
        titulo = escape(nombre_empresa)

        if resultado is None:
            mensaje = (
                "No hay Excel disponible."
                if estado == "Sin Excel"
                else "No se pudo leer el inventario."
            )

            html += f"""
            <details class="empresa" open>
                <summary>{titulo}</summary>
                <p class="mensaje-inventario">
                    {mensaje}
                </p>
            </details>
            """
            continue

        cantidad = len(resultado)
        resumen = ""

        if not resultado.empty:
            totales = resultado.groupby(
                "Unidad"
            )["Saldo Actual"].sum()

            lineas = [
                formato_numero(total) + " " + escape(str(unidad))
                for unidad, total in totales.items()
            ]

            resumen = (
                '<div class="resumen-inventario">'
                '<b>Total encontrado:</b> '
                + " | ".join(lineas)
                + "</div>"
            )

        tabla_datos = resultado.rename(
            columns={
                "Item": "Código",
                "Descripcion": "Descripción",
                "Saldo Actual": "Saldo"
            }
        )

        tabla_datos = tabla_datos[
            [
                "Código",
                "Descripción",
                "Saldo",
                "Procedencia"
            ]
        ].copy()

        tabla_datos["Saldo"] = (
            tabla_datos["Saldo"].round(2)
        )

        if tabla_datos.empty:
            tabla = (
                '<p class="mensaje-inventario">'
                'No se encontraron referencias.'
                '</p>'
            )
        else:
            tabla = tabla_datos.to_html(
                index=False,
                classes="tabla-inventario",
                border=0,
                escape=True,
                na_rep=""
            )

        html += f"""
        <details class="empresa" open>
            <summary>
                {titulo} - {cantidad} resultados
            </summary>
            {resumen}
            <div class="tabla-contenedor">
                {tabla}
            </div>
        </details>
        """

    html += """
    <script>
    document.querySelectorAll(
        ".opcion-inventario"
    ).forEach(function(boton) {
        boton.addEventListener("click", function() {
            const campo = document.querySelector(
                'form input[type="text"], ' +
                'form input[type="search"], ' +
                'input[type="text"]'
            );

            if (!campo) {
                alert("Escribe esta referencia en el buscador.");
                return;
            }

            campo.value = boton.dataset.consulta;

            const formulario = campo.closest("form");

            if (formulario) {
                if (formulario.requestSubmit) {
                    formulario.requestSubmit();
                } else {
                    formulario.submit();
                }
            } else {
                campo.focus();
                alert("Pulsa Buscar para consultar la referencia.");
            }
        });
    });
    </script>
    """

    return html


if __name__ == "__main__":
    print(consultar_inventario("27144"))
          
