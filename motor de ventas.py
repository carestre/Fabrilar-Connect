from rutas_fabrilar import ventas_actual, ventas_historico
# Fabrilar Connect - Consulta historica 2024-2025 y operativa 2026 en adelante
# Requiere: pip install openpyxl
import re, csv, json, argparse
from pathlib import Path
from datetime import date
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from openpyxl import load_workbook

HEADERS=['Vend','Nombre Vendedor','Prov','Nombre Proveedor','Item','Descripcion','Unid','Cant Venta','Cant Devuelta','Cant Vta Neta','Vr Venta Neta']
MONTHS=['enero','febrero','marzo','abril','mayo','junio','julio','agosto','septiembre','octubre','noviembre','diciembre']

def num(v):
    try: return Decimal(str(v if v is not None else 0))
    except (InvalidOperation, ValueError): raise ValueError('Cantidad no numerica: '+str(v))

def read_book(path, company):
    wb=load_workbook(path,read_only=True,data_only=True)
    ws=wb.active
    top=list(ws.iter_rows(min_row=1,max_row=8,values_only=True))
    label=' '.join(str(r[0] or '') for r in top)
    match=re.search(r'desde\s+(\d{4})/(\d{2})/(\d{2})\s+hasta\s+(\d{4})/(\d{2})/(\d{2})',label,re.I)
    if not match: raise ValueError('No se encontro el periodo dentro del informe')
    a,b,c,d,e,f=map(int,match.groups()); start=date(a,b,c); end=date(d,e,f)
    if end<start: raise ValueError('Periodo invertido')
    header=None; rows=[]; source_total=None; subtotal_count=0
    for i,values in enumerate(ws.iter_rows(values_only=True),start=1):
        vals=list(values[:11])+[None]*max(0,11-len(values))
        if vals[:3]==HEADERS[:3]: header=i; continue
        if header is None or i<=header: continue
        if str(vals[3] or '').strip().lower().startswith('total general'):
            source_total=[num(x) for x in vals[7:11]]; continue
        if str(vals[3] or '').strip().lower().startswith('totales'):
            subtotal_count+=1; continue
        if not vals[0] or not vals[4]: continue
        row={'empresa':company,'archivo':path.name,'inicio':start.isoformat(),'fin':end.isoformat(),
             'vendedor_codigo':str(vals[0]).strip(),'vendedor':str(vals[1] or '').strip(),
             'proveedor_codigo':str(vals[2] or '').strip(),'proveedor':str(vals[3] or '').strip(),
             'articulo':str(vals[4]).strip(),'producto':str(vals[5] or '').strip(),
             'unidad':str(vals[6] or '').strip()}
        # Conservar articulo completo; la referencia y el color se separan por el marcador A/I.
        m=re.match(r'^(.+?)\s+([AI])\s+(.+)$',row['articulo'],re.I)
        row['referencia']=m.group(1).strip() if m else row['articulo']
        row['marca_codigo']=m.group(2).upper() if m else ''
        row['color_codigo']=m.group(3).strip() if m else ''
        row['venta'],row['devolucion'],row['neta'],row['valor']=[num(v) for v in vals[7:11]]
        if row['venta']-row['devolucion']!=row['neta']:
            raise ValueError(f'Fila {i}: cantidad neta no coincide')
        rows.append(row)
    if header is None: raise ValueError('Encabezados no encontrados')
    sums=[sum((r[k] for r in rows),Decimal(0)) for k in ['venta','devolucion','neta','valor']]
    if source_total is not None and any(abs(x-y)>Decimal('0.02') for x,y in zip(sums,source_total)):
        raise ValueError('Total general no coincide con las filas de detalle')
    return {'archivo':str(path),'empresa':company,'inicio':start,'fin':end,'filas':rows,'subtotales':subtotal_count,'total_validado':source_total is not None}

def overlaps(a,b): return a['inicio']<=b['fin'] and b['inicio']<=a['fin']

def load_all(root):
    """Selecciona el vigente por empresa y mes sin duplicar historicos."""
    books, errors = [], []
    for company in ('fabrilar', 'comercializadora'):
        historico = ventas_historico(company)
        actual = ventas_actual(company)
        candidatos = []
        for base, es_actual in ((historico, False), (actual, True)):
            if not base.is_dir():
                if es_actual:
                    errors.append(f'Carpeta actual no encontrada: {base}')
                continue
            for path in sorted(base.rglob('*.xlsx')):
                if path.name.startswith('~$'):
                    continue
                # La carpeta historica nunca aporta versiones de mes actual.
                if not es_actual and 'mes actual' in [p.lower() for p in path.parts]:
                    continue
                try:
                    book = read_book(path, company)
                    book['_vigente'] = es_actual
                    candidatos.append(book)
                except Exception as ex:
                    errors.append(f'{path.name}: {ex}')
        vigentes = [b for b in candidatos if b['_vigente']]
        # Dos archivos vigentes para un mismo periodo son un error real.
        for i, a in enumerate(vigentes):
            for b in vigentes[i+1:]:
                if overlaps(a, b):
                    errors.append(f'PERIODOS SUPERPUESTOS {company}: {Path(a["archivo"]).name} y {Path(b["archivo"]).name}')
        for book in candidatos:
            if not book['_vigente']:
                coincidentes = [v for v in vigentes if overlaps(book, v)]
                if coincidentes:
                    # Solo sustituir una version anterior del mismo mes,
                    # con inicio identico y fin no posterior al vigente.
                    if len(coincidentes) == 1 and coincidentes[0]['inicio'] == book['inicio'] and coincidentes[0]['fin'] >= book['fin']:
                        continue
                    errors.append(f'PERIODOS SUPERPUESTOS {company}: {Path(book["archivo"]).name} y {Path(coincidentes[0]["archivo"]).name}')
                    continue
            books.append(book)
        group = sorted((b for b in books if b['empresa'] == company), key=lambda b: b['inicio'])
        for a, b in zip(group, group[1:]):
            if overlaps(a, b):
                errors.append(f'PERIODOS SUPERPUESTOS {company}: {Path(a["archivo"]).name} y {Path(b["archivo"]).name}')
    return books, errors

def selected(book,year,period,number):
    if period=='anual': a,b=date(year,1,1),date(year,12,31)
    elif period=='mes': a=date(year,number,1); b=date(year+int(number==12),number%12+1,1).fromordinal(date(year+int(number==12),number%12+1,1).toordinal()-1)
    elif period=='trimestre': a=date(year,3*number-2,1); month=3*number; b=date(year+int(month==12),month%12+1,1).fromordinal(date(year+int(month==12),month%12+1,1).toordinal()-1)
    elif period=='semestre': a=date(year,6*number-5,1); month=6*number; b=date(year+int(month==12),month%12+1,1).fromordinal(date(year+int(month==12),month%12+1,1).toordinal()-1)
    else: raise ValueError('Periodo no reconocido')
    return a<=book['inicio'] and book['fin']<=b, overlaps(book,{'inicio':a,'fin':b}),a,b

# Reglas comerciales configurables de esta version.
PROVEEDORES_GRUPO = {'SHA001', 'WUY001', 'RIC001', 'YAM001', 'YUE001', 'SAN001', 'SUZ001'}
NOMBRE_GRUPO = 'SAN GIMINIANO INVESTMENT CORP'  # Nombre comercial confirmado por Carlos.

def clasificar(r):
    desc = r['producto'].upper()
    prov = r['proveedor'].upper()
    if desc.strip() in {'INTERESES', 'INTERESES MORA', 'INTERESES DE MORA'}:
        return 'EXCLUIDO_INTERESES'
    # Colorantes: operaciones de materias primas excluidas del analisis comercial.
    # Coincidencia explicita por articulo y descripcion; conservar para auditoria.
    if (r['articulo'].strip().upper() == '29144 A COLORANT'
            and 'COLORANTES' in desc):
        return 'EXCLUIDO_MATERIA_PRIMA_COLORANTES'
    if (r['empresa']=='comercializadora' and r['proveedor'].upper()=='VARIOS'
            and r['articulo']=='SANSON A 0000' and desc.strip()=='LINO SANSON BLANCO'):
        return 'EXCLUIDO_AUTORIZADO'
    if r['empresa']=='comercializadora' and prov.strip().startswith('MICRODENIER'):
        return 'EXCLUIDO_CRUCE_PROVEEDOR_MICRODENIER'
    if not r['proveedor_codigo'] or not prov or prov in {'VARIOS','SIN PROVEEDOR','NO DEFINIDO','SIN ASIGNAR'}:
        return 'PENDIENTE_PROVEEDOR'
    return 'COMERCIAL'

def main():
    ap=argparse.ArgumentParser(description='Fabrilar Connect: ventas por proveedor, referencia, producto, color y vendedor')
    ap.add_argument('--raiz',required=True,help='Carpeta FABRILAR CONECT DEMO que contiene ventas')
    ap.add_argument('--ano',type=int,required=True)
    ap.add_argument('--periodo',choices=['anual','semestre','trimestre','mes'],default='anual')
    ap.add_argument('--numero',type=int,default=1,help='Numero de mes (1-12), trimestre (1-4) o semestre (1-2)')
    ap.add_argument('--empresa',choices=['fabrilar','comercializadora','ambas'],default='fabrilar')
    ap.add_argument('--salida',default='resultado_ventas.csv')
    ap.add_argument('--resumen-proveedores',action='store_true',help='Genera resumen comercial por proveedor, empresa y unidad')
    ap.add_argument('--exclusiones',default='',help='JSON opcional con codigos exactos de articulos a excluir, validados previamente')
    args=ap.parse_args()
    if not (2024<=args.ano<=9998): ap.error('Ano no valido')
    limit={'anual':1,'semestre':2,'trimestre':4,'mes':12}[args.periodo]
    if not 1<=args.numero<=limit: ap.error('Numero fuera de rango')
    root=Path(args.raiz)
    books,errors=load_all(root)
    for msg in errors: print('ADVERTENCIA:',msg)
    if any('SUPERPUESTOS' in e for e in errors): raise SystemExit('Se detiene para evitar duplicacion de periodos')
    excludes=set()
    if args.exclusiones:
        rules=json.loads(Path(args.exclusiones).read_text(encoding='utf-8'))
        excludes={str(x).strip() for x in rules.get('articulos_excluidos',[])}
    chosen=[]; partial=[]; a=b=None
    for book in books:
        if args.empresa!='ambas' and book['empresa']!=args.empresa: continue
        yes,touch,a,b=selected(book,args.ano,args.periodo,args.numero)
        if yes: chosen.append(book)
        elif touch: partial.append(Path(book['archivo']).name)
    if partial:
        raise SystemExit('Consulta no disponible: archivos cubren solo parcialmente el periodo solicitado: '+', '.join(partial))
    if not chosen: raise SystemExit('No hay archivos para el periodo seleccionado')
    # Comprobar cobertura exacta del periodo: sin huecos.
    for company in sorted(set(book['empresa'] for book in chosen)):
        group=sorted((x for x in chosen if x['empresa']==company),key=lambda x:x['inicio'])
        cursor=a
        for book in group:
            if book['inicio']>cursor: print('ADVERTENCIA: Faltan dias desde',cursor,'hasta',book['inicio'])
            cursor=max(cursor, date.fromordinal(book['fin'].toordinal()+1))
        if cursor<=b: print('ADVERTENCIA: Periodo incompleto para',company,'desde',cursor,'hasta',b)
    groups=defaultdict(lambda:[Decimal(0)]*4)
    excluded=defaultdict(lambda:[Decimal(0)]*4)
    pending=defaultdict(lambda:[Decimal(0)]*4)
    auditoria=[]
    fields=['empresa','proveedor','articulo','referencia','marca_codigo','producto','color_codigo','vendedor_codigo','vendedor']
    for book in chosen:
        for r in book['filas']:
            # La columna proveedor es el nombre normalizado que se usa en las consultas.
            # No agregar proveedor_codigo al agrupamiento: dividiria el proveedor unificado.
            original=r['proveedor']
            r['proveedor'] = original
            key=tuple(r[k] for k in fields)
            r['proveedor'] = original
            estado=clasificar(r)
            auditoria.append([r['empresa'],r['archivo'],r['inicio'],r['fin'],
                              r['proveedor_codigo'],r['proveedor'],key[1],r['articulo'],
                              r['vendedor_codigo'],r['unidad'],estado,
                              *[str(r[k]) for k in ['venta','devolucion','neta','valor']]])
            if r['articulo'] in excludes or estado.startswith('EXCLUIDO_'):
                target=excluded
            elif estado=='PENDIENTE_PROVEEDOR':
                target=pending
            else:
                target=groups
            for j,k in enumerate(['venta','devolucion','neta','valor']): target[key][j]+=r[k]
    out=Path(args.salida)
    out.parent.mkdir(parents=True,exist_ok=True)
    with out.open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.writer(f,delimiter=';')
        writer.writerow(fields+['cantidad_vendida','cantidad_devuelta','cantidad_neta','valor_neto'])
        for key,values in sorted(groups.items()): writer.writerow(list(key)+[str(v) for v in values])
    if args.resumen_proveedores:
        resumen=defaultdict(lambda:[Decimal(0)]*4)
        for key,vals in groups.items():
            for j,v in enumerate(vals): resumen[(key[0],key[1])][j]+=v
        destino=out.with_name(out.stem+'_resumen_proveedores.csv')
        with destino.open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.writer(f,delimiter=';');w.writerow(['empresa','proveedor','cantidad_vendida_metros','cantidad_devuelta_metros','cantidad_neta_metros','valor_neto'])
            for key,vals in sorted(resumen.items()):w.writerow([*key,*map(str,vals)])
            if args.empresa=='ambas':
                consol=defaultdict(lambda:[Decimal(0)]*4)
                for (empresa,proveedor),vals in resumen.items():
                    for j,v in enumerate(vals):consol[(proveedor,)][j]+=v
                for (proveedor,),vals in sorted(consol.items()):w.writerow(['CONSOLIDADO',proveedor,*map(str,vals)])
        print('Resumen por proveedor:',destino)
        ruta=out.with_name(out.stem+'_totales_proveedor.csv')
        with ruta.open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.writer(f,delimiter=';');w.writerow(['empresa','proveedor','valor_neto'])
            for (empresa,proveedor),vals in sorted(resumen.items()):w.writerow([empresa,proveedor,str(vals[3])])
        ruta=out.with_name(out.stem+'_referencias.csv')
        with ruta.open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.writer(f,delimiter=';');w.writerow(fields+['cantidad_vendida_metros','cantidad_devuelta_metros','cantidad_neta_metros','valor_neto'])
            for key,vals in sorted(groups.items()):w.writerow([*key,*map(str,vals)])
    auditfile=out.with_name(out.stem+'_auditoria.csv')
    with auditfile.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f,delimiter=';')
        w.writerow(['empresa','archivo','inicio','fin','proveedor_codigo_original',
                    'proveedor_original','proveedor','articulo','vendedor_codigo','unidad',
                    'clasificacion','cantidad_vendida','cantidad_devuelta','cantidad_neta','valor_neto'])
        w.writerows(auditoria)
    print('Auditoria:',auditfile)
    # Archivos separados para auditoria y decisiones manuales.
    for etiqueta, datos in [('excluidos',excluded),('pendientes_proveedor',pending)]:
        destino=out.with_name(out.stem+'_'+etiqueta+'.csv')
        with destino.open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.writer(f,delimiter=';')
            w.writerow(fields+['cantidad_vendida','cantidad_devuelta','cantidad_neta','valor_neto'])
            for key,values in sorted(datos.items()): w.writerow(list(key)+[str(v) for v in values])
        print('Control:',destino,'| Grupos:',len(datos))
    print('Archivos incluidos:',*[Path(x['archivo']).name for x in chosen],sep='\n - ')
    print('Archivo generado:',out,'| Grupos:',len(groups))
    print('Exclusiones aplicadas:',len(excluded),'| Pendientes proveedor:',len(pending),'| Materias primas requieren identificacion adicional')
    print('NOTA: El archivo de origen no incluye cliente comprador; no se puede inferir Textilia como cliente.')
    print('NOTA: Por decision comercial, todas las cantidades se interpretan como metros; unidad original conservada en auditoria.')



from datetime import timedelta
def validar_todo():
    BASE = Path(__file__).resolve().parent
    COLUMNAS = ['empresa', 'archivo', 'fecha_inicio', 'fecha_fin', 'tipo', 'estado',
                'detalle', 'proveedor_original', 'codigo_proveedor', 'articulo',
                'producto', 'unidad', 'cantidad_neta', 'valor_neto']
    reporte = []
    libros = []

    def anotar(empresa, archivo, inicio='', fin='', tipo='', estado='', detalle='',
               proveedor='', codigo='', articulo='', producto='', unidad='', cantidad='', valor=''):
        reporte.append([empresa, archivo, str(inicio), str(fin), tipo, estado, detalle,
                        proveedor, codigo, articulo, producto, unidad, str(cantidad), str(valor)])

    def tipo_periodo(a, b):
        if a.year == b.year and a.month == 1 and a.day == 1 and b.month == 12 and b.day == 31:
            return 'ANUAL'
        siguiente = (date(a.year + 1, 1, 1) if a.month == 12 else date(a.year, a.month + 1, 1))
        if a.day == 1 and b == siguiente - timedelta(days=1):
            return 'MENSUAL'
        return 'PARCIAL/OTRO'

    libros, errores = load_all(BASE)
    for error in errores:
        anotar("GENERAL", "", estado="ERROR", detalle=error)
    for libro in libros:
        empresa = libro["empresa"]
        tipo = tipo_periodo(libro['inicio'], libro['fin'])
        total_neto = sum((r['neta'] for r in libro['filas']), Decimal(0))
        total_valor = sum((r['valor'] for r in libro['filas']), Decimal(0))
        anotar(empresa, Path(libro["archivo"]).name, libro['inicio'], libro['fin'], tipo,
               'OK' if libro['total_validado'] else 'REVISAR',
               'Total del origen conciliado' if libro['total_validado'] else 'No se identifico total general',
               cantidad=total_neto, valor=total_valor)
        for r in libro['filas']:
            estado = clasificar(r)
            if estado == 'COMERCIAL':
                continue
            anotar(empresa, Path(libro["archivo"]).name, libro['inicio'], libro['fin'], tipo,
                   estado, 'Operacion separada de las estadisticas comerciales',
                   r['proveedor'], r['proveedor_codigo'], r['articulo'], r['producto'],
                   r['unidad'], r['neta'], r['valor'])
    for empresa in ('fabrilar', 'comercializadora'):
        ordenados = sorted((b for b in libros if b['empresa'] == empresa), key=lambda x: x['inicio'])
        for anterior, actual in zip(ordenados, ordenados[1:]):
            if actual['inicio'] <= anterior['fin']:
                anotar(empresa, Path(actual['archivo']).name, actual['inicio'], actual['fin'],
                       estado='PERIODO_DUPLICADO',
                       detalle='Se superpone con ' + Path(anterior['archivo']).name)
            elif actual['inicio'] > anterior['fin'] + timedelta(days=1):
                anotar(empresa, Path(actual['archivo']).name, anterior['fin'] + timedelta(days=1),
                       actual['inicio'] - timedelta(days=1), estado='PERIODO_SIN_ARCHIVO',
                       detalle='Hueco entre periodos disponibles')
        # Comprobar los meses que faltan en los anios con informes mensuales.
        por_anio = defaultdict(set)
        for b in ordenados:
            if tipo_periodo(b['inicio'], b['fin']) == 'MENSUAL':
                por_anio[b['inicio'].year].add(b['inicio'].month)
        for anio, meses in sorted(por_anio.items()):
            for mes in range(1, 13):
                if mes not in meses:
                    anotar(empresa, str(anio), tipo='MENSUAL', estado='MES_NO_DISPONIBLE',
                           detalle='Mes %02d sin archivo mensual. Puede ser futuro o pendiente de cargue.' % mes)

    salida = BASE / 'control_general_ventas.csv'
    with salida.open('w', encoding='utf-8-sig', newline='') as f:
        escritor = csv.writer(f, delimiter=';')
        escritor.writerow(COLUMNAS)
        escritor.writerows(reporte)

    print('VALIDACION GENERAL FINALIZADA')
    print('Archivos validos leidos:', len(libros))
    print('Registros de control:', len(reporte))
    for estado in sorted({r[5] for r in reporte}):
        print(' ', estado, ':', sum(r[5] == estado for r in reporte))
    print('Informe:', salida.name)
    print('IMPORTANTE: los periodos parciales requieren comprobacion; no se suman automaticamente.')


def analizar_anio_completo(anio=2026, raiz=Path('.')):
    """Una ejecucion para ambos negocios; no mueve ni modifica archivos fuente."""
    import calendar
    from datetime import timedelta
    raiz=Path(raiz)
    libros,errores=load_all(raiz)
    incidencias=[]; elegidos=[]
    for e in errores: incidencias.append(['GENERAL','','','','ERROR_LECTURA',e])
    for empresa in ('fabrilar','comercializadora'):
        disponibles=sorted((b for b in libros if b['empresa']==empresa and b['inicio'].year==anio),key=lambda b:b['inicio'])
        for b in disponibles:
            if b['fin'].year!=anio:
                incidencias.append([empresa,b['archivo'],str(b['inicio']),str(b['fin']),'CRUZA_ANIO','Revisar manualmente']);continue
            elegidos.append(b)
        for i,a in enumerate(disponibles):
            for b in disponibles[i+1:]:
                if overlaps(a,b): incidencias.append([empresa,a['archivo']+' / '+b['archivo'],str(a['inicio']),str(b['fin']),'SOLAPAMIENTO','No sumar archivos superpuestos'])
        for mes in range(1,13):
            ini=date(anio,mes,1);fin=date(anio,mes,calendar.monthrange(anio,mes)[1])
            spans=sorted([(max(ini,b['inicio']),min(fin,b['fin'])) for b in disponibles if overlaps(b,{'inicio':ini,'fin':fin})])
            if not spans:
                incidencias.append([empresa,'',str(ini),str(fin),'MES_SIN_DATOS','Sin informe disponible']);continue
            cursor=ini
            for a,b in spans:
                if a>cursor: incidencias.append([empresa,'',str(cursor),str(a-timedelta(days=1)),'HUECO','Periodo sin cubrir'])
                cursor=max(cursor,b+timedelta(days=1))
            if cursor<=fin: incidencias.append([empresa,'',str(cursor),str(fin),'HUECO','Periodo sin cubrir'])
    salida=raiz/('control_ventas_'+str(anio)+'.csv')
    with salida.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f,delimiter=';');w.writerow(['empresa','archivo','inicio','fin','estado','detalle']);w.writerows(incidencias)
    if any(x[4] in ('SOLAPAMIENTO','CRUZA_ANIO','ERROR_LECTURA') for x in incidencias):
        print('CONTROL GENERADO:',salida,'| No se consolidan ventas: hay errores o solapamientos.');return
    res=defaultdict(lambda:[Decimal(0)]*4);det=defaultdict(lambda:[Decimal(0)]*4)
    excl=defaultdict(lambda:[Decimal(0)]*4);pend=defaultdict(lambda:[Decimal(0)]*4)
    auditoria_2026=[]
    for b in elegidos:
        for r in b['filas']:
            prov=r['proveedor']
            estado=clasificar(r)
            auditoria_2026.append([r['empresa'],b['archivo'],r['proveedor_codigo'],r['proveedor'],prov,r['articulo'],r['unidad'],estado,*[str(r[k]) for k in ('venta','devolucion','neta','valor')]])
            clave=(r['empresa'],prov)
            vals=[r[k] for k in ('venta','devolucion','neta','valor')]
            target=excl if estado.startswith('EXCLUIDO_') else pend if estado=='PENDIENTE_PROVEEDOR' else res
            for j,v in enumerate(vals):target[clave][j]+=v
            if target is res:
                k=(r['empresa'],prov,r['articulo'],r['referencia'],r['color_codigo'],r['vendedor_codigo'])
                for j,v in enumerate(vals):det[k][j]+=v
    with (raiz/('ventas_'+str(anio)+'_auditoria.csv')).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f,delimiter=';');w.writerow(['empresa','archivo','proveedor_codigo_original','proveedor_original','proveedor_normalizado','articulo','unidad_original','clasificacion','cantidad_vendida','cantidad_devuelta','cantidad_neta','valor_neto']);w.writerows(auditoria_2026)
    def escribir(nombre,cab,datos):
        with (raiz/nombre).open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.writer(f,delimiter=';');w.writerow(cab)
            for k,v in sorted(datos.items()):w.writerow([*k,*map(str,v)])
    cols=['cantidad_vendida','cantidad_devuelta','cantidad_neta','valor_neto']
    escribir('ventas_'+str(anio)+'_por_empresa.csv',['empresa','proveedor']+cols,res)
    escribir('ventas_'+str(anio)+'_referencias.csv',['empresa','proveedor','articulo','referencia','color','vendedor_codigo']+cols,det)
    escribir('ventas_'+str(anio)+'_excluidos.csv',['empresa','proveedor']+cols,excl)
    escribir('ventas_'+str(anio)+'_pendientes.csv',['empresa','proveedor']+cols,pend)
    consolidado=defaultdict(lambda:[Decimal(0)]*4)
    for (empresa,prov),vals in res.items():
        for j,v in enumerate(vals):consolidado[(prov,)][j]+=v
    escribir('ventas_'+str(anio)+'_grupo.csv',['proveedor']+cols,consolidado)
    print('ANALISIS',anio,'| Archivos:',len(elegidos),'| Incidencias:',len(incidencias),'| Pendientes:',len(pend))
    print('Informes: control_ventas_'+str(anio)+'.csv, ventas_'+str(anio)+'_por_empresa.csv, ventas_'+str(anio)+'_grupo.csv, referencias, excluidos y pendientes')
    print('ATENCION: los huecos y meses sin datos se indican en control; no equivalen a ventas cero. El mes actual es provisional.')

if __name__ == '__main__':
    import sys
    if '--analizar-2026' in sys.argv:
        analizar_anio_completo(2026,Path('.'))
    elif len(sys.argv) == 1 or '--validar-todo' in sys.argv:
        validar_todo()
    else:
        main()
