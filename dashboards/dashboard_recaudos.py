"""Dashboard gerencial de recaudos. Reutiliza el motor operativo de recaudos.

Desde dashboards: py dashboard_recaudos.py
Dentro de Flask: render_dashboard(raiz_del_proyecto)
"""
from pathlib import Path
from html import escape
import argparse
import importlib.util


def _motor(raiz):
    ruta = Path(raiz) / 'recaudos' / 'recaudos.py'
    if not ruta.is_file():
        alternativa = Path(raiz) / 'recaudos.py'
        if alternativa.is_file():
            ruta = alternativa
        else:
            raise FileNotFoundError(f'No se encuentra el motor de Recaudos: {ruta}')
    spec = importlib.util.spec_from_file_location('motor_recaudos_dashboard', ruta)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def moneda(n):
    return '$' + f'{float(n):,.0f}'.replace(',', '.')


def pct(recaudado, presupuesto):
    return 100 * recaudado / presupuesto if presupuesto > 0 else None


def indicador(recaudado, presupuesto, grande=False):
    p = pct(recaudado, presupuesto)
    if p is None:
        return '<div class="sinmeta">Sin presupuesto</div>'
    valor = max(0, min(100, p))
    estado = 'Meta alcanzada' if p >= 100 else ('Buen avance' if p >= 75 else ('En progreso' if p >= 50 else 'Requiere seguimiento'))
    clase = 'meta' if p >= 100 else ('medio' if p >= 60 else 'bajo')
    return (f'<div class="medidor {clase} {"grande" if grande else ""}" style="--avance:{valor:.3f}%">'
            f'<div class="centro"><strong>{p:.1f}%</strong><small>{estado}</small></div></div>')


def render_dashboard(raiz=None):
    raiz = Path(raiz or Path(__file__).resolve().parent.parent).resolve()
    motor = _motor(raiz)
    resultados, totales, anio = motor.calcular_datos()
    nombres = [('comercializadora', 'Comercializadora'), ('fabrilar', 'Fabrilar')]
    total = {k: sum(float(totales[e][k]) for e, _ in nombres) for k in ('presupuesto', 'anterior', 'corriente')}
    def tarjeta(nombre, d):
        anterior, actual, presupuesto = (float(d[k]) for k in ('anterior', 'corriente', 'presupuesto'))
        return (f'<article class="tarjeta"><div><h3>{escape(nombre)}</h3><div class="cifra">{moneda(anterior+actual)}</div>'
                f'<p>Recaudo acumulado noviembre + diciembre</p><dl><dt>Mes anterior</dt><dd>{moneda(anterior)}</dd>'
                f'<dt>Mes actual</dt><dd>{moneda(actual)}</dd><dt>Presupuesto</dt><dd>{moneda(presupuesto)}</dd></dl></div>'
                f'{indicador(anterior+actual,presupuesto,True)}</article>')
    partes = ['<div class="resumen">' + tarjeta('Grupo consolidado', total) + ''.join(tarjeta(n, totales[e]) for e,n in nombres) + '</div>']
    for empresa, nombre in nombres:
        partes.append(f'<section><h2>{nombre} <span>Vendedores</span></h2><div class="cabecera"><span>Vendedor</span><span>Mes anterior</span><span>Mes actual</span><span>Acumulado</span><span>Presupuesto</span><span>Cumplimiento</span></div>')
        filas = [r for r in resultados[empresa] if not r.get('sin_presupuesto')]
        filas.sort(key=lambda r: (-(float(r['anterior'])+float(r['corriente'])),str(r['nombre'])))
        for r in filas:
            a, c, p = (float(r[k]) for k in ('anterior', 'corriente', 'presupuesto'))
            nombre_v = escape(str(r['nombre']))
            alerta = '<em>Revisar asignación</em>' if r.get('revision') else ''
            partes.append(f'<div class="fila"><div class="vendedor"><b>{nombre_v}</b>{alerta}</div><div>{moneda(a)}</div><div>{moneda(c)}</div><div><b>{moneda(a+c)}</b></div><div>{moneda(p)}</div><div>{indicador(a+c,p)}</div></div>')
        partes.append('</section>')
    partes.append('<p class="nota">El cumplimiento compara el recaudo acumulado de noviembre y diciembre con el presupuesto bimestral vigente. Las cifras se obtienen del motor operativo de Recaudos, no de datos duplicados. Los recaudos sin presupuesto operativo quedan fuera de estos totales y permanecen disponibles para conciliación en el módulo original. Las asignaciones marcadas «Revisar» requieren validación.</p>')
    css = '''
    *{box-sizing:border-box}body{margin:0;background:#f2f5f8;color:#263c52;font:14px 'Segoe UI',Arial,sans-serif}
    header{background:#27354c;color:#fff;padding:24px 5%}header h1{margin:0;font-size:27px}header p{opacity:.8}
    main{max-width:1500px;margin:auto;padding:22px 3%}.resumen{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:15px}
    .tarjeta,section{background:#fff;border-radius:14px;box-shadow:0 2px 13px #dfe5ea;padding:19px}
    .tarjeta{display:flex;justify-content:space-between;align-items:center;gap:10px}.tarjeta h3{margin:0 0 8px;font-size:17px}
    .cifra{font-size:24px;font-weight:750;color:#253b56}.tarjeta p{font-size:11px;color:#728193}
    dl{display:grid;grid-template-columns:1fr auto;gap:5px;font-size:12px;margin-bottom:0}dt{color:#607185}dd{margin:0;font-weight:650}
    section{margin-top:20px}section h2{margin:0 0 16px;font-size:21px}section h2 span{font-size:12px;color:#8492a0;font-weight:400}
    .cabecera,.fila{display:grid;grid-template-columns:minmax(160px,2fr) repeat(4,minmax(105px,1fr)) minmax(130px,1.3fr);gap:10px;align-items:center}
    .cabecera{background:#344761;color:white;border-radius:6px;padding:10px;font-size:12px;font-weight:650}
    .fila{padding:5px 10px;border-bottom:1px solid #edf0f3;min-height:46px}.fila:nth-child(odd){background:#fafcfd}
    .vendedor em{display:block;font-size:11px;color:#ad6325;font-style:normal}
    .medidor{--color:#1e9a65;position:relative;width:43px;height:43px;border-radius:50%;background:conic-gradient(var(--color) var(--avance),#e7ecf0 0);display:grid;place-items:center;margin:auto}
    .medidor.bajo{--color:#d5a344}.medidor.medio{--color:#4e9b82}.medidor.meta{--color:#17875d}
    .medidor.grande{width:114px;height:114px;flex-shrink:0}.centro{background:white;border-radius:50%;width:78%;height:78%;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center}
    .centro strong{font-size:10px}.centro small{display:none}
    .grande .centro strong{font-size:21px}.grande .centro small{display:block;font-size:10px;line-height:1.1;color:#657587;margin-top:3px}.sinmeta{color:#8793a0;font-size:12px;text-align:center}
    .nota{color:#6c7b89;font-size:12px;line-height:1.6;margin:24px 3px}
    @media(max-width:1100px){.resumen{grid-template-columns:1fr}section{overflow-x:auto}.cabecera,.fila{min-width:980px}}
    '''
    contenido = ''.join(partes)
    return f'<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Dashboard de Recaudos</title><style>{css}</style></head><body><header><h1>Dashboard Gerencial de Recaudos</h1><p>Fabrilar Connect · Noviembre y diciembre de {anio} · Seguimiento frente al presupuesto</p></header><main>{contenido}</main></body></html>'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--raiz', type=Path, default=Path(__file__).resolve().parent.parent)
    args = parser.parse_args()
    destino = Path(__file__).with_suffix('.html')
    destino.write_text(render_dashboard(args.raiz), encoding='utf-8')
    print('Dashboard generado:', destino)

if __name__ == '__main__':
    main()
