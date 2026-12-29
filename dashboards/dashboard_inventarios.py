"""Dashboard gerencial de inventarios de Fabrilar Connect.

Uso: py dashboards\dashboard_inventarios.py --raiz "C:\\ruta\\FABRILAR CONECT DEMO"
Genera dashboard_inventarios.html en la carpeta dashboards.
No modifica archivos Excel ni el programa principal.
"""
from __future__ import annotations
import argparse
from collections import defaultdict
from html import escape
from pathlib import Path
import re
import pandas as pd

UMBRAL = 200.0
COMPARTIDAS = {'0030086', '0030150', '0005067', '2714400', '0005105'}


def proveedor(item, descripcion, empresa):
    p = str(item).split()
    base = p[0] if p else ''
    color = p[-1] if len(p) >= 3 else ''
    d = str(descripcion).upper()
    if empresa == 'Fabrilar':
        if 'INTERLON' in d or 'ENTRETELA' in d: return 'BRINCO'
        if 'DRIL APOLO' in d: return 'SAN GIMINIANO'
        if 'DRIL' in d or 'CAMISERO' in d: return 'COLTEANTIOQUIA'
        return 'SAN GIMINIANO'
    if base in COMPARTIDAS:
        if re.fullmatch(r'0\d{4}', color): return 'SAN GIMINIANO'
        if re.fullmatch(r'\d{4}', color): return 'TEXTILIA'
        return 'VARIOS'
    if base in {'0030189', '0005003'} or 'MINIMAT' in d: return 'SAN GIMINIANO'
    if base in {'0005001', '2209101', '0624173'}: return 'TEXTILIA'
    if base in {'2424101', '9902042'} or any(x in d for x in ('INTERLON', 'LIFOR', 'BAYETILLA', 'TARTAN', 'MAGENTA DYE')): return 'FABRICATO'
    if 'DRIL' in d or 'POPELINA SUPERIOR' in d: return 'CORBETA'
    return 'VARIOS'


def encontrar_archivo(raiz, empresa):
    """Localiza el Excel vigente en el disco persistente o en la estructura local."""
    import os
    raiz = Path(raiz)
    bases = []
    configurada = os.environ.get('FC_DATA_ROOT')
    if configurada:
        bases.append(Path(configurada) / 'INVENTARIOS' / 'actual')
    bases.extend([
        Path('/var/data/EMPRESAS/INVENTARIOS/actual'),
        raiz / 'INVENTARIOS' / 'actual',
        raiz.parent / 'INVENTARIOS' / 'actual',
    ])
    visitadas = set()
    for base in bases:
        if str(base) in visitadas or not base.is_dir():
            continue
        visitadas.add(str(base))
        subcarpetas = [p for p in base.iterdir() if p.is_dir() and
                       ('FABRILAR' in p.name.upper() if empresa == 'Fabrilar' else 'COMERCIAL' in p.name.upper())]
        archivos = [p for carpeta in subcarpetas for p in carpeta.glob('*.xlsx')
                    if not p.name.startswith('~$')]
        if archivos:
            return max(archivos, key=lambda p: p.stat().st_mtime_ns)
    raise FileNotFoundError('No se encontro Excel vigente de ' + empresa + ' en INVENTARIOS/actual')

def leer(archivo, empresa):
    df = pd.read_excel(archivo, header=5, dtype={'Item': str}, engine='openpyxl')
    if not {'Item', 'Descripcion', 'Saldo Actual', 'Unid'}.issubset(df.columns):
        raise ValueError(f'{archivo.name}: faltan columnas Item, Descripcion, Saldo Actual o Unid; no se pueden certificar metros')
    df = df[['Item', 'Descripcion', 'Saldo Actual', 'Unid']].copy()
    df['Item'] = df['Item'].fillna('').astype(str).str.strip()
    df['Descripcion'] = df['Descripcion'].fillna('').astype(str).str.strip()
    df['Saldo Actual'] = pd.to_numeric(df['Saldo Actual'], errors='coerce').fillna(0)
    df['Unid'] = df['Unid'].fillna('').astype(str).str.upper().str.strip()
    df = df[(df.Item != '') & (~df.Descripcion.str.contains('TOTALES', case=False, na=False))]
    df = df[df.Unid.isin(['METROS', 'METRO', 'METR', 'MTS', 'MT', 'M'])].copy()
    df['Referencia'] = df.Item.str.split().str[0]
    df['Proveedor'] = [proveedor(i, d, empresa) for i, d in zip(df.Item, df.Descripcion)]
    # Se evalua el saldo total de la referencia ANTES del filtro por color.
    df['Total referencia'] = df.groupby(['Proveedor', 'Referencia'])['Saldo Actual'].transform('sum')
    df = df[(df['Total referencia'] > UMBRAL) & (df['Saldo Actual'] > UMBRAL)].copy()
    if df.empty:
        raise ValueError(f"{empresa}: ningun articulo supera los filtros; revisar unidad y formato de {archivo.name}. No se mostrara cero como dato valido.")
    return df


def num(x):
    return f'{x:,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')


def barra(nombre, valor, total):
    porcentaje = (valor / total * 100) if total else 0
    return (f'<div class="pct"><span>{escape(str(nombre))}</span><strong>{porcentaje:.1f}%</strong></div>'
            f'<div class="track"><div class="fill" style="width:{porcentaje:.2f}%"></div></div>')


def tabla(filas, encabezados):
    out = '<div class="scroll"><table><thead><tr>' + ''.join(f'<th>{escape(h)}</th>' for h in encabezados) + '</tr></thead><tbody>'
    for fila in filas:
        out += '<tr>' + ''.join(f'<td>{escape(str(v))}</td>' for v in fila) + '</tr>'
    return out + '</tbody></table></div>'


def render_dashboard(raiz):
    raiz = Path(raiz)
    datos = {empresa: leer(encontrar_archivo(raiz, empresa), empresa) for empresa in ('Comercializadora', 'Fabrilar')}
    totales = {k: float(v['Saldo Actual'].sum()) for k, v in datos.items()}
    grupo = sum(totales.values())
    contenido = '<div class="cards">'
    for empresa in datos:
        contenido += f'<article class="card"><small>{empresa}</small><h2>{num(totales[empresa])} m</h2><div>Inventario operativo</div></article>'
    contenido += f'<article class="card"><small>Grupo consolidado</small><h2>{num(grupo)} m</h2><div>Comercializadora + Fabrilar</div></article></div>'
    contenido += '<section><h2>Distribucion porcentual del inventario</h2>'
    for empresa, total in totales.items():
        contenido += barra(empresa, total, grupo)
    contenido += '</section><div class="cols">'
    for empresa, df in datos.items():
        contenido += f'<section><h2>{empresa}</h2><p class="muted">Proveedores y referencias desplegables</p>'
        proveedores = df.groupby('Proveedor')['Saldo Actual'].sum().sort_values(ascending=False)
        for prov, saldo in proveedores.items():
            subset = df[df.Proveedor == prov]
            referencias = subset.groupby('Referencia', sort=True)['Saldo Actual'].sum().sort_values(ascending=False)
            contenido += (f'<details><summary>{escape(prov)} <span>{num(saldo)} m</span></summary>'
                          + barra('Participacion en ' + empresa, float(saldo), totales[empresa]))
            filas = []
            for ref, cantidad in referencias.items():
                muestra = subset[subset.Referencia == ref].sort_values('Saldo Actual', ascending=False).iloc[0]
                filas.append((ref, muestra.Descripcion, num(cantidad) + ' m'))
            contenido += tabla(filas, ('Codigo', 'Referencia / ejemplo', 'Metros')) + '</details>'
        contenido += '<h3>10 colores con mayor saldo</h3>'
        mayores = df.sort_values('Saldo Actual', ascending=False).head(10)
        contenido += tabla([(r.Item, r.Descripcion, num(r['Saldo Actual']) + ' m') for _, r in mayores.iterrows()], ('Codigo completo', 'Color', 'Metros'))
        contenido += '</section>'
    contenido += '</div><p class="muted">Criterio: referencia y color con saldo superior a 200 m. No se incluyen unidades ni comparaciones historicas. Las clasificaciones por reglas deben validarse antes de tomar decisiones contables.</p>'
    css = '''body{font:14px 'Segoe UI',Arial,sans-serif;background:#f2f5f9;color:#243d55;margin:0}header{background:#123c62;color:white;padding:26px 5%}h1{margin:0}main{padding:22px 4%;max-width:1400px;margin:auto}.cards{display:grid;grid-template-columns:repeat(3,1fr);gap:16px}.card,section{background:white;border-radius:11px;padding:20px;box-shadow:0 2px 7px #d9e1e8}section{margin-top:20px}.card h2{font-size:28px;color:#174d72;margin:10px 0}.muted,small{color:#63788a}.cols{display:grid;grid-template-columns:1fr 1fr;gap:20px}.pct{display:flex;justify-content:space-between;margin-top:15px}.track{height:12px;border-radius:9px;background:#e4eee8;overflow:hidden;margin:8px 0}.fill{height:100%;background:linear-gradient(90deg,#229b62,#69cb91)}details{border:1px solid #dce6ed;border-radius:8px;margin:10px 0}summary{padding:12px;background:#eaf1f7;cursor:pointer;font-weight:600}summary span{float:right}.scroll{max-height:310px;overflow:auto}table{width:100%;border-collapse:collapse;font-size:12px}th{background:#174a70;color:white;text-align:left}td,th{padding:8px;border-bottom:1px solid #e4eaf0}td:last-child,th:last-child{text-align:right}@media(max-width:850px){.cards,.cols{grid-template-columns:1fr}}'''
    return '<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Dashboard de Inventarios</title><style>' + css + '</style></head><body><header><h1>Dashboard Gerencial de Inventarios</h1><p>Fabrilar Connect · Inventario operativo actual</p></header><main>' + contenido + '</main></body></html>'


def main():
    parser = argparse.ArgumentParser(description='Genera el dashboard gerencial de inventarios')
    parser.add_argument('--raiz', type=Path, default=Path(__file__).resolve().parent.parent)
    args = parser.parse_args()
    destino = Path(__file__).resolve().with_suffix('.html')
    destino.write_text(render_dashboard(args.raiz), encoding='utf-8')
    print(f'Dashboard generado: {destino}')


if __name__ == '__main__':
    main()
