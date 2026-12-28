from pathlib import Path
from pypdf import PdfReader


def consultar_cliente(nombre_cliente):

    base_dir = Path(__file__).resolve().parent

    carpeta = (
        base_dir
        / "actual"
        / "comercializadora"
    )

    pdfs = list(carpeta.glob("*.pdf"))

    if len(pdfs) == 0:
        return "NO HAY PDF"

    archivo_pdf = pdfs[0]

    pdf = PdfReader(archivo_pdf)

    texto = ""

    for pagina in pdf.pages:
        texto += pagina.extract_text()

    texto_may = texto.upper()

    posicion = texto_may.find(
        nombre_cliente.upper()
    )

    if posicion == -1:
        return "CLIENTE NO ENCONTRADO"

    inicio = max(0, posicion - 100)

    fin = posicion + 5000

    bloque = texto[inicio:fin]

    if "TOT CLIE" in bloque:

        posicion_total = bloque.find("TOT CLIE")

        return bloque[
            posicion_total:
            posicion_total + 300
        ]

    return "TOTAL NO ENCONTRADO"
