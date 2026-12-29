"""Fabrilar Connect - Dashboard gerencial anual de Ventas.
Lee los archivos originales en ventas/<empresa>/años anteriores, año en curso y mes actual.
No modifica Excel ni el motor operativo. Las exclusiones quedan en la conciliación.
"""
from pathlib import Path
from collections import defaultdict
import unicodedata, re, html, argparse
import pandas as pd

MESES=('enero','febrero','marzo','abril','mayo','junio','julio','agosto','septiembre','octubre','noviembre','diciembre')
EMPRESAS=('comercializadora','fabrilar')
METAS={'comercializadora':791349351,'fabrilar':263783117,'grupo':1055132468}
METAS_METROS={'comercializadora':91900,'fabrilar':29854,'grupo':121754}

def norm(s):
    return re.sub(r'[^a-z0-9]+',' ',unicodedata.normalize('NFKD',str(s)).encode('ascii','ignore').decode().lower()).strip()

def archivos(carpeta):
    result=defaultdict(list)
    for p in carpeta.rglob('*'):
        if not p.is_file() or p.suffix.lower() not in ('.xlsx','.xls') or p.name.startswith('~$'):
            continue
        ruta=norm(str(p.parent.relative_to(carpeta)))
        nombre=norm(p.stem)
        key=None
        if 'anos anteriores' in ruta:
            for year in (2024,2025):
                if str(year) in nombre: key=year
        elif 'ano en curso' in ruta or 'ano 2026' in ruta:
            for m,mes in enumerate(MESES,1):
                if re.search(r'\b'+mes+r'\b',nombre) or nombre.startswith('ventas'+mes) or nombre.startswith('venta'+mes):
                    key=(2026,m);break
        elif 'mes actual' in ruta:
            key=(2026,12)
        if key is not None: result[key].append(p)
    selected={};errors=[]
    for key in [2024,2025]+[(2026,m) for m in range(1,13)]:
        found=result.get(key,[])
        if not found:
            errors.append(f'{carpeta.name}: periodo {key}: sin archivo.')
            continue
        # Prioridad del mes vigente, luego la fecha de corte del nombre y modificación.
        def prioridad(p):
            ruta=norm(str(p.parent.relative_to(carpeta)))
            day=re.search(r'(?:dic|diciembre)[^0-9]*([0-3]?[0-9])$',norm(p.stem).replace(' ',''))
            return (int('mes actual' in ruta),int(day.group(1)) if day else 0,p.stat().st_mtime)
        selected[key]=max(found,key=prioridad)
    return selected,errors

def find_col(columns,aliases):
    normcols={norm(c):c for c in columns}
    for a in aliases:
        if norm(a) in normcols:return normcols[norm(a)]
    return None

def read_rows(path):
    # Formato real del informe: encabezados en fila 6 y columnas Vend, Prov, Item,
    # Descripcion, Unid, Cant Vta Neta, Vr Venta Neta.
    for sheet in pd.ExcelFile(path).sheet_names:
        for head in range(12):
            df=pd.read_excel(path,sheet_name=sheet,header=head,dtype={'Item':str,'Prov':str})
            cols=list(df.columns)
            v=find_col(cols,['Vr Venta Neta','Valor Neto','Valor Venta Neta','Venta Neta'])
            q=find_col(cols,['Cant Vta Neta','Cantidad Neta','Metros Netos'])
            item=find_col(cols,['Item','Articulo','Referencia'])
            descr=find_col(cols,['Descripcion','Descripción'])
            prov=find_col(cols,['Nombre Proveedor','Proveedor'])
            unidad=find_col(cols,['Unid','Unidad'])
            if not all(x is not None for x in (v,q,item,descr,prov,unidad)):continue
            data=[]
            for _,r in df.iterrows():
                # No contar subtotales, totales ni filas vacías.
                ident=norm(r[item]);description=norm(r[descr]);supplier=norm(r[prov])
                if not ident or ident in ('nan','totales','total') or not description or description=='nan':continue
                valor=pd.to_numeric(r[v],errors='coerce');cantidad=pd.to_numeric(r[q],errors='coerce')
                if pd.isna(valor) or pd.isna(cantidad):continue
                unit=norm(r[unidad]);is_metre=unit in ('metr','metro','metros','mts','mt')
                # Sólo exclusiones identificables en este formato sin campo cliente.
                # Textilia como PROVEEDOR de telas NO es un motivo de exclusión.
                excluded=bool(re.search(r'\bhilaza\b|\bcolorantes?\b',ident+' '+description)) or ('microdenier' in supplier and ('hilaza' in ident+' '+description or 'poliester' in description))
                reason='Materia prima / hilaza / colorante' if excluded else ''
                data.append((float(valor),float(cantidad) if is_metre else None,excluded,reason,ident,supplier))
            if data:return data
    raise ValueError('No se reconocieron las columnas del informe de ventas.')

def calcular(raiz):
    ventas=(Path('/var/data/EMPRESAS/ventas') if Path('/var/data/EMPRESAS/ventas').is_dir() else Path(raiz)/'ventas')
    if not ventas.is_dir():raise FileNotFoundError(f'No existe la carpeta {ventas}')
    result={};avisos=[]
    for empresa in EMPRESAS:
        dirs=[p for p in ventas.iterdir() if p.is_dir() and empresa in norm(p.name)]
        if len(dirs)!=1:raise FileNotFoundError(f'No se encontró una carpeta única para {empresa} en {ventas}')
        selected,errors=archivos(dirs[0]);avisos+=errors
        totals={};monthly={};excluded=[]
        for key,path in selected.items():
            try:rows=read_rows(path)
            except Exception as e:avisos.append(f'{empresa}: {path.name}: {e}');continue
            keep=[r for r in rows if not r[2]]
            removed=[r for r in rows if r[2]]
            if removed:excluded.append({'archivo':path.name,'periodo':str(key),'filas':len(removed),'cop':sum(r[0] for r in removed),'metros':sum(r[1] or 0 for r in removed)})
            val={'cop':sum(r[0] for r in keep),'metros':sum(r[1] for r in keep if r[1] is not None),'filas':len(keep),'excluido_cop':sum(r[0] for r in removed)}
            if isinstance(key,int):totals[key]=val
            else:monthly[key[1]]=val
        totals[2026]={'cop':sum(x['cop'] for x in monthly.values()),'metros':sum(x['metros'] for x in monthly.values()),'filas':sum(x['filas'] for x in monthly.values())}
        result[empresa]={'anual':totals,'mensual':monthly,'excluidos':excluded}
        # Las exclusiones afectan a los totales, pero no se muestran en el dashboard.
    avisos.append('Estos informes no contienen CLIENTE COMPRADOR: no permiten excluir automáticamente ventas a Fuerzas Militares ni a Textilia como cliente. Se requiere fuente con identificación de cliente.')
    return result,avisos

def cop(x):return '$'+format(round(x),',').replace(',','.')
def mts(x):return format(x,',.2f').replace(',','X').replace('.',',').replace('X','.')+' m'
def td(x):return '<td>'+str(x)+'</td>'
def render_dashboard(raiz):
    result,alerts=calcular(raiz)
    years=[]
    for e in ('comercializadora','fabrilar','grupo'):
        values={}
        for year in (2024,2025,2026):
            sources=[result[z]['anual'].get(year) for z in (EMPRESAS if e=='grupo' else (e,))]
            values[year]=None if any(x is None for x in sources) else (sum(x['cop'] for x in sources),sum(x['metros'] for x in sources))
        cells=[]
        for year in (2024,2025,2026):
            v=values[year]
            cells.extend([td(cop(v[0]) if v else 'Sin archivo'),td(mts(v[1]) if v else 'Sin archivo')])
            if year>2024:
                prev=values[year-1]
                for i in (0,1):
                    if v is None or prev is None or prev[i]==0:cells.append(td('N/D'))
                    else:
                        change=100*(v[i]-prev[i])/abs(prev[i])
                        cells.append(td(('+' if change>=0 else '')+f'{change:.1f}%'))
        years.append('<tr'+(' class="total"' if e=='grupo' else '')+'><th>'+e.title()+'</th>'+''.join(cells)+'</tr>')
    # Metas mensuales fijas de 2026, no metas anuales.
    equilibrio_cards=[]
    for clave,titulo in (('comercializadora','COMERCIALIZADORA'),('fabrilar','FABRILAR'),('grupo','CONSOLIDADO')):
        equilibrio_cards.append('<div class="eq-card"><div class="eq-label">PUNTO DE EQUILIBRIO MENSUAL · '+titulo+'</div>'
            +'<div class="eq-value">'+cop(METAS[clave])+'</div>'
            +'<div class="eq-detail">'+mts(METAS_METROS[clave])+' · Meta mensual 2026</div></div>')
    month_rows=[]
    for m,month in enumerate(MESES,1):
        vals={e:result[e]['mensual'].get(m) for e in EMPRESAS};cells=[]
        for e in ('comercializadora','fabrilar','grupo'):
            items=[vals[z] for z in (EMPRESAS if e=='grupo' else (e,))]
            if any(x is None for x in items):cells.extend([td('Sin archivo')]*3);continue
            pesos=sum(x['cop'] for x in items)
            cells.extend([td(cop(pesos)),td(mts(sum(x['metros'] for x in items))),td(f'{100*pesos/METAS[e]:.1f}%')])
        month_rows.append('<tr><th>'+month.title()+'</th>'+''.join(cells)+'</tr>')
    totals=[]
    for e in ('comercializadora','fabrilar','grupo'):
        items=[result[z]['anual'][2026] for z in (EMPRESAS if e=='grupo' else (e,))]
        full=all(len(result[z]['mensual'])==12 for z in (EMPRESAS if e=='grupo' else (e,)))
        pesos=sum(x['cop'] for x in items)
        totals.extend([td(cop(pesos)+(' (provisional)' if not full else '')),td(mts(sum(x['metros'] for x in items))),td(f'{100*pesos/(METAS[e]*12):.1f}%' if full else 'Pendiente cierre')])
    month_rows.append('<tr class="total"><th>TOTAL 2026</th>'+''.join(totals)+'</tr>')
    # Meta anual: doce veces el punto de equilibrio mensual, por empresa y grupo.
    metas_anuales=[]
    for clave in ('comercializadora','fabrilar','grupo'):
        metas_anuales.extend([td(cop(METAS[clave]*12)),td(mts(METAS_METROS[clave]*12)),td('—')])
    month_rows.append('<tr class="equilibrio-anual"><th>PUNTO DE EQUILIBRIO TOTAL 2026</th>'
                      +''.join(metas_anuales)+'</tr>')
    return '''<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Ventas | Año acumulado</title><style>body{font:15px system-ui;background:#eef2f5;color:#27364a;margin:0}header{background:#29364e;color:white;padding:24px 5%}main{max-width:none;width:calc(100% - 36px);margin:auto;padding:10px 0}section{background:white;border-radius:14px;padding:14px;margin:12px 0;overflow-x:auto}table{border-collapse:collapse;width:100%;min-width:1250px;font-size:clamp(11px,.85vw,15px)}th,td{padding:10px 9px;border-bottom:1px solid #e0e6eb;text-align:right;white-space:nowrap}th:first-child,td:first-child{text-align:left}thead{background:#35455f;color:white}.eq-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px;margin:16px 0}.eq-card{border:1px solid #c9d8d2;border-radius:14px;background:#eaf4ef;padding:20px;text-align:center;min-width:0}.eq-label{font-size:13px;font-weight:800;color:#314a43}.eq-value{font-size:clamp(19px,2.1vw,31px);font-weight:800;color:#15523d;margin:10px 0;overflow-wrap:anywhere}.eq-detail,.eq-status{font-size:13px;color:#41566a}.eq-status{margin-top:7px;font-weight:700}@media(max-width:760px){.eq-grid{grid-template-columns:1fr}}.total{background:#e2f1e9;font-weight:700}.equilibrio-anual{background:#dbe8f5;font-weight:800;color:#203b58}.note{color:#637284;font-size:13px}</style><header><h1>Dashboard Gerencial de Ventas</h1><p>Año acumulado 2026 · comparación con 2024 y 2025</p></header><main><section><h2>Ventas comerciales anuales · metros y pesos</h2><table><thead><tr><th>Empresa</th><th>2024 COP</th><th>2024 m</th><th>2025 COP</th><th>2025 m</th><th>Δ COP 25/24</th><th>Δ m 25/24</th><th>2026 COP</th><th>2026 m</th><th>Δ COP 26/25</th><th>Δ m 26/25</th></tr></thead><tbody>''' + ''.join(years) + '''</tbody></table></section><div class="eq-grid">''' + ''.join(equilibrio_cards) + '''</div><section><h2>2026 · Ventas mes a mes</h2><p class="note">Cumplimiento calculado solo sobre facturación neta frente al punto de equilibrio mensual.</p><table><thead><tr><th>Mes</th><th>Comercializadora COP</th><th>Metros</th><th>Equilibrio %</th><th>Fabrilar COP</th><th>Metros</th><th>Equilibrio %</th><th>Grupo COP</th><th>Metros</th><th>Equilibrio %</th></tr></thead><tbody>''' + ''.join(month_rows) + '''</tbody></table></section><section><h2>Alertas de validación</h2><ul>''' + ''.join('<li>'+html.escape(a)+'</li>' for a in alerts) + '''</ul></section></main></html>'''

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--raiz',default=str(Path(__file__).resolve().parent.parent));ap.add_argument('--salida',default='dashboard_ventas_anual.html');args=ap.parse_args()
    Path(args.salida).write_text(render_dashboard(args.raiz),encoding='utf-8');print('Generado:',args.salida)
