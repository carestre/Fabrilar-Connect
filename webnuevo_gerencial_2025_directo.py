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

def buscar_vendedor_ambas(consulta):
    clave = normalizar(consulta)
    datos, avisos, codigo = {}, [], None
    for empresa in EMPRESAS:
        try:
            registros = leer_vendedores(empresa)
        except Exception as error:
            avisos.append(empresa.upper() + ': ' + str(error))
            continue
        encontrados = [v for v in registros.values() if clave in normalizar(v['codigo']) or clave in normalizar(v['nombre'])]
        if len(encontrados) > 1:
            return {}, avisos, 'VARIOS VENDEDORES. CONSULTE POR CODIGO EXACTO.'
        if encontrados:
            vendedor = encontrados[0]
            if codigo is not None and vendedor['codigo'] != codigo:
                return {}, avisos, 'VENDEDORES DISTINTOS. NO SE CONSOLIDAN.'
            codigo = vendedor['codigo']
            datos[empresa] = vendedor
    if not datos:
        return {}, avisos, 'VENDEDOR NO ENCONTRADO'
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


# Modulo Gerencial: primera pantalla independiente de prueba.
@app.route('/gerencial')
def modulo_gerencial():
    contenido = ('<h1>MODULO GERENCIAL</h1>'
                 '<p>Primera etapa: Analisis de Ventas.</p>'
                 '<a class="boton" href="/gerencial/ventas">ANALISIS DE VENTAS</a>'
                 + volver('/'))
    return pagina('Modulo Gerencial', contenido)

@app.route('/gerencial/ventas', methods=['GET', 'POST'])
def analisis_ventas():
    import unicodedata, importlib.util, calendar
    from pathlib import Path
    from datetime import date
    from collections import defaultdict
    from html import escape as esc
    def norm(v):
        t=''.join(c for c in unicodedata.normalize('NFKD',str(v or '').upper()) if not unicodedata.combining(c))
        return ' '.join(t.replace('.', ' ').replace(',', ' ').split())
    def fmt(v,d=0): return format(v, ',.'+str(d)+'f')
    def campo(label,key,value,placeholder='Código o nombre parcial'):
        return '<label style="display:block;margin:8px 0">'+label+'<br><input style="width:100%;max-width:360px" name="'+key+'" value="'+esc(value,quote=True)+'" placeholder="'+placeholder+'"></label>'
    raiz=Path(__file__).resolve().parent
    f={k:request.form.get(k,'').strip() for k in ('proveedor','referencia','color','vendedor')}
    empresa=request.form.get('empresa','grupo')
    if empresa not in ('grupo','comercializadora','fabrilar'): empresa='grupo'
    periodo_texto=request.form.get('periodo',request.args.get('periodo','2025')).strip()
    meses={'enero':1,'febrero':2,'marzo':3,'abril':4,'mayo':5,'junio':6,'julio':7,'agosto':8,'septiembre':9,'setiembre':9,'octubre':10,'noviembre':11,'diciembre':12}
    def interpretar_uno(t):
        t=norm(t).lower()
        anos=re.findall(r'\b20\d{2}\b',t)
        if len(anos)!=1: raise ValueError('Indica un año en cada periodo: 2025 o enero 2026.')
        y=int(anos[0]); ms=[v for k,v in meses.items() if re.search(r'\b'+k+r'\b',t)]
        if 'semestre' in t:
            n=2 if re.search(r'\b(segundo|2)\b',t) else 1
            return date(y,6*n-5,1),date(y,6*n,calendar.monthrange(y,6*n)[1])
        if 'trimestre' in t:
            n=next((int(x) for x in re.findall(r'\b[1-4]\b',t)),1)
            return date(y,3*n-2,1),date(y,3*n,calendar.monthrange(y,3*n)[1])
        if len(set(ms))==1:
            m=ms[0];return date(y,m,1),date(y,m,calendar.monthrange(y,m)[1])
        if not ms:return date(y,1,1),date(y,12,31)
        raise ValueError('Periodo ambiguo. Escribe un mes o año completo.')
    def interpretar(t):
        t=norm(t).lower()
        if t.startswith('compara ') or t.startswith('comparar '):
            partes=re.split(r'\bcon\b|\bvs\b',t,maxsplit=1)
            if len(partes)!=2:raise ValueError('Ejemplo: compara enero 2025 con enero 2026')
            return [interpretar_uno(re.sub(r'^compar(?:a|ar)\s+','',partes[0])),interpretar_uno(partes[1])]
        return [interpretar_uno(t)]
    seleccionados={k:request.form.get('elegido_'+k,'') for k in f}
    contenido='<h1>ANÁLISIS DE VENTAS</h1><p>Combina los filtros que necesites. Un campo vacío significa todos.</p>'
    empresa='grupo'
    contenido+='<form method="post"><p><label>PERIODO <input name="periodo" style="width:380px;max-width:100%" value="'+esc(periodo_texto,quote=True)+'" placeholder="compara enero 2025 con enero 2026"></label></p>'
    contenido+='<div style="display:flex;flex-wrap:wrap;gap:18px">'
    for k,label in [('proveedor','Proveedor'),('referencia','Referencia'),('color','Color (vacío = todos)'),('vendedor','Vendedor')]:
        contenido+='<div>'+campo(label,k,f[k])+'</div>'
    contenido+='</div><p>Ejemplos: 2025 · enero 2026 · primer semestre 2025 · compara enero 2025 con enero 2026</p>'
    for k,v in seleccionados.items():
        if v: contenido+='<input type="hidden" name="elegido_'+k+'" value="'+esc(v,quote=True)+'">'
    contenido+='<p><button type="submit">CONSULTAR VENTAS</button> <a class="volver" href="/gerencial/ventas">NUEVA BÚSQUEDA</a></p></form>'
    if request.method=='POST':
        try:
            intervalos=[(ini,fin,'PERIODO '+str(i+1)) for i,(ini,fin) in enumerate(interpretar(periodo_texto))]
            motor_archivo=raiz/'motor de ventas.py'
            if not motor_archivo.is_file(): raise ValueError('No se encuentra motor de ventas.py')
            spec=importlib.util.spec_from_file_location('motor_consulta_gerencial',motor_archivo)
            motor=importlib.util.module_from_spec(spec);spec.loader.exec_module(motor)
            libros,errores=motor.load_all(raiz)
            if errores: raise ValueError('Revisar archivos: '+'; '.join(errores[:4]))
            # Equivalencias confirmadas por Carlos. Nunca inferir identidad solo por parecido.
            vendedor_alias={norm('BERMUDEZ ALBEIRO'):'BERMUDEZ ALBEIRO',norm('BERMUDEZ VARGAS JESUS ALBEIRO'):'BERMUDEZ ALBEIRO',norm('MAYORGA ADRIANA'):'MAYORGA ADRIANA',norm('MAYORGA SALAS ADRIANA SUSANA'):'MAYORGA ADRIANA'}
            # Reglas comerciales aprobadas. No se alteran los datos originales.
            familias={
                'BOSTON':{'0030086','0030087'},
                'SEDA MARROQUINERA':{'0030150','0030151','1130150','3315000'},
                'LINO FLEX':{'0005001','0005002'},
                'RIB QUARZO':{'0011855','0011857'},
                'TELA IMPERMEABLE':{'0030084','3014400'},
            }
            por_codigo={codigo:familia for familia,codigos in familias.items() for codigo in codigos}
            def piezas(r):
                original=str(r.get('articulo','') or r.get('item','') or '').strip().upper()
                partes=original.split()
                referencia=str(r.get('referencia','') or (partes[0] if partes else '')).split()[0].upper()
                letra=partes[1] if len(partes)>2 else ''
                color=partes[2] if len(partes)>2 else str(r.get('color_codigo','') or '').strip().upper()
                return referencia,letra,color
            def nombres(r):
                ref,letra,color=piezas(r)
                desc=str(r.get('producto','') or r.get('descripcion','') or '')
                if 'CINTA' in norm(desc).split():
                    familia='CINTA'
                else:
                    familia=por_codigo.get(ref,ref)
                # La letra I o el prefijo 00 del COLOR indican importacion.
                # Fabrilar es importada salvo registro nacional explicito futuro.
                nacional_explicito=bool(r.get('proveedor_nacional_confirmado',False))
                importado=(r['empresa']=='fabrilar' and not nacional_explicito) or (r['empresa']=='comercializadora' and (letra=='I' or color.startswith('00')))
                prov='SAN GIMINIANO INVESTMENT CORP' if importado else str(r.get('proveedor',''))
                ven=vendedor_alias.get(norm(r['vendedor']),r['vendedor'])
                return {'proveedor':prov,'referencia':familia,'color':color,'vendedor':ven}
            def nombre_comercial(r):
                n=nombres(r)
                ref,_,_=piezas(r)
                desc=norm(r.get('producto','') or r.get('descripcion',''))
                # No confundir ANTIFLUIDO con ANTIFLUIDO LICRADO.
                if 'ANTIFLUIDO LICRADO' in desc: return 'ANTIFLUIDO LICRADO'
                if 'ANTIFLUIDO' in desc: return 'ANTIFLUIDO'
                if 'INDIGO TRONIC' in desc: return 'INDIGO TRONIC'
                if 'INDIGO AZUL' in desc: return 'INDIGO AZUL'
                if 'GABARDINA TEMPO' in desc: return 'GABARDINA TEMPO'
                if 'GABARDINA POLIESTER' in desc: return 'GABARDINA POLIESTER'
                if 'INTERLON' in desc or 'ENTRETELA 2057' in desc: return ref
                if 'RIB PLATINO' in desc: return 'RIB PLATINO'
                if n['referencia'] != ref: return n['referencia']
                return ref
            def filtrar(rows):
                campos={'proveedor':('proveedor_codigo','proveedor'),
                        'referencia':('referencia','producto'),
                        'color':('color_codigo',),
                        'vendedor':('vendedor_codigo','vendedor')}
                for k,texto in f.items():
                    if not texto: continue
                    coincidencias=defaultdict(list)
                    nombres_grupo={}
                    for r in rows:
                        n=nombres(r)
                        etiquetas=[n[k]]+[r.get(z,'') for z in campos[k]]
                        if k=='referencia':
                            ref,_,_=piezas(r)
                            etiquetas += [nombre_comercial(r),ref,ref.lstrip('0') or '0',r.get('articulo','')]
                        if k=='proveedor':
                            etiquetas += [r.get('proveedor',''),r.get('proveedor_codigo','')]
                        if not any(norm(texto) in norm(x) for x in etiquetas):continue
                        if k=='referencia':
                            comercial=nombre_comercial(r)
                            prov=n['proveedor']
                            identidad=norm(comercial)+'||'+norm(prov)
                            etiqueta=comercial+' | '+prov
                        else:
                            identidad=norm(n[k]) if k in ('proveedor','vendedor') else str(n[k]).strip().upper()
                            etiqueta=n[k]
                        if identidad:
                            coincidencias[identidad].append(r)
                            nombres_grupo[identidad]=etiqueta
                    elegido=seleccionados[k]
                    if elegido=='__TODOS__' and k=='referencia':
                        rows=[r for rr in coincidencias.values() for r in rr]
                    elif elegido and elegido in coincidencias:
                        rows=coincidencias[elegido]
                    elif len(coincidencias)>1:
                        if k=='referencia':
                            # Opcion global: todos los proveedores de esta busqueda.
                            opciones=[('__TODOS__','TODOS LOS PROVEEDORES | '+texto.upper())]
                        else: opciones=[]
                        opciones += [(identidad,nombres_grupo[identidad]) for identidad in sorted(coincidencias)[:80]]
                        return None,k,opciones
                    else:
                        rows=[r for rr in coincidencias.values() for r in rr]
                return rows,None,[]
            resultados=[]
            for inicio,fin,titulo in intervalos:
                escogidos=[];parciales=[]
                for libro in libros:
                    if empresa!='grupo' and libro['empresa']!=empresa: continue
                    if libro['fin']<inicio or libro['inicio']>fin: continue
                    if libro['inicio']<inicio or libro['fin']>fin: parciales.append(Path(libro['archivo']).name)
                    else: escogidos.append(libro)
                if parciales:
                    raise ValueError('El intervalo corta archivos acumulados que no tienen fechas por operación: '+', '.join(parciales[:5])+'. Elige un periodo completo disponible; no se prorratearán ventas.')
                if not escogidos: raise ValueError('No hay informes completos para '+titulo+'. No se interpretará como ventas cero.')
                registros=[r for libro in escogidos for r in libro['filas'] if motor.clasificar(r)=='COMERCIAL']
                registros,pendiente,opciones=filtrar(registros)
                if pendiente:
                    contenido+='<h2>Elige '+esc(pendiente)+'</h2><p>Se encontraron varias coincidencias. Selecciona una:</p>'
                    for identidad,etiqueta in opciones:
                        contenido+='<form method="post" style="display:inline-block;margin:4px">'
                        for key,value in [('empresa',empresa),('periodo',periodo_texto)]+list(f.items()):
                            contenido+='<input type="hidden" name="'+key+'" value="'+esc(value,quote=True)+'">'
                        for key,value in seleccionados.items():
                            if value: contenido+='<input type="hidden" name="elegido_'+key+'" value="'+esc(value,quote=True)+'">'
                        contenido+='<button type="submit" name="elegido_'+pendiente+'" value="'+esc(identidad,quote=True)+'">'+esc(str(etiqueta))+'</button></form>'
                    return pagina('Análisis de Ventas',contenido+volver('/gerencial'))
                resultados.append((titulo,inicio,fin,registros,escogidos))
            for titulo,inicio,fin,registros,escogidos in resultados:
                contenido+='<h2>'+titulo+': '+inicio.isoformat()+' a '+fin.isoformat()+'</h2>'
                encabezados=['VENDEDOR','METROS NETOS','VALOR NETO (COP)']
                for emp in ('comercializadora','fabrilar'):
                    rr=[r for r in registros if r['empresa']==emp]
                    agrupado=defaultdict(lambda:[Decimal('0'),Decimal('0')])
                    for r in rr:
                        ven=nombres(r)['vendedor'] or '(sin vendedor)'
                        agrupado[ven][0]+=r['neta'];agrupado[ven][1]+=r['valor']
                    filas=[[k,fmt(v[0],2),fmt(v[1])] for k,v in sorted(agrupado.items())]
                    total_m=sum((r['neta'] for r in rr),Decimal('0'))
                    total_v=sum((r['valor'] for r in rr),Decimal('0'))
                    contenido+='<h3>'+emp.upper()+'</h3>'+tabla(encabezados,filas or [['Sin coincidencias','','']],['TOTAL '+emp.upper(),fmt(total_m,2),fmt(total_v)])
                agrupado_grupo=defaultdict(lambda:[Decimal('0'),Decimal('0')])
                for r in registros:
                    ven=nombres(r)['vendedor'] or '(sin vendedor)'
                    agrupado_grupo[ven][0]+=r['neta'];agrupado_grupo[ven][1]+=r['valor']
                filas_grupo=[[k,fmt(v[0],2),fmt(v[1])] for k,v in sorted(agrupado_grupo.items())]
                contenido+='<h3>CONSOLIDADO DEL GRUPO</h3>'+tabla(encabezados,filas_grupo or [['Sin coincidencias','','']],['TOTAL GRUPO',fmt(sum((r['neta'] for r in registros),Decimal('0')),2),fmt(sum((r['valor'] for r in registros),Decimal('0')))])
                contenido+='<p>Fuente: '+esc(', '.join(Path(libro['archivo']).name for libro in escogidos))+'. Clasificación comercial del Motor V11. Se mantienen los códigos originales en los Excel.</p>'
        except Exception as error:
            contenido+=mensaje('No se pudo completar la consulta: '+str(error))
    return pagina('Análisis de Ventas',contenido+volver('/gerencial'))

if __name__ == '__main__':
    print('FABRILAR CONNECT - Servidor local iniciado')
    print('Inventarios - Cartera - Recaudos')
    app.run(host='127.0.0.1', port=5000, debug=False)
