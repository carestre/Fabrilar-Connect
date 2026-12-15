from flask import Flask, request
import pandas as pd

app = Flask(__name__)

inventario_comer = pd.read_excel(
    r"C:\Users\carlo.CARLOS\OneDrive\Escritorio\FABRILAR CONECT DEMO\INVENTARIOS\INVDIC14COMER.xlsx"
)

inventario_fabrilar = pd.read_excel(
    r"C:\Users\carlo.CARLOS\OneDrive\Escritorio\FABRILAR CONECT DEMO\INVENTARIOS\INVDIC14FABRILAR.xlsx"
)

@app.route("/", methods=["GET", "POST"])
def inicio():

    html_comer = ""
    html_fabrilar = ""

    if request.method == "POST":

        consulta = request.form["consulta"]

        resultado_comer = inventario_comer[
            inventario_comer["Descripcion"]
            .astype(str)
            .str.upper()
            .str.contains(
                consulta.upper(),
                na=False
            )
            |
            inventario_comer["Item"]
            .astype(str)
            .str.upper()
            .str.contains(
                consulta.upper(),
                na=False
            )
        ]

        resultado_fabrilar = inventario_fabrilar[
            inventario_fabrilar["Descripcion"]
            .astype(str)
            .str.upper()
            .str.contains(
                consulta.upper(),
                na=False
            )
            |
            inventario_fabrilar["Item"]
            .astype(str)
            .str.upper()
            .str.contains(
                consulta.upper(),
                na=False
            )
        ]

        html_comer = resultado_comer.to_html(index=False)

        html_fabrilar = resultado_fabrilar.to_html(index=False)

    return f"""
    <html>
    <head>
        <title>Fabrilar Connect</title>

        <style>
        body {{
            font-family: Arial;
            margin: 30px;
        }}

        input {{
            width: 400px;
            height: 40px;
            font-size: 16px;
        }}

        button {{
            height: 45px;
            font-size: 16px;
        }}

        table {{
            border-collapse: collapse;
            width: 100%;
        }}

        th, td {{
            border: 1px solid #cccccc;
            padding: 8px;
        }}

        th {{
            background: #003366;
            color: white;
        }}
        </style>

    </head>

    <body>

        <h1>Fabrilar Connect v0.1</h1>

        <form method="POST">

            <input
                type="text"
                name="consulta"
                placeholder="Buscar referencia o código">

            <button type="submit">
                Buscar
            </button>

        </form>

        <br>

        <h2>Comercializadora Fabrilar</h2>

        {html_comer}

        <br>

        <h2>Fabrilar</h2>

        {html_fabrilar}

    </body>

    </html>
    """

app.run(host="0.0.0.0", port=5000)
