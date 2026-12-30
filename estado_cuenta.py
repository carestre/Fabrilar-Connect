"""Fabrilar Connect: estado de cuenta, solo para uso desde ruta autenticada."""
from decimal import Decimal
from datetime import date
from html import escape
from io import BytesIO
from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, TableStyle, PageBreak, Spacer
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm

POR_PAGINA = 12

def _fecha(x):
    return x.strftime('%d/%m/%Y') if isinstance(x,date) else str(x)

def _moneda(x):
    return '$ '+format(Decimal(str(x)),',.2f')

def _partes(d):
    if not d.get('cliente') or not d.get('nit') or not d.get('empresas'):
        raise ValueError('Documento incompleto')
    paginas=[]
    for e in d['empresas']:
        if not e.get('nombre') or not e.get('corte'):raise ValueError('Empresa incompleta')
        fs=e.get('facturas',[])
        for f in fs:
            if not f.get('numero') or not f.get('emision') or int(f['dias'])<0:raise ValueError('Factura incompleta')
            Decimal(str(f['saldo']))
        for i in range(0,max(len(fs),1),POR_PAGINA):
            paginas.append((e,fs[i:i+POR_PAGINA],i+POR_PAGINA>=len(fs)))
    return paginas

def pantalla(d):
    partes=_partes(d)
    h=lambda x:escape(str(x))
    css='''<style>body{background:#eaf0f6;color:#183655;font:14px Arial;margin:0}.hoja{max-width:760px;margin:12px auto;padding:20px;background:white;border-radius:12px}h1{text-align:center}table{width:100%;border-collapse:collapse;font-size:12px}th{background:#173b63;color:white}td,th{padding:8px 4px;border-bottom:1px solid #ddd;text-align:right}td:first-child,th:first-child{text-align:left}.total{background:#e5f0ec;padding:12px;font-weight:bold}.pie{text-align:center;color:#567}.acciones{text-align:center;padding:12px}@media(max-width:480px){.hoja{padding:8px;margin:5px}table{font-size:10px}td,th{padding:6px 2px}}@media print{.acciones{display:none}.hoja{break-after:page;margin:0}}</style>'''
    out=['<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Estado de cuenta</title>',css,'</head><body>']
    total_grupo=sum((Decimal(str(f['saldo'])) for e in d['empresas'] for f in e['facturas']),Decimal(0))
    for n,(e,fs,ultima) in enumerate(partes,1):
        out.append('<section class="hoja"><h1>ESTADO DE CUENTA</h1><p><b>Cliente:</b> '+h(d['cliente'])+'<br><b>NIT:</b> '+h(d['nit'])+'</p><h2>'+h(e['nombre'])+'</h2><p>Fecha de corte: '+h(_fecha(e['corte']))+'</p><table><tr><th>Factura</th><th>Emision</th><th>Dias desde emision</th><th>Saldo COP</th></tr>')
        for f in fs:out.append('<tr><td>'+h(f['numero'])+'</td><td>'+h(_fecha(f['emision']))+'</td><td>'+h(f['dias'])+'</td><td>'+h(_moneda(f['saldo']))+'</td></tr>')
        out.append('</table>')
        if ultima:
            total=sum((Decimal(str(f['saldo'])) for f in e['facturas']),Decimal(0))
            out.append('<p class="total">TOTAL '+h(e['nombre'])+': '+h(_moneda(total))+'</p>')
        if n==len(partes) and len(d['empresas'])==2:out.append('<p class="total">TOTAL GRUPO: '+h(_moneda(total_grupo))+'</p>')
        out.append('<p>Dias desde la emision, no desde el vencimiento.</p><p class="pie">Hoja '+str(n)+' de '+str(len(partes))+'</p></section>')
    return ''.join(out)+'</body></html>'

def pdf(d):
    partes=_partes(d);buf=BytesIO();styles=getSampleStyleSheet();story=[]
    doc=SimpleDocTemplate(buf,pagesize=(210*mm,297*mm),leftMargin=14*mm,rightMargin=14*mm)
    total_grupo=sum((Decimal(str(f['saldo'])) for e in d['empresas'] for f in e['facturas']),Decimal(0))
    for n,(e,fs,ultima) in enumerate(partes,1):
        if n>1:story.append(PageBreak())
        story.append(Paragraph('ESTADO DE CUENTA',styles['Title']))
        for x in ['Cliente: '+str(d['cliente']),'NIT: '+str(d['nit']),'Empresa: '+str(e['nombre']),'Fecha de corte: '+_fecha(e['corte'])]:story.append(Paragraph(escape(x),styles['Normal']))
        story.append(Spacer(1,6*mm))
        rows=[['Factura','Emision','Dias emision','Saldo COP']]+[[str(f['numero']),_fecha(f['emision']),str(f['dias']),_moneda(f['saldo'])] for f in fs]
        t=Table(rows,colWidths=[35*mm,40*mm,35*mm,70*mm],repeatRows=1)
        t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#173b63')),('TEXTCOLOR',(0,0),(-1,0),colors.white),('GRID',(0,0),(-1,-1),.3,colors.lightgrey),('FONTSIZE',(0,0),(-1,-1),9)]))
        story.append(t)
        if ultima:
            total=sum((Decimal(str(f['saldo'])) for f in e['facturas']),Decimal(0))
            story.append(Paragraph('TOTAL '+escape(e['nombre'])+': '+escape(_moneda(total)),styles['Heading3']))
        if n==len(partes) and len(d['empresas'])==2:story.append(Paragraph('TOTAL GRUPO: '+escape(_moneda(total_grupo)),styles['Heading2']))
        story.append(Paragraph('Dias desde emision, no desde vencimiento. Hoja '+str(n)+' de '+str(len(partes)),styles['Normal']))
    doc.build(story)
    return buf.getvalue()
