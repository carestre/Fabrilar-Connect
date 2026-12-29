# Fabrilar Connect - Cartera por cliente
# Motor oficial, sin dependencias de ajustadores auxiliares.
from pathlib import Path
from pypdf import PdfReader
from decimal import Decimal
from datetime import date
from statistics import median
from html import escape
from functools import lru_cache
import hashlib
import re
import unicodedata
from rutas_fabrilar import actual as carpeta_actual

CLIENTE = re.compile(r"^\s*([A-Z][A-Z .&'\-]{0,8}\d{4})\s+(.+?)\s+(?:[A-Z]\s+)?N\.?\s*I\.?\s*T\.?\s*/\s*C\.?\s*C\.?", re.I)
FACTURA = re.compile(r"^\s*(\d{6})\s+\d{2}\s+([A-Z]{2}\d{2})\s+COP\b", re.I)
DINERO = re.compile(r"-?\d[\d,]*\.\d{2}")
MESES = re.compile(r"\*+\s*([A-Z]{3})\b")
FECHA = re.compile(r"\b(ENE|FEB|MAR|ABR|MAY|JUN|JUL|AGO|SEP|OCT|NOV|DIC)\s+(\d{1,2})/(\d{4})\b", re.I)
CORTE = re.compile(r"\bFECHA\s+(\d{2})/(\d{2})/(\d{2})\b", re.I)
PAGINA = re.compile(r"\bPAGINA\s+(\d+)\b", re.I)
NIT = re.compile(r"N\.?\s*I\.?\s*T\.?\s*/\s*C\.?\s*C\.?\s*([\d,.]+)", re.I)
MESNUM = {m:i for i,m in enumerate('ENE FEB MAR ABR MAY JUN JUL AGO SEP OCT NOV DIC'.split(),1)}
PERIODOS = ['POR VENCER','30 DIAS','60 DIAS','90 DIAS','120 DIAS','ANTERIOR']
CERO = Decimal('0.00')

def normalizar(texto):
    texto=unicodedata.normalize('NFD',str(texto).upper().strip())
    return ' '.join(''.join(c for c in texto if unicodedata.category(c)!='Mn').split())

def moneda(valor):
    return '${:,.2f}'.format(valor)

def localizar_pdf(empresa):
    if empresa not in ('comercializadora','fabrilar'):
        raise ValueError('EMPRESA NO VALIDA')
    carpeta=carpeta_actual('cartera',empresa)
    if not carpeta.is_dir():
        raise FileNotFoundError(str(carpeta))
    archivos=[p for p in carpeta.iterdir() if p.is_file() and p.suffix.lower()=='.pdf']
    if len(archivos)!=1:
        raise ValueError('DEBE HABER UN SOLO PDF VIGENTE EN '+str(carpeta))
    return archivos[0]

def buscar_pdf(empresa):
    return PdfReader(str(localizar_pdf(empresa)))

def _huella(archivo):
    h=hashlib.sha256()
    with archivo.open('rb') as f:
        for bloque in iter(lambda:f.read(1024*1024),b''):
            h.update(bloque)
    return h.hexdigest()

def configurar(paginas):
    muestras=[]; corte=None; encabezados=None
    for pagina in paginas:
        for linea in pagina.splitlines():
            texto=linea.upper()
            if corte is None:
                fecha=CORTE.search(texto)
                if fecha:
                    a,m,d=map(int,fecha.groups());corte=date(2000+a,m,d)
            if ('POR VENCER' in texto and 'ANTERIOR' in texto) or ('VENCIDO' in texto and 'POSTERIOR' in texto):
                meses=[m.group(1) for m in MESES.finditer(texto) if m.group(1) in MESNUM]
                if len(meses)==4: encabezados=meses
            if re.match(r'^\s*(TOTAL|SUBTOTAL)\s+EDADES\b',linea,re.I):
                importes=list(DINERO.finditer(linea))
                if len(importes)==7:
                    posiciones=[m.end() for m in importes[1:]]
                    if all(14<=b-a<=22 for a,b in zip(posiciones,posiciones[1:])):
                        muestras.append(posiciones)
    if not muestras or corte is None or encabezados is None:
        raise ValueError('NO SE RECONOCEN COLUMNAS O FECHA DEL PDF')
    columnas=[int(median(fila[i] for fila in muestras)) for i in range(6)]
    return columnas,corte

def leer_bandas(linea,columnas,desde):
    resultado=[CERO]*6;ocupadas=set()
    for importe in DINERO.finditer(linea,desde):
        distancias=[abs(importe.end()-x) for x in columnas]
        indice=distancias.index(min(distancias))
        if distancias[indice]>2 or indice in ocupadas:
            raise ValueError('POSICION DE IMPORTE NO RECONOCIDA')
        resultado[indice]=Decimal(importe.group().replace(',',''))
        ocupadas.add(indice)
    return resultado

@lru_cache(maxsize=4)
def _leer_clientes_cache(empresa,ruta,huella):
    pdf=PdfReader(ruta)
    bloques=[]
    for indice,pagina_pdf in enumerate(pdf.pages):
        texto=pagina_pdf.extract_text(extraction_mode='layout') or ''
        cabecera='\n'.join(texto.splitlines()[:7])
        numero=PAGINA.search(cabecera)
        bloques.append((int(numero.group(1)) if numero else None,indice,texto))
    numeros=[n for n,_,_ in bloques if n is not None]
    if len(numeros)>1 and numeros[0]>numeros[-1]:
        bloques.reverse()
    elif len(numeros)==len(bloques) and len(set(numeros))==len(bloques):
        bloques.sort(key=lambda x:x[0])
    paginas=[texto for _,_,texto in bloques]
    columnas,corte=configurar(paginas)
    registros=[];actual=None
    for pagina in paginas:
        for linea in pagina.splitlines():
            encontrado=CLIENTE.match(linea)
            if encontrado:
                if actual is not None:
                    actual['errores'].append('CLIENTE SIN TOT CLIE');registros.append(actual)
                nit=NIT.search(linea)
                actual={'empresa':empresa,'codigo':' '.join(encontrado.group(1).split()),
                        'nombre':' '.join(encontrado.group(2).split()),
                        'nit':re.sub(r'\D','',nit.group(1)) if nit else '',
                        'corte':corte,'facturas':[],'total':None,'bandas':None,'errores':[]}
                continue
            if actual is None:continue
            if re.match(r'^\s*TOT CLIE\b',linea,re.I):
                importes=list(DINERO.finditer(linea))
                if not importes:actual['errores'].append('TOTAL NO ENCONTRADO')
                else:
                    actual['total']=Decimal(importes[0].group().replace(',',''))
                    try:
                        actual['bandas']=leer_bandas(linea,columnas,importes[0].end())
                        sumas=[sum((factura['bandas'][i] for factura in actual['facturas']),CERO) for i in range(6)]
                        if sumas!=actual['bandas']:actual['errores'].append('FACTURAS NO COINCIDEN CON SUBTOTALES')
                        if sum(actual['bandas'])!=actual['total']:actual['errores'].append('BANDAS NO SUMAN TOTAL')
                    except ValueError as error:actual['errores'].append(str(error))
                registros.append(actual);actual=None;continue
            factura=FACTURA.match(linea)
            if factura:
                fechas=list(FECHA.finditer(linea))
                try:
                    if not fechas:raise ValueError('FECHA DE EMISION NO ENCONTRADA')
                    emision=fechas[0]
                    fecha_emision=date(int(emision.group(3)),MESNUM[emision.group(1).upper()],int(emision.group(2)))
                    saldos=leer_bandas(linea,columnas,factura.end())
                    actual['facturas'].append({'numero':factura.group(1),'emision':fecha_emision,
                                              'dias':(corte-fecha_emision).days,'bandas':saldos})
                except ValueError as error:
                    actual['errores'].append('FACTURA '+factura.group(1)+': '+str(error))
    if actual is not None:
        actual['errores'].append('CLIENTE SIN CIERRE AL FINAL DEL PDF');registros.append(actual)
    return registros

def leer_clientes(empresa):
    archivo=localizar_pdf(empresa)
    return _leer_clientes_cache(empresa,str(archivo.resolve()),_huella(archivo))

def localizar(consulta,registros):
    clave=normalizar(consulta);nit_buscado=re.sub(r'\D','',consulta)
    return [c for c in registros if clave in normalizar(c['codigo']) or clave in normalizar(c['nombre'])
            or (c['nit'] and nit_buscado==c['nit'])]

def consultar_cliente(consulta,empresa='comercializadora'):
    if not normalizar(consulta):return 'ESCRIBA UN CLIENTE'
    try:encontrados=localizar(consulta,leer_clientes(empresa))
    except (ValueError,FileNotFoundError,OSError) as error:return 'ERROR: '+str(error)
    if not encontrados:return 'CLIENTE NO ENCONTRADO'
    if len(encontrados)!=1:return 'VARIOS CLIENTES. CONSULTE POR NIT.'
    cliente=encontrados[0]
    salida=['EMPRESA: '+empresa.upper(),'CLIENTE: '+cliente['nombre'],'CODIGO: '+cliente['codigo'],
            'NIT: '+cliente['nit'],'CORTE: '+cliente['corte'].strftime('%d/%m/%Y')]
    if cliente['errores']:
        salida.append('NO VALIDADO: '+'; '.join(cliente['errores']));return '\n'.join(salida)
    salida.append('FACTURA | FECHA | DIAS | '+' | '.join(PERIODOS))
    for factura in cliente['facturas']:
        datos=[factura['numero'],factura['emision'].strftime('%d/%m/%Y'),str(factura['dias'])]
        datos += [moneda(v) for v in factura['bandas']]
        salida.append(' | '.join(datos))
    salida.append('TOTALES | '+' | '.join(moneda(v) for v in cliente['bandas']))
    salida.append('CARTERA TOTAL: '+moneda(cliente['total']))
    return '\n'.join(salida)

def consultar_ambas(consulta):
    if not normalizar(consulta):return 'ESCRIBA UN CLIENTE'
    empresas=('comercializadora','fabrilar');datos={};avisos=[];identificaciones=set()
    for empresa in empresas:
        try:registros=localizar(consulta,leer_clientes(empresa))
        except (ValueError,FileNotFoundError,OSError) as error:
            avisos.append(empresa.upper()+': '+str(error));continue
        if len(registros)>1:return 'VARIOS CLIENTES EN '+empresa.upper()+'. CONSULTE POR NIT.'
        if registros:
            datos[empresa]=registros[0]
            if registros[0]['nit']:identificaciones.add(registros[0]['nit'])
    if len(identificaciones)>1:return 'IDENTIFICACIONES DIFERENTES. NO SE PUEDEN CONSOLIDAR.'
    if identificaciones:
        nit=next(iter(identificaciones))
        for empresa in empresas:
            if empresa in datos:continue
            try:iguales=[c for c in leer_clientes(empresa) if c['nit']==nit]
            except (ValueError,FileNotFoundError,OSError):continue
            if len(iguales)==1:datos[empresa]=iguales[0]
    if not datos:return 'CLIENTE NO ENCONTRADO\n'+'\n'.join(avisos)
    salida=[];consolidados=[CERO]*6
    completo=len(datos)==2 and not avisos and len(identificaciones)==1
    for empresa in empresas:
        salida.append('\n=== '+empresa.upper()+' ===')
        if empresa not in datos:
            salida.append('SIN REGISTRO O PDF NO DISPONIBLE');completo=False;continue
        c=datos[empresa]
        salida += ['CLIENTE: '+c['nombre'],'CODIGO: '+c['codigo'],'NIT: '+c['nit'],
                   'CORTE: '+c['corte'].strftime('%d/%m/%Y')]
        if c['errores'] or c['bandas'] is None:
            salida.append('DATOS NO VALIDADOS: '+'; '.join(c['errores']));completo=False;continue
        salida.append('FACTURA | EMISION | DIAS | '+' | '.join(PERIODOS))
        for f in c['facturas']:
            salida.append(' | '.join([f['numero'],f['emision'].strftime('%d/%m/%Y'),str(f['dias'])]
                                   +[moneda(v) for v in f['bandas']]))
        salida.append('SUBTOTALES | '+' | '.join(moneda(v) for v in c['bandas']))
        salida.append('CARTERA '+empresa.upper()+': '+moneda(c['total']))
        consolidados=[a+b for a,b in zip(consolidados,c['bandas'])]
    salida.append('\n=== CONSOLIDADO ===')
    if completo:
        for periodo,importe in zip(PERIODOS,consolidados):salida.append(periodo+': '+moneda(importe))
        salida.append('TOTAL GRUPO: '+moneda(sum(consolidados)))
        if len({c['corte'] for c in datos.values()})>1:salida.append('AVISO: FECHAS DE CORTE DIFERENTES')
    else:salida.append('NO DISPONIBLE HASTA VALIDAR AMBAS EMPRESAS')
    salida+=avisos
    return '\n'.join(salida)

def consultar_cliente_html(consulta,empresa='comercializadora'):
    try:encontrados=localizar(consulta,leer_clientes(empresa))
    except (ValueError,FileNotFoundError,OSError) as error:return '<p>'+escape(str(error))+'</p>'
    if not encontrados:return '<p>CLIENTE NO ENCONTRADO</p>'
    if len(encontrados)!=1:return '<p>VARIOS CLIENTES. CONSULTE POR NIT O CODIGO.</p>'
    c=encontrados[0]
    informacion='<p>CLIENTE: '+escape(c['nombre'])+'<br>CODIGO: '+escape(c['codigo'])+'<br>CORTE: '+c['corte'].strftime('%d/%m/%Y')+'</p>'
    if c['errores'] or c['bandas'] is None:
        return informacion+'<p>NO VALIDADO: '+escape('; '.join(c['errores']))+'</p>'
    def fila(tipo,valores):return '<tr>'+''.join('<'+tipo+'>'+escape(str(v))+'</'+tipo+'>' for v in valores)+'</tr>'
    encabezados=['FACTURA','FECHA EMISION','DIAS']+PERIODOS
    filas=[]
    for f in c['facturas']:
        datos=[f['numero'],f['emision'].strftime('%d/%m/%Y'),f['dias']]+[moneda(v) if v else '0' for v in f['bandas']]
        filas.append(fila('td',datos))
    totales=['TOTAL','','']+[moneda(v) if v else '0' for v in c['bandas']]
    tabla='<div style="overflow-x:auto;max-width:100%"><table class="tabla-cartera"><thead>'+fila('th',encabezados)+'</thead><tbody>'+''.join(filas)+'</tbody><tfoot>'+fila('th',totales)+'</tfoot></table></div>'
    return informacion+tabla+'<p>CARTERA TOTAL: '+moneda(c['total'])+'</p>'

if __name__=='__main__':
    while True:
        consulta=input('\nCliente (SALIR para terminar): ').strip()
        if normalizar(consulta)=='SALIR':break
        print(consultar_ambas(consulta))
