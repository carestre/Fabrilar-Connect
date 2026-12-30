from flask import Flask, request
from html import escape
from decimal import Decimal
import re

from INVENTARIOS.inventarios import consultar_inventario
from cartera.cliente import leer_clientes, normalizar, moneda
from cartera.vendedor import leer_vendedores
from cartera.cobranza import consultar_cobranza_ambas
from recaudos.recaudos import consultar_recaudos

app = Flask(__name__)
EMPRESAS = ("comercializadora", "fabrilar")
PERIODOS = ("POR VENCER", "30 DIAS", "60 DIAS", "90 DIAS", "120 DIAS", "ANTERIOR")
CERO = Decimal("0.00")

ESTILOS = """
<style>
* { box-sizing: border-box; }
body { font-family: Arial, sans-serif; background: #f5f5f5; color: #333; margin: 12px; font-size: 13px; }
h1,h2,h3 { color: #003366; }
.boton { display:inline-block; padding:15px; margin:9px; border:2px solid #003366; border-radius:8px; background:white; color:#003366; font-size:17px; font-weight:bold; text-decoration:none; }
.boton:hover { background:#e5edf5; }
input { padding:8px; font-size:14px; max-width:100%; }
button,.volver { display:inline-block; padding:10px 15px; background:#003366; color:white; border:0; border-radius:5px; cursor:pointer; text-decoration:none; margin-top:10px; }
.resultado { background:white; padding:12px; margin-top:14px; border:1px solid #ddd; border-radius:6px; white-space:pre-wrap; overflow-wrap:anywhere; }
.tabla-inventario { border-collapse:collapse; width:100%; table-layout:fixed; font-size:12px; background:white; }
.tabla-inventario th,.tabla-inventario td { border:1px solid #ccc; padding:5px 7px; overflow-wrap:anywhere; }
.tabla-inventario th { background:#003366; color:white; text-align:left; }
.tabla-inventario tr:nth-child(even) { background:#edf2f7; }
.scroll { width:100%; max-width:100%; overflow-x:auto; margin:10px 0 15px; }
.tabla-cartera { width:100%; border-collapse:collapse; background:white; font-size:11px; }
.tabla-cartera th,.tabla-cartera td { border:1px solid #bbb; padding:6px; text-align:right; vertical-align:middle; }
.tabla-cartera thead th { background:#003366; color:white; }
.tabla-cartera th:first-child,.tabla-cartera td:first-child { text-align:left; }
.tabla-cartera tbody tr:nth-child(even) { background:#edf2f7; }
.tabla-cartera tfoot th { background:#dceaf5; }
/* Cobranza: tablas independientes, compactas y legibles */
.tabla-cobranza { border-collapse:collapse; width:100%; max-width:540px; background:white; margin:10px 0 22px; font-size:13px; }
.tabla-cobranza th,.tabla-cobranza td { border:1px solid #aab6c4; padding:9px 12px; }
.tabla-cobranza thead th { background:#003366; color:white; text-align:left; }
.tabla-cobranza td:last-child { text-align:right; font-variant-numeric:tabular-nums; }
.tabla-cobranza tr:nth-child(even) { background:#f0f5fa; }
.tabla-cobranza .total td { background:#dceaf5; font-weight:bold; border-top:2px solid #003366; }
@media (max-width:1000px) {
 .tabla-cartera thead { display:none; }
 .tabla-cartera,.tabla-cartera tbody,.tabla-cartera tfoot { display:block; width:100%; }
 .tabla-cartera tbody tr,.tabla-cartera tfoot tr { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:6px; padding:10px; margin-bottom:12px; background:white; border:1px solid #ccd7e2; border-radius:8px; }
 .tabla-cartera td,.tabla-cartera tfoot th { display:block; min-width:0; text-align:left; overflow-wrap:anywhere; padding:8px; }
 .tabla-cartera td::before,.tabla-cartera tfoot th::before { content:attr(data-label); display:block; color:#003366; font-weight:bold; margin-bottom:5px; }
}
@media (max-width:480px) { body { margin:6px; } .tabla-cartera tbody tr,.tabla-cartera tfoot tr { grid-template-columns:1fr; } .tabla-cobranza { font-size:12px; } .tabla-cobranza th,.tabla-cobranza td { padding:8px 5px; } }
/* Recaudos: conservar estilos y cálculos de la versión actual */
.recaudos { width:100%; background:white; padding:10px; border-radius:6px; }
.recaudos .contenedor-tabla,.recaudos .cuadro { width:100%; overflow-x:auto; margin-bottom:20px; }
.recaudos table.tabla-recaudos,.recaudos table.tabla-resultado { width:100%!important; min-width:1100px!important; table-layout:fixed!important; border-collapse:collapse; font-size:12px; }
.recaudos table th,.recaudos table td { border:1px solid #aab6c4; padding:6px 5px; }
.recaudos table thead th { background:#003366; color:white; text-align:center; white-space:normal; }
.recaudos table th:first-child,.recaudos table td:first-child { width:12%!important; text-align:left; white-space:normal; overflow-wrap:anywhere; }
.recaudos table td:not(:first-child) { text-align:right; white-space:nowrap; }
.recaudos table tbody tr:nth-child(even) { background:#edf2f7; }
.recaudos .fila-total td,.recaudos .total td { background:#dceaf5; font-weight:bold; }
.recaudos .aviso,.recaudos .nota { background:#fff4d6; padding:10px; border:1px solid #e5bd5b; }
.recaudos .pendiente { font-weight:bold; }
@media (max-width:600px) { .recaudos { padding:5px; } }
</style>
"""

def h(valor):
    return escape(str(valor), quote=True)

def pagina(titulo, contenido):
    return ('<!doctype html><html lang="es"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>' + h(titulo) + '</title>' + ESTILOS + '</head><body>' + contenido + '</body></html>')

def volver(ruta):
    return '<p><a class="volver" href="' + h(ruta) + '">VOLVER AL MENU ANTERIOR</a></p>'

def mensaje(texto):
    return '<div class="resultado">' + h(texto) + '</div>' if texto else ''

def tabla(encabezados, filas, totales=None):
    def crear_fila(tipo, valores):
        contenido = '<tr>'
        for indice, valor in enumerate(valores):
            etiqueta = encabezados[indice] if indice < len(encabezados) else ''
            contenido += '<' + tipo + ' data-label="' + h(etiqueta) + '">' + h(valor) + '</' + tipo + '>'
        return contenido + '</tr>'
    resultado = '<div class="scroll"><table class="tabla-cartera"><thead>' + crear_fila('th', encabezados) + '</thead><tbody>'
    for fila in filas:
        resultado += crear_fila('td', fila)
    resultado += '</tbody>'
    if totales is not None:
        resultado += '<tfoot>' + crear_fila('th', totales) + '</tfoot>'
    return resultado + '</table></div>'

def consolidado(bandas):
    encabezados = ['CONCEPTO'] + list(PERIODOS) + ['TOTAL']
    fila = ['CONSOLIDADO'] + [moneda(valor) for valor in bandas] + [moneda(sum(bandas))]
    return tabla(encabezados, [fila])

def buscar_cliente_ambas(consulta):
    clave = normalizar(consulta)
    nit_buscado = re.sub(r'\D', '', consulta)
    archivos, avisos = {}, []
    for empresa in EMPRESAS:
        try:
            archivos[empresa] = leer_clientes(empresa)
        except Exception as error:
            avisos.append(empresa.upper() + ': ' + str(error))
    coincidencias = []
    for empresa, registros in archivos.items():
        for cliente in registros:
            if (clave in normalizar(cliente['codigo']) or clave in normalizar(cliente['nombre'])
                    or (nit_buscado and nit_buscado == cliente['nit'])):
                coincidencias.append(cliente)
    if not coincidencias:
        return {}, avisos, 'CLIENTE NO ENCONTRADO'
    nits = {cliente['nit'] for cliente in coincidencias if cliente['nit']}
    if len(nits) != 1:
        return {}, avisos, 'VARIOS CLIENTES O NIT NO IDENTIFICADO. CONSULTE POR NIT EXACTO.'
    nit = next(iter(nits))
    datos = {}
    for empresa, registros in archivos.items():
        iguales = [cliente for cliente in registros if cliente['nit'] == nit]
        if len(iguales) > 1:
            return {}, avisos, 'VARIOS REGISTROS DEL MISMO NIT EN ' + empresa.upper()
        if iguales:
            datos[empresa] = iguales[0]
    return datos, avisos, None

def ficha_cliente(empresa, cliente):
    salida = '<h2>' + empresa.upper() + '</h2>'
    if cliente is None:
        return salida + '<p>Sin cartera para este cliente en esta empresa.</p>'
    salida += ('<p><b>' + h(cliente['nombre']) + '</b><br>Codigo: ' + h(cliente['codigo'])
               + '<br>NIT: ' + h(cliente['nit']) + '<br>Corte: '
               + cliente['corte'].strftime('%d/%m/%Y') + '</p>')
    if cliente['errores'] or cliente['bandas'] is None or cliente['total'] is None:
        return salida + mensaje('DATOS NO VALIDADOS: ' + '; '.join(cliente['errores']))
    filas = []
    for factura in cliente['facturas']:
        fila = [factura['numero'], factura['emision'].strftime('%d/%m/%Y'), factura['dias']]
        fila += [moneda(valor) if valor else '0' for valor in factura['bandas']]
        filas.append(fila)
    encabezados = ['FACTURA', 'FECHA EMISION', 'DIAS'] + list(PERIODOS)
    totales = ['TOTAL', '', ''] + [moneda(valor) if valor else '0' for valor in cliente['bandas']]
    salida += tabla(encabezados, filas, totales)
    salida += '<p><b>CARTERA TOTAL: ' + moneda(cliente['total']) + '</b></p>'
    return salida

def resultado_clientes(consulta):
    datos, avisos, error = buscar_cliente_ambas(consulta)
    if error:
        return mensaje(error + '\n' + '\n'.join(avisos))
    salida = ''.join(ficha_cliente(empresa, datos.get(empresa)) for empresa in EMPRESAS)
    salida += '<h2>CONSOLIDADO</h2>'
    validos = (not avisos and len(datos) == 2 and all(not cliente['errores'] and cliente['bandas'] is not None
              and cliente['total'] is not None for cliente in datos.values()))
    if validos:
        bandas = [sum((cliente['bandas'][i] for cliente in datos.values()), CERO) for i in range(6)]
        salida += consolidado(bandas)
        if len({cliente['corte'] for cliente in datos.values()}) > 1:
            salida += '<p>Aviso: fechas de corte diferentes.</p>'
    else:
        salida += '<p>Consolidado pendiente de validar ambas empresas.</p>'
    for aviso in avisos:
        salida += '<p>' + h(aviso) + '</p>'
    return salida

# Equivalencia confirmada por Carlos; no se generaliza a otros codigos.
EQUIVALENCIA_HAROLD = {'comercializadora': 'CA4', 'fabrilar': 'CA10'}

def buscar_vendedor_ambas(consulta):
    clave = normalizar(consulta)
    datos, avisos = {}, []
    registros_por_empresa = {}
    for empresa in EMPRESAS:
        try:
            registros_por_empresa[empresa] = leer_vendedores(empresa)
        except Exception as error:
            avisos.append(empresa.upper() + ': ' + str(error))
            continue
        registros = registros_por_empresa[empresa]
        encontrados = [v for v in registros.values()
                       if clave in normalizar(v['codigo']) or clave in normalizar(v['nombre'])]
        if len(encontrados) > 1:
            return {}, avisos, 'VARIOS VENDEDORES. CONSULTE POR CODIGO EXACTO.'
        if encontrados:
            datos[empresa] = encontrados[0]

    # Buscar el otro registro solo cuando la consulta identifica uno de los
    # codigos confirmados. Evita coincidencias parciales CA4/CA40.
    if len(datos) == 1:
        empresa, encontrado = next(iter(datos.items()))
        if normalizar(encontrado['codigo']) == EQUIVALENCIA_HAROLD[empresa]:
            otra = next(e for e in EMPRESAS if e != empresa)
            if otra in registros_por_empresa:
                par = registros_por_empresa[otra].get(EQUIVALENCIA_HAROLD[otra])
                if par is not None:
                    datos[otra] = par

    if not datos:
        return {}, avisos, 'VENDEDOR NO ENCONTRADO'
    if len(datos) == 2:
        codigos = {e: normalizar(v['codigo']) for e, v in datos.items()}
        iguales = len(set(codigos.values())) == 1
        harold = all(codigos[e] == EQUIVALENCIA_HAROLD[e] for e in EMPRESAS)
        if not (iguales or harold):
            return {}, avisos, 'VENDEDORES DISTINTOS. NO SE CONSOLIDAN.'
    return datos, avisos, None

def resultado_vendedores(consulta):
    datos, avisos, error = buscar_vendedor_ambas(consulta)
    if error:
        return mensaje(error + '\n' + '\n'.join(avisos))
    salida = ''
    suma = [CERO] * 6
    completo = len(datos) == 2 and not avisos
    for empresa in EMPRESAS:
        salida += '<h2>' + empresa.upper() + '</h2>'
        vendedor = datos.get(empresa)
        if vendedor is None:
            completo = False
            salida += '<p>Sin registro de este vendedor.</p>'
            continue
        salida += ('<p><b>' + h(vendedor['nombre']) + '</b><br>Codigo: ' + h(vendedor['codigo'])
                   + '<br>Clientes: ' + str(len(vendedor['clientes'])) + ' | Facturas: '
                   + str(len(vendedor['facturas'])) + '<br>Corte: '
                   + vendedor['corte'].strftime('%d/%m/%Y') + '</p>')
        if vendedor['error'] or vendedor['bandas'] is None or vendedor['total'] is None:
            completo = False
            salida += mensaje('DESGLOSE NO VALIDADO: ' + str(vendedor['error']))
            continue
        filas = [[periodo, moneda(importe)] for periodo, importe in zip(PERIODOS, vendedor['bandas'])]
        salida += tabla(['PERIODO', 'CARTERA'], filas, ['TOTAL', moneda(vendedor['total'])])
        suma = [anterior + actual for anterior, actual in zip(suma, vendedor['bandas'])]
    salida += '<h2>CONSOLIDADO</h2>'
    if completo:
        salida += consolidado(suma)
        if len({v['corte'] for v in datos.values()}) > 1:
            salida += '<p>Aviso: fechas de corte diferentes.</p>'
    else:
        salida += '<p>Consolidado pendiente de validar ambas empresas.</p>'
    for aviso in avisos:
        salida += '<p>' + h(aviso) + '</p>'
    return salida

# La unica funcionalidad nueva: Cobranza con tres tablas.
def tabla_cobranza(bandas, total):
    filas = ''.join('<tr><td>' + h(periodo) + '</td><td>' + h(moneda(valor)) + '</td></tr>'
                    for periodo, valor in zip(PERIODOS, bandas))
    return ('<table class="tabla-cobranza"><thead><tr><th>PERIODO</th><th>SALDO</th></tr></thead>'
            '<tbody>' + filas + '<tr class="total"><td>TOTAL</td><td>' + h(moneda(total))
            + '</td></tr></tbody></table>')

def resultado_cobranza(consulta):
    resultado = consultar_cobranza_ambas(consulta)
    if resultado.get('error'):
        return mensaje(resultado['error'])
    salida = ''
    for empresa in EMPRESAS:
        salida += '<h2>' + empresa.upper() + '</h2>'
        datos = resultado.get('empresas', {}).get(empresa)
        if datos is None:
            salida += '<p>Sin registro del vendedor en esta empresa.</p>'
            continue
        salida += ('<p><b>' + h(datos['nombre']) + '</b><br>Codigo: ' + h(datos['codigo'])
                   + '<br>Clientes: ' + str(datos['clientes']) + ' | Facturas: '
                   + str(datos['facturas']) + '<br>Corte: '
                   + datos['corte'].strftime('%d/%m/%Y') + '</p>')
        if not datos['valido']:
            salida += mensaje('DESGLOSE NO VALIDADO: ' + str(datos.get('error') or 'No coincide el total'))
            continue
        salida += tabla_cobranza(datos['bandas'], datos['total'])
    salida += '<h2>CONSOLIDADO</h2>'
    resumen = resultado.get('consolidado')
    if resumen is not None:
        salida += tabla_cobranza(resumen['bandas'], resumen['total'])
        cortes = {datos['corte'] for datos in resultado['empresas'].values() if datos is not None}
        if len(cortes) > 1:
            salida += '<p><b>Aviso:</b> fechas de corte diferentes. Se conservan los cortes originales.</p>'
    else:
        salida += '<p>Consolidado pendiente de validar ambas empresas.</p>'
    for aviso in resultado.get('avisos', []):
        salida += '<p>' + h(aviso) + '</p>'
    return salida

@app.route('/')
def inicio():
    contenido = '''<h1>FABRILAR CONNECT</h1><p>Plataforma de consulta empresarial</p>
    <a class="boton" href="/inventarios">INVENTARIOS</a>
    <a class="boton" href="/cartera">CARTERA</a>
    <a class="boton" href="/recaudos">RECAUDOS</a>'''
    return pagina('Fabrilar Connect', contenido)

@app.route('/cartera')
def cartera():
    contenido = '''<h1>CARTERA</h1>
    <a class="boton" href="/clientes">CLIENTES</a><br>
    <a class="boton" href="/vendedores">VENDEDORES</a><br>
    <a class="boton" href="/cobranza">COBRANZA</a>'''
    return pagina('Cartera', contenido + volver('/'))

AJUSTAR_RECAUDOS = r"""
<script>
(function () {
    "use strict";
    function numero(texto) {
        var limpio = String(texto || "").replace(/\s/g, "").replace(/\$/g, "");
        if (!/^-?[\d.,]+$/.test(limpio)) return null;
        if (limpio.includes(",") && limpio.includes(".")) {
            limpio = limpio.replace(/\./g, "").replace(",", ".");
        } else if (limpio.includes(".")) {
            var partes = limpio.split(".");
            if (partes.length > 1 && partes.slice(1).every(function (p) { return p.length === 3; })) limpio = partes.join("");
        } else if (limpio.includes(",")) {
            limpio = limpio.replace(",", ".");
        }
        var valor = Number(limpio);
        return Number.isFinite(valor) ? valor : null;
    }
    function formato(valor) {
        return Math.round(valor).toLocaleString("es-CO", {maximumFractionDigits: 0});
    }
    function insertarColumna(tabla) {
        var filas = Array.from(tabla.querySelectorAll("tr"));
        if (!filas.length || !filas.some(function (f) { return f.querySelectorAll("th").length === 6; })) return;
        filas.forEach(function (fila) {
            var celdas = Array.from(fila.children).filter(function (c) { return c.tagName === "TH" || c.tagName === "TD"; });
            if (celdas.length !== 6) return;
            var esCabecera = celdas.every(function (c) { return c.tagName === "TH"; }) && celdas[1].textContent.toUpperCase().includes("PRESUPUESTO");
            var celda = document.createElement(esCabecera ? "th" : "td");
            if (esCabecera) {
                celda.textContent = "FALTA POR RECAUDAR";
            } else {
                var presupuesto = numero(celdas[1].textContent);
                var recaudado = numero(celdas[4].textContent);
                var nombre = celdas[0].textContent.toUpperCase();
                celda.textContent = presupuesto === null || recaudado === null ||
                    (presupuesto === 0 && !nombre.includes("TOTAL") && !nombre.includes("GRUPO"))
                    ? "N/A" : formato(presupuesto - recaudado);
                celda.className = "pendiente";
            }
            fila.insertBefore(celda, celdas[5]);
        });
        var antiguo = tabla.querySelector("colgroup");
        if (antiguo) antiguo.remove();
        var grupo = document.createElement("colgroup");
        [12,16,13,13,16,17,13].forEach(function (ancho) {
            var col = document.createElement("col"); col.style.width = ancho + "%"; grupo.appendChild(col);
        });
        tabla.insertBefore(grupo, tabla.firstChild);
    }
    document.querySelectorAll(".recaudos table").forEach(insertarColumna);
})();
</script>
"""

@app.route('/inventarios', methods=['GET', 'POST'])
def inventarios():
    consulta, resultado = '', ''
    if request.method == 'POST':
        consulta = request.form.get('consulta', '').strip()
        if consulta:
            try:
                resultado = consultar_inventario(consulta)
            except Exception:
                app.logger.exception('Error en Inventarios')
                resultado = '<p>Error al consultar Inventarios.</p>'
    contenido = ('<h1>INVENTARIOS</h1><p>Comercializadora y Fabrilar</p>'
                 '<form method="post"><input name="consulta" required placeholder="Referencia o color" value="'
                 + h(consulta) + '"><button>Buscar</button></form>' + resultado + volver('/'))
    return pagina('Inventarios', contenido)

@app.route('/clientes', methods=['GET', 'POST'])
def clientes():
    consulta, resultado = '', ''
    if request.method == 'POST':
        consulta = request.form.get('cliente', '').strip()
        if consulta:
            try:
                resultado = resultado_clientes(consulta)
            except Exception:
                app.logger.exception('Error en Clientes')
                resultado = mensaje('ERROR AL CONSULTAR CLIENTES')
    contenido = ('<h1>CLIENTES</h1><p>Consulta de ambas empresas</p>'
                 '<form method="post"><input name="cliente" required placeholder="Codigo, nombre o NIT" value="'
                 + h(consulta) + '"><button>Consultar</button></form>' + resultado + volver('/cartera'))
    return pagina('Clientes', contenido)

@app.route('/vendedores', methods=['GET', 'POST'])
def vendedores():
    consulta, resultado = '', ''
    if request.method == 'POST':
        consulta = request.form.get('codigo', '').strip()
        if consulta:
            try:
                resultado = resultado_vendedores(consulta)
            except Exception:
                app.logger.exception('Error en Vendedores')
                resultado = mensaje('ERROR AL CONSULTAR VENDEDORES')
    contenido = ('<h1>VENDEDORES</h1><p>Consulta de ambas empresas</p>'
                 '<form method="post"><input name="codigo" required placeholder="Codigo o nombre" value="'
                 + h(consulta) + '"><button>Consultar</button></form>' + resultado + volver('/cartera'))
    return pagina('Vendedores', contenido)

@app.route('/cobranza', methods=['GET', 'POST'])
def cobranza():
    consulta, resultado = '', ''
    if request.method == 'POST':
        consulta = request.form.get('codigo', '').strip()
        if consulta:
            try:
                resultado = resultado_cobranza(consulta)
            except Exception:
                app.logger.exception('Error en Cobranza')
                resultado = mensaje('ERROR AL CONSULTAR COBRANZA')
    contenido = ('<h1>COBRANZA</h1><p>Consulta de ambas empresas</p>'
                 '<form method="post"><input name="codigo" required placeholder="Codigo o nombre de vendedor" value="'
                 + h(consulta) + '"><button>Consultar</button></form>' + resultado + volver('/cartera'))
    return pagina('Cobranza', contenido)

@app.route('/recaudos')
def recaudos():
    try:
        resultado = consultar_recaudos()
    except Exception:
        app.logger.exception('Error en Recaudos')
        resultado = mensaje('ERROR AL CONSULTAR RECAUDOS. REVISE LOS EXCEL Y LOS PERIODOS.')
    contenido = ('<h1>RECAUDOS</h1><p>Control bimestral de presupuesto y recaudos por vendedor.</p>'
                 + resultado + AJUSTAR_RECAUDOS + volver('/'))
    return pagina('Recaudos', contenido)

if __name__ == '__main__':
    print('FABRILAR CONNECT - Servidor local iniciado')
    print('Inventarios - Cartera - Recaudos')
    app.run(host='127.0.0.1', port=5000, debug=False)
