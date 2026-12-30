import secrets, sqlite3, time, importlib
from pathlib import Path
from functools import wraps
from datetime import timedelta
from html import escape
from flask import Flask, request, session, redirect, url_for, abort
from werkzeug.security import generate_password_hash, check_password_hash

BASE=Path(__file__).resolve().parent
# FC_PERSISTENT_STORAGE_V2: guardar los archivos privados bajo el disco de Render.
import os
PRIVATE_DIR=Path(os.environ.get('FC_PRIVATE_DIR', '/var/data' if os.environ.get('RENDER') else str(BASE)))
PRIVATE_DIR.mkdir(parents=True,exist_ok=True)
DB=PRIVATE_DIR/'seguridad_usuarios.sqlite3'
KEY=PRIVATE_DIR/'.seguridad_clave_local'
if not KEY.exists():
    KEY.write_text(secrets.token_hex(32),encoding='utf-8')
    try: KEY.chmod(0o600)
    except OSError: pass
app=Flask(__name__)
app.config.update(SECRET_KEY=__import__('os').environ.get('FC_SECRET_KEY', KEY.read_text(encoding='utf-8').strip()),SESSION_COOKIE_HTTPONLY=True,SESSION_COOKIE_SAMESITE='Lax',PERMANENT_SESSION_LIFETIME=timedelta(minutes=25),SESSION_COOKIE_SECURE=bool(__import__('os').environ.get('RENDER')))
TEMPORAL=__import__('os').environ.get('FC_TEST_INITIAL_PASSWORD', __import__('secrets').token_urlsafe(24))
USUARIOS={}  # No real users embedded in public staging source.

def es_almacen(u):
    return u['codigo']=='DI02' and u['rol']=='VENDEDOR'

def codigos_almacen(empresa):
    """Only seller records explicitly identified as DILMA or ALMACEN."""
    from cartera.vendedor import leer_vendedores, normalizar
    datos=leer_vendedores(empresa)
    return {codigo for codigo,v in datos.items()
            if codigo=='DI02' or 'DILMA' in normalizar(v['nombre']).split()
            or 'ALMACEN' in normalizar(v['nombre']).split()}

def db():
    c=sqlite3.connect(DB);c.row_factory=sqlite3.Row;return c

def init_db():
    with db() as c:
        c.execute('CREATE TABLE IF NOT EXISTS usuarios (codigo TEXT PRIMARY KEY,nombre TEXT NOT NULL,rol TEXT NOT NULL,clave_hash TEXT NOT NULL,cambio_obligatorio INTEGER NOT NULL DEFAULT 1,activo INTEGER NOT NULL DEFAULT 1,fallos INTEGER NOT NULL DEFAULT 0,bloqueo_hasta INTEGER NOT NULL DEFAULT 0,version INTEGER NOT NULL DEFAULT 0)')
        for code,(name,role) in USUARIOS.items():
            c.execute('INSERT OR IGNORE INTO usuarios(codigo,nombre,rol,clave_hash) VALUES(?,?,?,?)',(code,name,role,generate_password_hash(TEMPORAL)))
            c.execute('UPDATE usuarios SET nombre=?,rol=? WHERE codigo=?',(name,role,code))

def user(code):
    with db() as c:return c.execute('SELECT * FROM usuarios WHERE codigo=?',(code,)).fetchone()

def current():
    code=session.get('codigo')
    if not code:return None
    u=user(code)
    if not u or not u['activo'] or u['version']!=session.get('version'):
        session.clear();return None
    return u

def token():
    if 'csrf' not in session:session['csrf']=secrets.token_urlsafe(24)
    return '<input type="hidden" name="csrf" value="'+escape(session['csrf'])+'">'

def verify():
    if not secrets.compare_digest(request.form.get('csrf',''),session.get('csrf','')):abort(400)

def guard(fn):
    @wraps(fn)
    def wrapped(*a,**kw):
        u=current()
        if not u:return redirect(url_for('login'))
        if u['cambio_obligatorio'] and request.endpoint!='change':return redirect(url_for('change'))
        return fn(*a,**kw)
    return wrapped

CSS='<style>*{box-sizing:border-box}body{font:15px Arial;background:#f2f5f9;color:#163451;margin:0}header{background:#102c4d;color:white;padding:24px;font-size:24px;font-weight:bold}main{max-width:1050px;margin:25px auto;padding:15px}.card{background:white;border:1px solid #ccd7e2;border-radius:12px;padding:22px;margin:14px 0}.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:15px}input,select{display:block;padding:11px;width:100%;margin:7px 0 15px}button,.btn{display:inline-block;background:#123a60;color:white;border:0;border-radius:6px;padding:12px 16px;text-decoration:none;cursor:pointer;margin:5px}label{font-weight:bold}.warn{background:#fff1d7;padding:12px;border-radius:6px}@media(max-width:600px){.grid{grid-template-columns:1fr}}/* CAMPOS DE ACCESO COMPACTOS */input[name="codigo"]{max-width:190px}input[name="clave"],input[name="actual"],input[name="nueva"],input[name="repetir"]{max-width:290px}.card:has(input[name="clave"]){max-width:470px}@media(max-width:480px){input[name="codigo"],input[type="password"]{max-width:100%}}</style>'

ESTILO_CARTERA = '<style>\n/* TABLAS CARTERA COMPACTAS V2 */\n/* Facturas: nueve columnas, sin tarjetas gigantes ni filas altas. */\n.tabla-cartera:has(thead th:nth-child(9)){\n  display:table!important;width:100%!important;min-width:980px!important;\n  table-layout:fixed!important;border-collapse:collapse!important;font-size:12px!important;\n}\n.tabla-cartera:has(thead th:nth-child(9)) thead{display:table-header-group!important}\n.tabla-cartera:has(thead th:nth-child(9)) tbody{display:table-row-group!important}\n.tabla-cartera:has(thead th:nth-child(9)) tfoot{display:table-footer-group!important}\n.tabla-cartera:has(thead th:nth-child(9)) tr{display:table-row!important;height:auto!important;margin:0!important;padding:0!important;border-radius:0!important}\n.tabla-cartera:has(thead th:nth-child(9)) th,\n.tabla-cartera:has(thead th:nth-child(9)) td{\n display:table-cell!important;vertical-align:middle!important;padding:6px 7px!important;\n height:auto!important;min-height:0!important;white-space:nowrap!important;\n overflow-wrap:normal!important;text-align:right!important;\n}\n.tabla-cartera:has(thead th:nth-child(9)) td::before,\n.tabla-cartera:has(thead th:nth-child(9)) th::before{content:none!important;display:none!important}\n.tabla-cartera:has(thead th:nth-child(9)) th:nth-child(1),.tabla-cartera:has(thead th:nth-child(9)) td:nth-child(1){width:10%!important;text-align:left!important}\n.tabla-cartera:has(thead th:nth-child(9)) th:nth-child(2),.tabla-cartera:has(thead th:nth-child(9)) td:nth-child(2){width:12%!important;text-align:center!important}\n.tabla-cartera:has(thead th:nth-child(9)) th:nth-child(3),.tabla-cartera:has(thead th:nth-child(9)) td:nth-child(3){width:6%!important;text-align:center!important}\n.tabla-cartera:has(thead th:nth-child(9)) th:nth-child(n+4),.tabla-cartera:has(thead th:nth-child(9)) td:nth-child(n+4){width:12%!important}\n.scroll:has(.tabla-cartera thead th:nth-child(9)){overflow-x:auto!important;max-width:100%!important}\n</style>'
ESTILO_VISUAL = '<style>\n/* FABRILAR VISUAL V1 */\n:root{--azul:#123a60;--borde:#cbd7e4;--fondo:#f3f6fa}\nbody{line-height:1.45}\nmain{width:min(100%,1180px);margin:24px auto;padding:0 20px 36px}\nh1{font-size:clamp(22px,2.4vw,30px);margin:0 0 18px}\nh2{font-size:19px}\n.card{border-radius:12px;padding:22px;box-shadow:0 3px 12px rgba(16,44,77,.07)}\n.grid{gap:16px}\ninput:not([type=hidden]),select{width:100%;max-width:320px;min-height:40px;border:1px solid #aebed0;border-radius:7px}\ninput[name=codigo]{max-width:170px}\ninput[name=clave],input[name=actual],input[name=nueva],input[name=repetir]{max-width:260px}\ninput[name=cliente],input[name=consulta]{max-width:300px}\n.card:has(input[name=clave]){max-width:430px;margin-inline:auto}\nbutton,.btn,.volver{border-radius:7px;min-height:38px;white-space:normal}\nbutton:focus-visible,a:focus-visible,input:focus-visible,select:focus-visible{outline:3px solid #4b91d2;outline-offset:2px}\n/* Tablas generales, sin cambiar datos ni orden */\n.scroll,.contenedor,.tabla-contenedor{max-width:100%;overflow-x:auto}\ntable{max-width:100%;border-collapse:collapse}\ntable th,table td{vertical-align:middle;overflow-wrap:anywhere}\n.tabla-cartera{width:100%;table-layout:fixed}\n.tabla-cartera th,.tabla-cartera td{padding:8px 9px}\n/* Selector de clientes: razon social, codigo, NIT, empresa y accion */\n.tabla-cartera:has(th:nth-child(5)) th:nth-child(1),.tabla-cartera:has(th:nth-child(5)) td:nth-child(1){width:40%;text-align:left}\n.tabla-cartera:has(th:nth-child(5)) th:nth-child(2),.tabla-cartera:has(th:nth-child(5)) td:nth-child(2){width:14%}\n.tabla-cartera:has(th:nth-child(5)) th:nth-child(3),.tabla-cartera:has(th:nth-child(5)) td:nth-child(3){width:18%}\n.tabla-cartera:has(th:nth-child(5)) th:nth-child(4),.tabla-cartera:has(th:nth-child(5)) td:nth-child(4){width:17%}\n.tabla-cartera:has(th:nth-child(5)) th:nth-child(5),.tabla-cartera:has(th:nth-child(5)) td:nth-child(5){width:11%;text-align:center}\n.tabla-cartera td form{margin:0}\n.tabla-cartera td button{padding:7px 10px;margin:0}\n/* Inventario, cobranza y recaudos mantienen scroll si lo necesitan */\n.tabla-inventario,.tabla-cobranza,.tabla-recaudos{max-width:100%}\n@media(max-width:700px){\n main{padding:0 10px 22px}.grid{grid-template-columns:1fr}\n .card{padding:15px}\n .tabla-cartera:has(th:nth-child(5)){min-width:680px}\n .tabla-cartera:has(th:nth-child(5)) thead{display:table-header-group}\n .tabla-cartera:has(th:nth-child(5)) tbody{display:table}\n .tabla-cartera:has(th:nth-child(5)) tr{display:table-row}\n .tabla-cartera:has(th:nth-child(5)) td{display:table-cell}\n}\n</style>'


FC_CLIENT_MOBILE_CSS = """<style id="fc-client-mobile">
@media(max-width:900px){
 .tabla-cartera{min-width:760px!important;table-layout:auto!important}
 .tabla-cartera th,.tabla-cartera td{word-break:normal!important;overflow-wrap:normal!important}
 .tabla-cartera th:first-child,.tabla-cartera td:first-child{position:sticky!important;left:0!important;z-index:2!important;min-width:160px!important;max-width:220px!important;white-space:normal!important;overflow-wrap:break-word!important;background:#fff!important}
 .tabla-cartera thead th:first-child{z-index:3!important;background:#34435e!important;color:#fff!important}
}
</style>"""
FC_CSS = '<style id="fc-final">\n:root{--navy:#182d4a;--blue:#315b87;--red:#963b46;--green:#367552}\nbody{font-family:Arial,sans-serif!important;color:#23364d!important;background:#f1f5fa!important;font-size:16px!important}\nbody>main{width:calc(100% - 36px)!important;max-width:none!important;margin:20px auto!important;padding:0 0 40px!important}\nbody>header{background:#1b304d!important;color:white!important}\n.grid{display:grid!important;grid-template-columns:repeat(2,minmax(0,1fr))!important;gap:22px!important;max-width:1150px!important;margin:25px auto!important}\n.grid>.card{min-height:155px!important;margin:0!important;text-align:center}\n.grid>.card:last-child:nth-child(odd){grid-column:1/-1;max-width:550px;justify-self:center;width:100%}\n.card{border-radius:14px!important;padding:clamp(16px,2vw,30px)!important;box-shadow:0 6px 20px #152a4914!important}\ninput,select{min-height:46px!important;font-size:16px!important;border-radius:8px!important}\nbutton,.btn,.volver{min-height:44px!important;font-size:15px!important;border-radius:8px!important}\n.card:has(input[name=codigo]):has(input[name=clave]){max-width:520px!important;margin:35px auto!important}\n.card:has(input[name=codigo]):has(input[name=clave]) input{width:100%!important;max-width:none!important}\n.fc-company[data-company]{width:100%!important;max-width:none!important;min-width:0!important;margin:24px auto!important;padding:clamp(16px,2vw,30px)!important;background:#fff!important;border-radius:14px!important;border-left:4px solid var(--blue)!important;box-sizing:border-box!important}\n.fc-company[data-company=comercializadora]{border-left-color:var(--red)!important}\n.fc-company[data-company=fabrilar]{border-left-color:var(--green)!important}\n.fc-company .fc-logo-title{display:flex!important;align-items:center!important;gap:20px!important;margin:0 0 16px!important}\n.fc-company .fc-logo-title img{width:clamp(110px,15vw,240px)!important;height:clamp(85px,11vw,160px)!important;max-width:30%!important;object-fit:contain!important}\n.fc-company .fc-logo-title h2,.fc-company .fc-logo-title h3{font-size:clamp(21px,2vw,32px)!important;margin:0!important}\n.fc-company .fc-scroll,.fc-scroll{width:100%!important;max-width:100%!important;overflow-x:auto!important}\n.fc-company table{width:100%!important;max-width:none!important;margin:0!important;border-collapse:collapse!important}\n.fc-company table:has(thead th:nth-child(2):last-child){min-width:0!important;table-layout:fixed!important}\n.fc-company table:has(thead th:nth-child(8):last-child),.fc-company table:has(thead th:nth-child(9):last-child){min-width:1050px!important;table-layout:auto!important}\ntable th,table td{font-size:clamp(13px,.35vw + 12px,17px)!important;padding:10px 12px!important;line-height:1.4!important}\n.fc-users{width:100%!important;max-width:none!important;min-width:900px!important}\n.fc-users td:last-child form{display:inline-block!important;width:auto!important;margin:2px!important}\n.fc-centered-back,.fc-actions{text-align:center!important;margin:22px auto!important}\n.fc-actions{display:flex;justify-content:center;gap:14px;flex-wrap:wrap}\n@media(max-width:750px){body>main{width:calc(100% - 16px)!important}.grid{grid-template-columns:1fr!important}.grid>.card:last-child:nth-child(odd){grid-column:auto}.fc-company[data-company]{padding:14px!important}.fc-company .fc-logo-title img{width:110px!important;height:85px!important}.fc-company table:has(thead th:nth-child(8):last-child),.fc-company table:has(thead th:nth-child(9):last-child){min-width:1050px!important}}\n</style><style id="fc-consolidated-fix">\n.fc-company[data-company=grupo] .fc-scroll{width:100%!important;max-width:100%!important;overflow-x:auto!important;display:block!important}\n.fc-company[data-company=grupo] table:has(thead th:nth-child(8):last-child){width:100%!important;min-width:1200px!important;max-width:none!important;table-layout:auto!important;border-collapse:collapse!important}\n.fc-company[data-company=grupo] table:has(thead th:nth-child(8):last-child) th,.fc-company[data-company=grupo] table:has(thead th:nth-child(8):last-child) td{display:table-cell!important;white-space:nowrap!important;word-break:normal!important;overflow-wrap:normal!important;width:auto!important;min-width:120px!important;max-width:none!important;height:auto!important;padding:10px 12px!important;text-align:right!important}\n.fc-company[data-company=grupo] table:has(thead th:nth-child(8):last-child) th:first-child,.fc-company[data-company=grupo] table:has(thead th:nth-child(8):last-child) td:first-child{text-align:left!important;min-width:160px!important}\n.fc-company[data-company=grupo] table:has(thead th:nth-child(8):last-child) tr{display:table-row!important;height:auto!important}\n.fc-company[data-company=grupo] table:has(thead th:nth-child(8):last-child) td:before{display:none!important}\n</style>'
FC_JS = '<script id="fc-layout">(function(){\nif(document.body.dataset.fcEnhanced)return;document.body.dataset.fcEnhanced=\'1\';\nconst imgs={"grupo": "data:image/webp;base64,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", "comercializadora": "data:image/webp;base64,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", "fabrilar": "data:image/webp;base64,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"};\nconst norm=s=>(s||\'\').normalize(\'NFD\').replace(/[\\u0300-\\u036f]/g,\'\').toUpperCase();\nconst path=location.pathname;\nif(path.startsWith(\'/consulta/\')){\nconst main=document.querySelector(\'main\')||document.body;\nconst headings=Array.from(main.querySelectorAll(\'h2,h3\'));\nheadings.forEach(h=>{if(h.closest(\'.fc-company\'))return;const text=norm(h.textContent);let kind=text.includes(\'CONSOLIDADO\')?\'grupo\':text.includes(\'COMERCIALIZADORA\')?\'comercializadora\':text===\'FABRILAR\'?\'fabrilar\':null;if(!kind)return;\nconst wrap=document.createElement(\'section\');wrap.className=\'fc-company\';wrap.dataset.company=kind;h.parentNode.insertBefore(wrap,h);let el=h;while(el){const next=el.nextSibling;if(el!==h && el.nodeType===1 && /^(H2|H3)$/.test(el.tagName))break;if(el.nodeType===1 && (el.classList.contains(\'volver\')||el.querySelector(\'.volver\')))break;wrap.appendChild(el);el=next;}\nconst row=document.createElement(\'div\');row.className=\'fc-logo-title\';const logo=document.createElement(\'img\');logo.className=\'fc-logo\';logo.alt=kind===\'grupo\'?\'Grupo Fabrilar\':kind===\'fabrilar\'?\'Fabrilar\':\'Comercializadora Fabrilar\';logo.src=imgs[kind];h.before(row);row.append(logo,h);\n});\nmain.querySelectorAll(\'table\').forEach(t=>{if(t.closest(\'.fc-scroll\'))return;const box=document.createElement(\'div\');box.className=\'fc-scroll\';t.parentNode.insertBefore(box,t);box.appendChild(t)});\nmain.querySelectorAll(\'.volver\').forEach(a=>{if(!a.closest(\'.fc-centered-back\')){const p=a.closest(\'p\');if(p)p.classList.add(\'fc-centered-back\')}});\n}\nif(path===\'/administrar\'){const t=document.querySelector(\'table\');if(t){t.classList.add(\'fc-users\');const parent=t.parentElement;if(parent)parent.classList.add(\'fc-scroll\')}}\n})();</script>'
FC_LOGOS = {'grupo': 'data:image/webp;base64,UklGRsQfAABXRUJQVlA4ILgfAACwewCdASrhAMIBPm02l0ikIyIhI9WpoIANiWVu/Gf4pucy3Yxi3PuP716Q3Kvfm8z0s9aeXL7b/Fecf/ReoT+0/672BP7f5Z3qT/cr1Bftl+2nvW+kH+/+oB/ZupZ/d32EfLt9oP+1/9jKZfH/94/Gzv5/wH9y+7v17/FvmX75/bP3A/vnuDZa+uj/C/rvqX/Ifu1+l/w/5Ae4f/N8C/yb9i/3nqBfi/8v/0n9x/b73Yfiv2A7we1PoBe7v03/f/4j8k/jZ+E8yv4v+3/7D3AP1q/4HlHeBh5h7AH9B/wn/Y/yHsAf+f+t9CX0f+1HwMf0P+5+mD/////8Lf3d9oYchyUliaw1MOyo5KSxNYamHZUclJYmsNTDsqOSksTWGph2VHJSWJrDUw7KjkpLE1hqYdlRyUliaw1MOyouc9tkqP8NkOBs58sR1bds49s5ByCUmxj/RYkInXf6Qp0LziPbY1faTkDkbwEGGrd9SSZh14ZuHOCdtrONgKS3U2KHnHr8EwfaHSo4vurDim4W9+1Y857D1/OZkcqrXNu+609Tbkzlly7IOFA+cUNTUw9opNmB+WlmA/jjd8xUkummv/Uxc0bRJePiOe91+mC++PS4qqMyjzHqb+A4/HddiI7ILJv4BoslyAG4Htk3igxE7OrfmXgLy4yNJBoYQKiRw/IZ+RvZBZQu957TAP2SXJXBFkhFGbizM0SaaOqqeJBDvkYvYalK5sypI/18/2C58JwEl8XhSTPo35QNWiS8t7SJIIPkzRTC9VS93lKm5Xf46b4zkgiJ7OPB5OMlDi8FQavKDVy65ANfXPKa7KnCbqL48IdBAy2wqVTXJ9qMZx5cxYSgx6SjkZlEasu4GhOqDX/Mmd7y38DHtl5KP7zd5fJv6hap4l2r6Opfxj4Q5zga3OcVZt9U2kjyq/6BpNzqGLMReFjM4ORntYZZgvk2I0AwL0QOER2fqiwlAsLvJQ6hXCyTzcvPdLMyoSEkbloMxnJhwt28ak5YQPDsotgcRJH435S78/Blv63hxSJXbcZCoLPkNewvFn5GSFJBu4TLOchGyLqVu0kibSq7NJwtLwrhEy5CZe4WnoL/65by+9L6fCj9rgR0+7oOL4i0x9hvZOSsNS+PvkpZaL8i2S04h95CIEio+nv0e/u1THifBvH0jLPy3SNTARpLJr5Fg4yUwr2sng6R20GUcbBOzFF4kxWvOuMfuGvmgLMBbwa/ZbfRgiI7PIxwj9wlFv7NTDsqSGYhCePSxNYamHZUckKYE6WVHJSWJrCB85SWJrDUw7KjGNpRyUliaw1Gieliaw1MOyo5KSxNYamGAAD+/yBgAAAHb9EAAAAAAd8xz6FqmMYBlIoRN76VDr5VxP5RW4u+LVUE4Ay8bNO61Mw2bGKo8XlebBMIZ4dVUDadTdTRJH3MIVQwCk7JjZFj8uSdipb+P5jLNaDtHKqxv/wmpKmrAZ7zF2xoeo4jHTcnRnuNLhBSrIOBf4+g6CZE0NmIMhOJXmqB5djXni2hCStoksBaEWpQGfztHTEpVDR472TGqWvOfwI4ImhVi41i8kA4i/haa0N0BWkL3Rn1Cm9LOssdLvDRxWIT8P2bhJ2ejHSnrRppTD5pLj8AadEtfRskxP8wtb1qY7HAhnKHys/epv81u3Y9GVIl7WGgqddukbiQO8P9NHaZqvevnlSr2yCnRTVWxbYHHr4f64fc3Htl5zzc0fUtt1RWPl+FBcVuDi5wpRVSXY4F06/mONSX04DnIy8xO5OQ0sDLHOF36ph7OOfyIeOc7HVQxCwOZvCT2/Pfpe/qt4StisXq+7glXu8RajgfFlieu9Ld9guAz1wmLif+kKwyQDtFVjq9JLn7wAlVRNrNxa4QULSuj7Zod+R6kmNeEcTP7wamu/nYbPyi9VTT+e2OiJyBteglQ5G4LkY+xpMROSZs9ADgP0wePzdwAgpzBtDrtPM4iRgGroV4t5G3EpgUZJ6ap+1usqoGcH8mCkL8HI/K+JRnLIY1gYTgY8bMTQC5HXthMhAlqjluv2JewJhN/phgR0kQjJu9nNd0Gqn9JRJz6r954Bj/rxaIWMdwth7/xl0yWNQcIGtBVKrzXFtm/orc08jPIyG5PEvvSW4QKKme67dPaY9lbpTXQzo5NG3BcWogzRFuLe1YpVyKUuBiz+KNQHDUFIvQPt38W7bcgm1E4ejmwlFbEl6aw6/DiW35QReMBoqUWPzPf10F4MAbYIwawod/y8huWQfrSRbHzN4Tg7bimBY4h6f4SeTsBd7cimL3aiSy7WaCWeNYXtJPK7cP7AHe88WqxF28r2jFY4bDruvqHMOxWO5ufB6AoCH4adY7+5u1YjmsJxO0eELtM403l6OJlLBbMHT1ysHzCiV1AfSNTxIyYTUUfZBNbfI2eAzlEXGZgfaXiqhILvpz/KymshO7nVT2MIK5iywx2yJRuk3LGc2plCZqw8dhxEexZ0BN1LMEYy2nE7l9xtW00Z02dvbxjzrtubQocsvnIWWFC80ZxPsqlbFt5NsQG9kvB1c2xeOLDVcA9Uqsc6Fxndyh6DsX4Wy+WUU82jYmX+GRmUfIJcMLQ7iAV0QZD/vLAfy8PFSN9L+TthbyCaldm7yZJcBIQP2FTJ/jo8k6+ko/73I83KXNHX+HMT9JnofhgFQuNkY0tt7XUaTTWcBZsaI+A7MpVubY2nJ/mi4GZR3KdsMgVdiaVpgCwJdi+0o+aMk2GTggBN6P3fVmMu+yNyH2I4hI+jhMxxwsmWj22PutRnzAN6l1VLOzH2HvA2c1GNfXPkcFH8SF7rlcQ3P/p8Tjjv0rclyd1uywwmRF7x9+FVZUu9QkUrPALWXadrdfKTOD4Yz3JKpuNQ+qa6SLerPDyqETD+zeKCNl3H3MJVPcUow0kuChG47hYS53fAEwy4Ana4kEmO/z899vdJmHCxzsADTpSm/oECNlnsL5mX2JrlZjhWdYRNlmRglR6Ziya7xZEwxqPx2hanM6LJkS9Qst1PT2lnv6REUGwcvJeMvtRKNRAgou/WyyLt0xFz4MnzckHiGXnSADBma0P15bIQ5tyss11shaKW1989GSn1opWpYDsSdKUFwglmu6SGMn975W30tceAsUrcItx+1Ny25eXY66nJhroLHK/hpG04lqJTC/Cf1OE2UHZ6TtvMnmlOGbfXl9fXVeYB8csCoDlfTBDsMH5kiHC3G9pu4f9I3pHV/Nny6DNhRYJxEfDou0i/pv9R6bQuVChYAzAM3inOVbdMqdYJlcYZdbrAMKVGTyPf4lQCMZcZPZWyDdPHhM5JlCJi+dmz6Rt8+pn/pGF2EwUjS2N850lhDm2cyt0W1WdrBMr3tEthneZD/IJwolOQLTZ3RepEOcJ6O/PbLDIk9Z/n+2Jdzy0CxZJ0WADIPfQmDnKK6exjt1QvF5v2++qS0iIq3jNNssqpUBtNfo1ctzUaVu9FrCAn3w51BQESa6/2Hx/fTwy9vgCm4q6VVNt816rvsOMpKpfDPvEwSjyTQJMK/OAVlYmQUFRh31rh4ap5IA8S3rQRVwMn+iebh905iRbtmM4s9MeB86mrkjU/PAsXgmdZafn/fWe5gI+quD0gfIxZHE42zGjKr3zSYO6wpEa7//MP+5BfxMZzFEHK1Jpg0s9JRKPKLpG0RWMGWkqLl7ggkUY+3Qam5+XEWFLH8uVyEoK6OjcwjY5W7YxfmAIvl3Ro3WWqEzGVn016w3EX+30NEpUIU3zaWWoXI9XUORe6ZlulEdyXB92B5/pGBuSPwgQmdzfhM7XbbrUscTAVKnKwRWmS9opjKgdMNk6zTew4jZYmI71cw0QvmBQEzcS0Yg63J5+1aJV0IudOIh//4UntB+JICKQVC05HFiw2TLPErXdW+BmLCsQ+NSXbL7rLnsJdcJa5j0xHCRSG+pKANfbkXR7w9ChzlFsYwxrJxc2SHMm4eQ1b/hsKr+du5n1Adzl23XXxObm9nNE5qfSyCXqp/9rzqXiDa7AEeWV6GMXBizcnvrBWW4asUt3RLqbub4pPettFUtXPFqkx8OERhsOiYCXA8W4k26Wh5kp/Ut0EFT4FaX5DQRrbZBLvrz/9LURTNrtploDSkEcb34CJ7xhZe60xZcVGpANLPyLO40dqR9MKrB6R3GxeAVu0kMcosAX6ZC9uD1lHLYnkRGQVLNYhLtAyLpiLExUBqZ05kL2D0+XBEULPLtr9zN6qZVJqkbpR900bKhxsJsCoan7+hsssvq+f/6d6/QX45EmPhQMyDEjQJckVmg0wuqHXaHV7HtEVOpxNg2dSIO/I8Xqptd5WnkQMnNH8yNc0hHBcP2arGleoo9UvgbuR1kxGOjz6/XcrzJYkmSxD4dopB14I+0pVoWugHsxhrA7eLfd55GgnIDhzBosSGuOCl04KEgImDd/Pf2X1z/eokHmjCWka3xrnNquHDTWawrL5aIEGyXn8pZFKezS/IRk1U/JpPiCQsZPEPeZMxC16T1M24nrfmzb5JQZTZ7le4VuQu884DtaeIhVNu7sPGmHe1zRkl8VgXJN+b6Dcg/WCZNQfhtwC+F5Uq7cxr5hMrkn5ooFvpAFDqmDHF3sElnAaurD9HzBibKlCJKE3tjzxiytztXLBuXNWLZjrdXq3lEDj7FI//r0xovcXd30SU9PXyfLEXS5AOlY0nKc+4yIJd1TNk7c71LL6tQRCwxcmX5jjYBqhfBJZ9+9H24xCHCbx4EcCaSxLb0/++SYs410rqwmbGLg53uxosSVxrQo/nVV6pZ4S2McoRUToh9VBvv/B7Rs8JTcUsLN8klvc9QxxcoWfhsEWQEdrh8RaT51mfdAqx3RYcGuAni2dyp+Ph/eJYsKkoa2oX/VYH89bLxC0DgLpW7YGORGNJtsnco/jXV5Tyxcv+eSCCm6+9qCFlYrv+jTGMvy4gRfQ0vbzGGhZhCLxNMqh10l8DUTdfTE6BUydw0lEt4sqiju0htYWznM0IO8DkDInX8HsLdsGPZZKDkOWv3/fEWG95F1DPOAbqzGPW3InF3O+1pV7QdqbBQJS9BIm/zXBHCvCu6VFZdxGjc+ROYmedzISyl4fG4/ed5JvK5xtzzF/TaPDyOIcKi0rQET1hO8wLHoOETgJ8E5XA3hordCDsEZiBYg6JFHrtu79jPKzmHiXeSpWRovmKf5yZgwORskW3wM2i1Q8cNVGEf4IhZCP6fvXyoxLfiFTCs+/fiH8hApCO7sNpwnSdI31tsajzwX0J4J0msCjzF6bmQ+X6QqjOtm+isk2Izwu3Bk0Dr3ibsIQPCcFFrLdyPV5AoOFrhDSrB6D1s5tVGC3Jy3I0ypFw9ZttDOskLYi+pBH3zzLuScHZzmzHJTx7f5qBtXd4mQIu3MbmCsacXL8shE/TsRSR3AHEW1VH3qznPxpST7rfIKHvSiiP86cg/ioN6NP4ow++ZANrX4kAl/IpaZfXtiHNH51jOiTkf4DJ976Sc8qWnXGCkdWfh11YIff9XvPvHXIJZN2q/0sQMZrcbDYQQNCpXToVeICcH1vzMbBAJcDP6s/L7Vw7SdpEkZMPDx8IiMSD6c8PKepOL6q8Gq5SXiu2OpVb57Y80oIiNjM5IyGIckwSuGZISflPPp5T593uAbPORgZHwOnqsjwB+9OD1/vN5gJFSvzHlqAzPrA/AIzSqyX1Dz/iAsX6clr1gG3HngBfBU8OoUdNax7GiSgypW+eyv2/+7+oO5OMyblp0ZkbAntr4TMxGlr9sBwzSRHBvbE22+h5uPM1ArQormSgOkMpgEigixLk0GQT/mmXbSzGZnV1gsX41751dB97KUZVlB7tVnafIGz7zLD40E+8pQuxVC+PL0gpos0JXyiRME+tz0ZOQrKkp+2J6b3iKd8k6O1JKjJJKABFpr3TWuSuf8WrjNW6uW56juHhqV+h8dt94cvDVbtBXUYKQOZnK//jAQEk8SbVuuhRCDyWvEt4UbK3o9y1N/nMMtpyppw4tSFOKxIZxzb48FQoaPabt/CcgMH0F4vPFj9ITEWESx+tycgEKUYb45i8+6P5XOrjVVLZBkw1CUf5NjPp44n1H1mqBkX3a8HTjY6GGxbKtW0zH9kCTv5nUWxRnuh6amHzekcs6MYueoEUTzZ73F5pxGw+LZXPEckPfjYO0i/X2IvT0zId8rrpMVWwYJa+vEKHY6W2URtkINhyRjmoVnOvkLbIOhFeikyvCBpui0C47RMyrhaVQDpaAVHQYdDysrCfI9IYPIffIkT+EDdtBUYlraDAI40Y5gRO7PtKzDvbBETgfeKlz1SwhK/2BDj7zpRKrcyjmdbLPqDU2+ZpcPVCyDAtxqvYpgV6HnKq+NX4rSWU66qhTPWwqNTYBX7ytFIL3KnYY/bkTxXoKpafvC1mh8Hl4Ayxz/fHDSDey43l+sPLb+cYeOY3LYdFj/aVOKuWqJpENwt12iR53bQLr+Fs0m64WIKTDlO2h2yTw6Tf3F/wb885tbHCGdFEfOxGuuAauME62G+H2J5glcGAoWjbecBgZJQsjarir4HHupeoAxhjSqxJaUPHqLarz3pC1WbtOX7u/0EOA58sed9eHJFJkhZmxFdoJZELdyuvCeiYxF/+M1CJRHVDZ0YEf+X8hbX8KsuXh5kJF37xoJGnHHlr6QHwl4uqTMeqXkSrPQPQpDT924CTXEQRTYn0XbSwd2YQ551kVH/38DPCIeD8F6vcIDPBO/atM+eN4rUKXOwRiYwIbZ2UjSL/3X8mQUOK22oIMzb7g+91eGOToUjsnSHjd6OO0/3GyJBDPAMHAYsTYE26Y5PHlFybO26kD2fXGNaSHql/Zy0f+l1Mxw62fimw1LopUN6zj9P/BbsEL94OZDW6H8HDHfBUXEL+I06spCHm9PKhAAVomfpUwJFVmNQk8BWEP1H6HNh9YXtMd+BLMf+rpGsKnN1c8dByEjrETdQngUAs36OL3gDjDscGL2DJMJG9p+GrIbCrTq/ptKbrk48jI2o9RVT8/glEZ78aO/2ddzUPKUdnCFTNK+awWi8Jpf6LX33aXrfGuBFvT5SAp5VzptgsjEP1/zSmHyCoVFmv6bSufc11eFIDghJyM3UsMmBgKkDZVDKiVjIR3oL5nlfS77n20iym2FxT4fu/QpD5jxwSkx8lAKTL/NJj+eLnnIWYnFlxBaANQHFSQFzB5anuhTHaYlHBP/T4qFbHsH+hMb2oy0cw/41DaFPHuBeXVb7ctPojizZJItYzXxZ0BsX7Oje37dgkvr77Q44UUdVXXLpKEPXNGgn14oH7XsnTW6lTY2rpP3y+9vEbcqUIghDVcstUsJ16hmZ0+IKMsHgajNWm2HqCg4MdiQVvo8WFDRUHpQ4jSvOnA6JmrV4bbzUWpnnJUBr5DRe7vnrk3D0Gs80ZvHqfZWqwhKihKTf/2EfyiJAlciP3pC6ngT3VnVxWLvvS9uBjOrTBN8XvxBRoiH9t/R0gtupe3ZGpRkE2hyJZOPYxAsapUoGoJVUBX//2EszF+OejuOXZ1ZNUFWtNNVuvfBz1jSrXcZiJSMpW3IO10UR65Fw+HFw+MtHYGP/n25T0QeqzNc/KxZp5jHjRactTYVN1FJYPz8i4EJM/yYDUxkcUq/4sjnNEuktEScEnY5FfCm7wAZHsQsPsThgcrilpyEWygINZJFmq3CEoRovkYOIRhf3Qb1xvnWVQ4ZQS8wadT7x3Hoom8O/72ZiYcU2YA94LmsvsNj54GTyj8ulRlTmIZX6LytJahGCRPjfR0H7tfkgB5J50raT+Rti1gHst158BHQTPtBwt6WdtjTmROtaDUNwNKEfSTBOWcppqt1VaZ5c/Dt9lP/UPAb7GWIvPAIdcN/n6Z6IE0SlKfWytMK4wEk4C3Pzc8lgP12IAaaleYtW2CQMXAuu3KgOL2oNrbWArh2gE/0+Ek7ht370DB/Fg7TGxLzcXmGkPE7pSJ4BSW2iZv3dkapQuP3qXXe2zuzvNHfv81NDnjw1jJJ0zjYVyXv6Ya8LyLvvAbld4CUHAkA21JMRFxvzXoQU4FJEdA3c4mqCRS9v+r+A4Ip8HLia6jUvIJqHWNY2os8Zv0YGy7AFJM+SwDAf4PGy9PM0QjRAsqEooVRBWql+yzA/3sCw5M5sWWQgyapkDxqfKdJWMwB0iRTzserM/VU2diCmfq6sy4wwggsc/hRTc0iCJM8kZ0RPBbwy0NwPblGJdmj8czwfBheEXrdqkUE09sV9HfTodw+bN5rVKlH5OPuKeVFOBAkK73PsdPDazWc9cPi6Sos4gz+hb2tnsDl0+0UrZcdzGTb85nubJsSlZ3X60v6qRGJSzaLPxQN8ARbKwBJYK3ieKn6/aPskCC77tbdmQmxg5619bvwA0XgsCSN3bqgIfZDFbOAT6LPOd0Yb5OkANl3XviEUL4eHdsP52QPkX9bA2cPaAaU9BedKiv4e9i5BWo6tsMldRvmb+R3DI/EWD4JygjRY3ydpJ8U92aQ0VY6Y+99YIQwulVvzKd057l2tFwQQD6E1jEX1gySKRubVIAVE1dQtgEuyWambGEk9g50/CPLYzDYo5+1FqvSzQ84ys95oGMgjw2qSijzLDHD0swdZ31aqzdAYiEEaMmwsq/f5gGB6V6cynmyT15Gi84e+ZFunIhoBWKsafRfUBbj06BBJVz/bMHHUts50C2HLMmHuNe49GruLWcco/o431tyv4YqOLU6HgCszbk2M+Mq0ZdGtQ3CMd7AI7xn6lQPmtmFe2uCMxEv4pMuBEcHzXWMgGdwdjrHMjcjXDvwEgAFGrdAEnir79FSHo5PV77Oqbf9Wxn64loYW6eL2E9TCpxMJnTVmUbEJwe9QRSqSvsaeFPrWUJSxfnTjzORkAlu/rbpw//Iqjtz/YESq6dPhVF7HfMHZtAbH4hs87w89W91HC++CUeLhNFiFuDB73OHtX1fQf7ycSxktm3zcMEw+iePLu5RvYHlAMeaPmAho7bbe48Q22Xu6KLMqavdCf3+BEOouV4RtLD2Fcf1ynC9qIdfC05xjo7vQiCR499LuUjj2T75ERJHoPARUzHuERlResHWtYZOyRnWbHe9aEf5BKgtP+ejEK+nR1u9OyHEUNQe3gY+XNXoBFkjjarb6J5t57mqY3e6uYq/PtrujamUcD+J0PJ7vfvXYq30VXJ7Tq7F8iGMKQgLxuZ3kbn2834n6Gw6XQK0sTDxtgzZBTmXRFOfVXcCDQXwoWTecstKbHt/C+vw8JE3Wdu6kREVuEbtcU8HSlm6RGrGFjzG/5yYuwPYV8eVfsuTBu89e3Y1xAozuxewHDg2FEQ1eeYLTYPMGJau9w91BqOvr8XIcSduJPm+sE9NL/e803N6a6Sjejc7Z/SqBxkK/h45Z6rkWCIRn48CMCwf4dW7XahSJAYFv4wHVnebxKaZ2P3WQ1komqvVtlLp748ASe4xV1d2/IqgtMcE3nBuqtfSikyxw3NhCjkcFU8+K5nkSOaY405JMik2i6DFPgGb0y3DK2ISrMgDI6tj4afnkbSvje83nRnhjJ8x23m2dzPUgN1iXWdgDTujBZqBG1Ft5YfSuoCoSpTefghALxVXcXuj7MF5KL4MBBi8FgHVV3/orh2T9QRyBFE6THbXtQi0BgsltGRoK+p/FG/i1lwlDnm4phHlYAIpj6d3kbWd+gnGX4kdbdI1UOxDD/INoOgmgw8UJm+t/1ebmaMDMqDlnWUWzV7CeagRS1NDqNuOWdaMCXvHdW+EMqTWlFsj0PHLnANtBjcqP9tagvCFW5phX3kn1swtaRJtC60EBtesNClHJWzn/J0qOA/ES25B+KL5ljYrnxwLPZ3dkxyJlTdhTh4QO9QIsB3kTR6q0L9at4D1EaI3FCfNmcF4FNf6RIKB5REmUW+kqsKLHkVidRIuXXmNtGyWFVVdtb11P6XsvYEUkM4rW8p3X1Gh/W95yJ3/eDNUQWbxSJO6NQ5NZohAfq+XTngHIgqqoXa1TQdU6i3C6tm13Tyn6gLqj6/tLRuSNQNbdnsNi5igv1HwVWqx/59Nuf96VY2a2NnWndgWLXwrdJ7HP7ROGorl0s//4bMzSqBBkb35uk+JgL5D2k3xGk3VMjbVdt/SAFrGlKWfxa7q4vzvXBaiG4aEeJrPUHaBYaBrrstO5PVL9GbBDvstcWJsNdgdAUpZzZdQQJz9g3bxkuA9fPGIUnEzhoq8WJyG/ks4EnZrQ0B7GTlj2+2mNZ7OfRmXWEEM6YuFiI3rCYE7qoDlts6jTrCmwOO2y4kkCkz4UheMCutypYp2o+QkgwdAzJxs+y5ZYV3HgwgPBOzXGiUTuweZfbSaAjo4jLaHCbzQJuDPF8HSLUxGlFuKoUsX520wqyuRnxORNgIYsVZBWfPLqPT1Iuc8kzkuKaaIERyoDq68YxP6HFsUbvjoAxGUPGS8tAnQkV106AcEy9oYODI6lyTeYUwMdfnWoVccDCDzF5OmSFuACzTTSjLUVPE1/sXlUEMWeVoAHSDuoZgD5sHLpcQkz1qLwQ3xHICmbhDCugD+q9LxkEPNyhw7DJVU8SIZw9VW+tj4xge8OHKXaNSrXbcD8CZoUVT2RBr61D2QAeN50ol971/FAjJw/eaiUhj1TLVNh9sqalzl+u/sNqE2QfFerBN2v6eMHFLrXRyvm5cuaiOJu4mdwK9sQ4F1nvZnJx80Pn7O8O89C341GH2miyJAKC4YUcgcspxmWqCmwr4voRX+4ZMiDFlFXhp2xxLecPdn08ov8t3lT2tb4t5EndNqh6WO44EPGKaJLge1iO2nXtCF6eicZgYYAAAAAAAAAAAAANCJgAAAAAAAA==', 'comercializadora': 'data:image/webp;base64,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', 'fabrilar': 'data:image/webp;base64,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'}

def page(title,body):
    return '<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'+escape(title)+'</title>'+CSS+ESTILO_VISUAL+'</head><body><header>FABRILAR CONNECT</header><main>'+body+'</main>'+FC_JS+'</body></html>'

def card(body):return '<section class="card">'+body+'</section>'

# PWA: public static files only.
from flask import send_from_directory

@app.get('/sw.js')
def fc_pwa_worker():
    response = send_from_directory(BASE / 'static' / 'pwa', 'sw.js', mimetype='application/javascript')
    response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
    return response

@app.get('/manifest.webmanifest')
def fc_pwa_manifest():
    return send_from_directory(BASE / 'static' / 'pwa', 'manifest.webmanifest', mimetype='application/manifest+json')

FC_PWA_HEAD = ('<link rel="manifest" href="/manifest.webmanifest">'
               '<meta name="theme-color" content="#173b63">'
               '<link rel="apple-touch-icon" href="/static/pwa/icon-192.png">')
FC_PWA_JS = ('<script id="fc-pwa-register">'
             'if("serviceWorker" in navigator){window.addEventListener("load",function(){'
             'navigator.serviceWorker.register("/sw.js").catch(function(e){console.warn("PWA:",e)})'
             '})}</script>')

@app.after_request
def secure(r):
    r.headers['Cache-Control']='no-store';r.headers['X-Content-Type-Options']='nosniff';r.headers['X-Frame-Options']='DENY'
    if r.direct_passthrough:
        return r
    if r.mimetype=='text/html' and r.status_code==200:
        body=r.get_data(as_text=True)
        if '</head>' in body and 'id="fc-final"' not in body:
            body=body.replace('</head>',ESTILO_VISUAL+ESTILO_CARTERA+FC_CSS+'</head>',1)
            if 'Seleccione el cliente' in body:
                body=body.replace('</head>',FC_CLIENT_MOBILE_CSS+'</head>',1)
        if '</body>' in body and 'id="fc-layout"' not in body:
            body=body.replace('</body>',FC_JS+'</body>',1)
        if '</head>' in body and 'rel="manifest"' not in body:
            body=body.replace('</head>',FC_PWA_HEAD+'</head>',1)
        if '</body>' in body and 'id="fc-pwa-register"' not in body:
            body=body.replace('</body>',FC_PWA_JS+'</body>',1)
        r.set_data(body)
    return r

FC_INTRO_STYLE = """<style>
[hidden]{display:none!important}.fc-intro{position:fixed;inset:0;z-index:9999;background:linear-gradient(135deg,#0b1b33,#173c65);color:white;display:flex;align-items:center;justify-content:center;text-align:center;padding:24px;box-sizing:border-box}
.fc-intro-message{font-size:clamp(2rem,6vw,5rem);font-weight:700;letter-spacing:.12em;animation:fcFade 1.5s ease both}
.fc-intro-brand h1{font-size:clamp(2.3rem,6vw,5.2rem);margin:0 0 12px}.fc-intro-brand p{font-size:clamp(1rem,2vw,1.6rem)}
.fc-intro-logos{display:flex;align-items:center;justify-content:center;gap:clamp(20px,4vw,70px);flex-wrap:wrap;margin-top:35px}.fc-intro-logos img{width:clamp(240px,38vw,620px);max-width:46vw;max-height:40vh;object-fit:contain;animation:fcFade 1.4s ease both}
.fc-skip{position:absolute;right:24px;bottom:24px;background:#fff;color:#142b49;border:0;border-radius:9px;padding:13px 22px;cursor:pointer}
@keyframes fcFade{from{opacity:0;transform:translateY(16px)}to{opacity:1;transform:translateY(0)}}
.fc-portal-layout{display:grid;grid-template-columns:230px minmax(0,1fr);gap:24px;max-width:1300px;margin:0 auto}.fc-sidebar{background:#142b49;border-radius:16px;color:white;padding:24px;display:flex;flex-direction:column;gap:14px;min-height:380px}.fc-sidebar a{color:white;text-decoration:none;padding:12px;border-radius:8px;background:#ffffff16}.fc-sidebar-user{margin-top:auto;font-size:13px}.fc-portal-main{min-width:0}.fc-portal-main .grid{gap:22px}.fc-portal-main .card{min-height:155px}
@media(max-width:750px){.fc-portal-layout{grid-template-columns:1fr}.fc-sidebar{min-height:0}.fc-intro-logos{gap:15px}}
</style>"""

FC_PORTAL_STYLE = """<style>
body:has(.fc-new-shell){background:#eaf0f7!important;color:#21344e}.fc-new-shell{width:min(96vw,1380px);margin:18px auto 35px;border-radius:24px;overflow:hidden;box-shadow:0 20px 60px #15284430;background:#edf3fa;font-family:Arial,sans-serif}
.fc-new-header{height:120px;box-sizing:border-box;padding:20px 34px;background:linear-gradient(110deg,#1d2b43,#354967 75%,#2b3f61);display:flex;align-items:center;justify-content:space-between;gap:30px;color:#fff}
.fc-new-brand{display:flex;align-items:center;gap:18px;font-size:27px;font-weight:800;font-style:italic;letter-spacing:.04em;line-height:1}.fc-monogram{width:76px;height:76px;border:4px solid #6badd9;border-left-color:#e5f5ff;border-radius:50%;display:grid;place-items:center;font-size:29px;transform:rotate(-10deg)}.fc-header-logos{display:flex;align-items:center;justify-content:flex-end;gap:26px;min-width:0}.fc-header-logos img{width:min(20vw,230px);height:75px;object-fit:contain}
.fc-new-layout{display:grid;grid-template-columns:245px minmax(0,1fr);min-height:490px}.fc-new-side{background:linear-gradient(#344560,#24354e);color:#fff;display:flex;flex-direction:column;justify-content:space-between;padding:25px 16px}.fc-new-side nav{display:grid;gap:10px}.fc-new-side a{display:block;color:#e7efff;text-decoration:none;padding:14px 13px;border-radius:9px;font-size:15px}.fc-new-side a.active,.fc-new-side a:hover{background:#5576a7}.fc-new-user{border-top:1px solid #6c819c;padding-top:22px;display:flex;gap:12px;align-items:flex-start;font-size:12px;line-height:1.5;overflow-wrap:anywhere}.fc-user-icon{font-size:28px;color:#c4e1ff}
.fc-new-main{position:relative;min-width:0;padding:38px 36px 95px;text-align:center;overflow:hidden;background:linear-gradient(180deg,#f6f9fd,#e8f1fa)}.fc-new-main h1{font-size:32px;margin:0 0 9px;color:#293e58}.fc-new-welcome{margin:0 0 38px;font-size:15px;color:#5e7086}.fc-new-cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,270px),1fr));gap:25px;max-width:900px;margin:auto;position:relative;z-index:1}.fc-new-card{display:flex;align-items:center;gap:20px;text-align:left;min-height:165px;padding:26px 24px;box-sizing:border-box;border-radius:20px;color:white;background:linear-gradient(125deg,#496b9c,#30456f);box-shadow:0 10px 22px #213c672b}.fc-new-card:nth-child(2){background:linear-gradient(125deg,#547eb1,#52628b)}.fc-card-icon{width:65px;height:65px;border:2px solid #9cb8df;border-radius:50%;display:grid;place-items:center;font-size:35px;flex-shrink:0}.fc-new-card h2{color:white;font-size:19px;margin:0 0 10px}.fc-new-card p{font-size:13px;line-height:1.4;color:#e2eaf5;margin:0 0 15px}.fc-new-card a{display:inline-block;background:#fff;color:#2b4773;border-radius:8px;text-decoration:none;padding:9px 30px;font-weight:700;font-size:13px}
.fc-new-actions{display:flex;align-items:center;justify-content:center;gap:20px;margin-top:35px;position:relative;z-index:1}.fc-new-actions form{margin:0}.fc-new-actions a,.fc-new-actions button{display:inline-block;box-sizing:border-box;background:white;color:#2f4b71;border:1px solid #dce5f2;padding:12px 20px;border-radius:9px;text-decoration:none;font-size:14px;cursor:pointer}.fc-waves{position:absolute;left:-5%;right:-5%;bottom:-45px;height:145px;background:radial-gradient(ellipse at 15% 100%,#82b1d4 0 35%,transparent 36%),radial-gradient(ellipse at 65% 110%,#5079b1 0 39%,transparent 40%),radial-gradient(ellipse at 98% 100%,#9ac4dd 0 40%,transparent 41%);opacity:.48;pointer-events:none}
@media(max-width:780px){.fc-new-header{height:auto;flex-direction:column;align-items:flex-start}.fc-header-logos{width:100%;justify-content:space-around}.fc-header-logos img{width:42%;height:65px}.fc-new-layout{grid-template-columns:1fr}.fc-new-side{gap:18px}.fc-new-side nav{grid-template-columns:repeat(auto-fit,minmax(150px,1fr))}.fc-new-main{padding:30px 18px 90px}.fc-new-card{min-height:145px}.fc-new-actions{flex-wrap:wrap}}
</style>"""

FC_LOGO_LAYOUT_STYLE = """<style id="fc-logo-layout-v6">
/* Logos de bienvenida: tarjetas mas cuadradas, grandes y juntas. */
.fc-intro-logos{width:min(94vw,1050px)!important;max-width:1050px!important;gap:clamp(4px,1vw,14px)!important;margin:12px auto 0!important;grid-template-columns:repeat(2,minmax(0,1fr))!important}
.fc-intro-logos img{width:100%!important;height:min(49vh,480px)!important;max-height:49vh!important;object-fit:contain!important}
@media(max-width:700px){.fc-intro-logos{gap:6px!important}.fc-intro-logos img{height:min(31vh,270px)!important;max-height:31vh!important}}

.fc-intro-message span{display:block}.fc-intro-message .fc-intro-a{font-size:.7em;margin-top:15px}.fc-intro-stage{overflow:visible!important}.fc-intro-logos{grid-template-columns:repeat(2,minmax(0,1fr))!important}
/* Welcome: logos in one horizontal row, revealed sequentially by existing timers */
.fc-intro{width:100vw!important;height:100dvh!important;overflow:hidden!important;box-sizing:border-box!important}
.fc-intro-stage{width:min(96vw,1300px)!important;max-height:95dvh!important;display:flex!important;align-items:center!important;justify-content:center!important}
.fc-intro-brand{width:100%!important;max-height:90dvh!important;box-sizing:border-box!important}
.fc-intro-brand h1{font-size:clamp(28px,4.5vw,68px)!important;line-height:1.1!important;margin:0 0 12px!important}
.fc-intro-brand p{font-size:clamp(15px,2vw,25px)!important;margin:0 0 20px!important}
.fc-intro-logos{display:grid!important;grid-template-columns:repeat(2,minmax(0,1fr))!important;align-items:center!important;justify-items:center!important;gap:clamp(12px,3vw,50px)!important;width:100%!important;max-width:1200px!important;margin:clamp(14px,3vh,35px) auto 0!important;flex-wrap:nowrap!important}
.fc-intro-logos img{display:block;box-sizing:border-box;width:100%!important;max-width:100%!important;height:min(38vh,380px)!important;max-height:38vh!important;object-fit:contain!important;min-width:0!important}
.fc-intro-logos img[hidden]{display:block!important;visibility:hidden!important}.fc-intro-brand[hidden],.fc-intro-message[hidden]{display:none!important}
/* Corporate header: large logos without pushing them off-screen */
.fc-new-header{min-height:clamp(165px,20vh,245px)!important;height:auto!important;display:grid!important;grid-template-columns:minmax(200px,1fr) minmax(0,1.65fr)!important;gap:clamp(16px,3vw,45px)!important}
.fc-header-logos{display:grid!important;grid-template-columns:repeat(2,minmax(0,1fr))!important;gap:clamp(12px,2vw,32px)!important;width:100%!important;align-items:center!important;justify-items:center!important}
.fc-header-logos img{width:100%!important;max-width:340px!important;height:clamp(130px,16vh,210px)!important;max-height:none!important;object-fit:contain!important}
@media(max-width:700px){.fc-new-header{grid-template-columns:1fr!important;padding:18px!important}.fc-header-logos img{height:clamp(95px,15vh,150px)!important}.fc-intro-logos{gap:8px!important}.fc-intro-logos img{height:min(29vh,220px)!important}.fc-intro-brand h1{font-size:clamp(26px,7vw,42px)!important}}

.fc-intro-logos{width:min(96vw,1100px)!important;max-width:1100px!important;gap:clamp(4px,.9vw,12px)!important;margin:10px auto 0!important}
.fc-intro-logos img{height:min(50vh,490px)!important;max-height:50vh!important;object-fit:contain!important}
@media(max-width:700px){.fc-intro-logos{gap:5px!important}.fc-intro-logos img{height:min(32vh,270px)!important;max-height:32vh!important}}
</style>"""

FC_SIMPLE_PORTAL_STYLE = """<style id="fc-simple-portal-style">
body:has(.fc-simple-portal){background:#eef3f9!important}
body:has(.fc-simple-portal)>main{width:calc(100% - clamp(16px,4vw,70px))!important;max-width:none!important;padding:0!important}
.fc-simple-portal{max-width:1450px;margin:15px auto 35px;background:#f8fbff;border-radius:22px;overflow:hidden;box-shadow:0 15px 40px #1a304b1a;text-align:center}
.fc-simple-brand{background:linear-gradient(110deg,#1a2e4b,#354f76);color:white;display:flex;align-items:center;justify-content:center;gap:22px;padding:20px;font-size:clamp(22px,3vw,34px)}
.fc-simple-fc{width:62px;height:62px;border:3px solid #a4d2f0;border-radius:50%;display:grid;place-items:center;font-weight:800;font-style:italic}
.fc-simple-logos{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:clamp(16px,3vw,45px);padding:clamp(20px,3vw,42px);max-width:1150px;margin:auto}
.fc-simple-logos>div{min-width:0;background:#fff;border:1px solid #dbe5f0;border-radius:16px;padding:20px;display:flex;flex-direction:column;align-items:center;gap:14px}
.fc-simple-logos img{display:block;width:100%;height:clamp(150px,24vh,280px);object-fit:contain}
.fc-simple-logos strong{font-size:clamp(16px,1.6vw,22px);color:#34475f}
.fc-simple-portal h1{font-size:clamp(27px,3vw,39px)!important;margin:0 0 8px!important}.fc-simple-welcome{margin:0 0 28px;color:#566a83}
.fc-simple-cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,310px),1fr));gap:22px;max-width:1150px;margin:0 auto 28px;padding:0 22px}
.fc-simple-card{border-radius:17px;background:linear-gradient(125deg,#426999,#354a76);color:white;padding:27px;min-height:190px;box-sizing:border-box}.fc-simple-card:nth-child(2){background:linear-gradient(125deg,#537cac,#505f89)}
.fc-simple-icon{font-size:36px}.fc-simple-card h2{color:#fff!important;margin:12px 0!important}.fc-simple-card p{color:#e5ecf7;line-height:1.5}.fc-simple-card a{display:inline-block;background:#fff;color:#29466f;text-decoration:none;border-radius:9px;padding:12px 28px;font-weight:700}
.fc-simple-actions{display:flex;justify-content:center;align-items:center;gap:18px;flex-wrap:wrap}.fc-simple-actions form{margin:0}.fc-simple-actions a,.fc-simple-actions button{display:inline-block;background:#fff!important;color:#304c70!important;border:1px solid #b7c9dd;border-radius:9px;text-decoration:none;padding:12px 22px!important;min-height:44px}
.fc-simple-user{font-size:13px;color:#6a7b91;margin:22px 0 35px}
@media(max-width:650px){.fc-simple-brand{flex-direction:column}.fc-simple-logos{gap:10px;padding:12px}.fc-simple-logos>div{padding:8px}.fc-simple-logos img{height:clamp(100px,18vh,180px)}.fc-simple-logos strong{font-size:13px}.fc-simple-cards{padding:0 12px}}

/* Portal compacto de escritorio: conserva el diseno y evita scroll vertical. */
@media (min-width: 751px) and (max-height: 1050px) {
 body:has(.fc-simple-portal)>header{display:none!important}
 body:has(.fc-simple-portal)>main{margin:6px auto!important;padding:0!important}
 .fc-simple-portal{margin:4px auto 8px!important;border-radius:16px!important}
 .fc-simple-brand{padding:10px 16px!important;gap:12px!important;font-size:clamp(19px,2vw,28px)!important}
 .fc-simple-fc{width:42px!important;height:42px!important}
 .fc-simple-logos{padding:10px 18px 5px!important;gap:16px!important;max-width:1050px!important}
 .fc-simple-logos>div{padding:7px 12px!important;gap:3px!important;border-radius:12px!important}
 .fc-simple-logos img{height:clamp(85px,16vh,155px)!important}
 .fc-simple-logos strong{font-size:clamp(13px,1.2vw,17px)!important}
 .fc-simple-portal h1{font-size:clamp(23px,2.4vw,32px)!important;margin:4px 0!important}
 .fc-simple-welcome{margin:0 0 10px!important;font-size:13px!important}
 .fc-simple-cards{gap:12px!important;margin-bottom:10px!important;padding:0 18px!important}
 .fc-simple-card{min-height:120px!important;padding:12px 18px!important;border-radius:13px!important}
 .fc-simple-icon{font-size:25px!important}
 .fc-simple-card h2{font-size:18px!important;margin:3px 0!important}
 .fc-simple-card p{font-size:13px!important;margin:4px 0 9px!important}
 .fc-simple-card a{padding:8px 20px!important}
 .fc-simple-actions{gap:10px!important}
 .fc-simple-actions a,.fc-simple-actions button{padding:8px 15px!important;min-height:38px!important}
 .fc-simple-user{margin:7px 0 10px!important;font-size:12px!important}
}
</style>"""

@app.route('/')
def home():
    session.clear()
    return redirect(url_for('bienvenida'))

@app.route('/login',methods=['GET','POST'])
def login():
    msg=''
    if request.method=='POST':
        verify()
        code=request.form.get('codigo','').strip().upper()[:24];password=request.form.get('clave','')[:256]
        u=user(code);now=int(time.time())
        if u and u['activo'] and u['bloqueo_hasta']<=now and check_password_hash(u['clave_hash'],password):
            with db() as c:c.execute('UPDATE usuarios SET fallos=0,bloqueo_hasta=0 WHERE codigo=?',(code,))
            session.clear();session.permanent=True;session['codigo']=code;session['version']=u['version']
            return redirect(url_for('change' if u['cambio_obligatorio'] else 'portal'))
        if u and u['activo'] and u['bloqueo_hasta']<=now:
            fails=u['fallos']+1
            with db() as c:c.execute('UPDATE usuarios SET fallos=?,bloqueo_hasta=? WHERE codigo=?',(0 if fails>=5 else fails,now+900 if fails>=5 else 0,code))
        msg='<p class="warn">Acceso incorrecto o bloqueado temporalmente.</p>'
    elif current():return redirect(url_for('portal'))
    return page('Acceso',card('<h1>Acceso corporativo</h1>'+msg+'<form method="post">'+token()+'<label>Código<input name="codigo" required autocomplete="username"></label><label>Contraseña<input type="password" name="clave" required autocomplete="current-password"></label><button>Entrar</button></form>'))

@app.route('/cambiar-clave',methods=['GET','POST'])
@guard
def change():
    u=current();msg=''
    if request.method=='POST':
        verify();old=request.form.get('actual','');new=request.form.get('nueva','');repeat=request.form.get('repetir','')
        if not check_password_hash(u['clave_hash'],old):msg='La clave actual es incorrecta.'
        elif len(new)<8 or len(new)>128 or not any(c.isalpha() for c in new) or not any(c.isdigit() for c in new):msg='La clave debe tener al menos 8 caracteres, letras y números.'
        elif new!=repeat or new==old:msg='Las claves no coinciden o no cambió la anterior.'
        else:
            with db() as c:c.execute('UPDATE usuarios SET clave_hash=?,cambio_obligatorio=0,version=version+1 WHERE codigo=?',(generate_password_hash(new),u['codigo']))
            refreshed=user(u['codigo']);session['version']=refreshed['version'];session.pop('csrf',None)
            return redirect(url_for('portal'))
    return page('Cambiar contraseña',card('<h1>Cambiar contraseña</h1>'+('<p class="warn">'+escape(msg)+'</p>' if msg else '')+'<form method="post">'+token()+'<label>Clave actual<input type="password" name="actual" required></label><label>Nueva clave<input type="password" name="nueva" required></label><label>Repetir nueva clave<input type="password" name="repetir" required></label><button>Guardar y continuar</button></form>'))

@app.route('/bienvenida')
def bienvenida():
    session.clear()
    # Solo cambia la presentacion inicial; portal, usuarios y motores intactos.
    estilo = """<style id="fc-intro-final-15s">
    .fc-intro-brand p{font-size:clamp(23px,3.2vw,44px)!important;font-weight:700!important;line-height:1.25!important;margin:14px auto 16px!important;max-width:1050px}
    .fc-intro-stage{width:min(99vw,1550px)!important}
    .fc-intro-logos{width:100%!important;max-width:1500px!important;gap:clamp(8px,1.5vw,22px)!important;margin:12px auto 0!important}
    .fc-intro-logos img{height:min(48vh,470px)!important;max-height:48vh!important;width:100%!important;object-fit:contain!important}
    @media(max-width:700px){.fc-intro-brand p{font-size:clamp(19px,4.6vw,30px)!important}.fc-intro-logos img{height:min(32vh,270px)!important;max-height:32vh!important}}
    </style>"""
    content = """<div class="fc-intro" id="fc-intro" role="region" aria-label="Presentacion Fabrilar Connect">
      <div class="fc-intro-stage">
        <div class="fc-intro-message" id="fc-intro-message"><span>BIENVENIDOS</span><span class="fc-intro-a">A</span></div>
        <div class="fc-intro-brand" id="fc-intro-brand" hidden>
          <h1>FABRILAR CONNECT</h1>
          <p id="fc-intro-subtitle" hidden>Sistema de Inteligencia Artificial Empresarial</p>
          <div class="fc-intro-logos"><img id="fc-logo-com" alt="Comercializadora Fabrilar" hidden><img id="fc-logo-fab" alt="Fabrilar" hidden></div>
        </div>
      </div>
      <button type="button" id="fc-skip" class="fc-skip">Omitir presentación</button>
    </div>"""
    content += """<script>(function(){
      const msg=document.getElementById('fc-intro-message');
      const brand=document.getElementById('fc-intro-brand');
      const subtitle=document.getElementById('fc-intro-subtitle');
      const com=document.getElementById('fc-logo-com');
      const fab=document.getElementById('fc-logo-fab');
      com.src=""" + repr(FC_LOGOS['comercializadora']) + ";fab.src=" + repr(FC_LOGOS['fabrilar']) + """;
      const go=()=>location.replace('/login');
      document.getElementById('fc-skip').addEventListener('click',go);
      setTimeout(()=>{msg.hidden=true;brand.hidden=false},3000);
      setTimeout(()=>{subtitle.hidden=false},6000);
      setTimeout(()=>{com.hidden=false},9000);
      setTimeout(()=>{fab.hidden=false},12000);
      setTimeout(go,15000);
    })();</script>"""
    # Ajuste final de escala y proximidad, conservando las imagenes originales.
    logos_grandes = """<style id="fc-intro-logos-ampliados">
    .fc-intro .fc-intro-logos{display:flex!important;justify-content:center!important;
      align-items:center!important;gap:0!important;width:min(98vw,1400px)!important;
      max-width:1400px!important;margin:0 auto!important;padding:0!important}
    .fc-intro .fc-intro-logos img{display:block;flex:0 1 49%!important;
      width:49%!important;max-width:49%!important;height:min(55vh,520px)!important;
      max-height:55vh!important;object-fit:contain!important;margin:0!important;
      padding:0!important;transform:scale(1.12)}
    @media(max-width:650px){.fc-intro .fc-intro-logos{width:100vw!important}
      .fc-intro .fc-intro-logos img{height:min(40vh,320px)!important;max-height:40vh!important}}
    </style>"""
    return page('Bienvenidos',FC_INTRO_STYLE+FC_LOGO_LAYOUT_STYLE+estilo+logos_grandes+content)

@app.route('/portal')
@guard
def portal():
    u=current()
    gerencial=u['rol'] in ('ADMINISTRACION','CONSULTA_TOTAL')
    header='<div class="fc-simple-brand"><span class="fc-simple-fc">FC</span><strong>FABRILAR CONNECT</strong></div>'
    logos='<div class="fc-simple-logos" aria-label="Empresas del grupo"><div><img alt="Comercializadora Fabrilar" src="'+FC_LOGOS['comercializadora']+'"><strong>COMERCIALIZADORA FABRILAR</strong></div><div><img alt="Fabrilar" src="'+FC_LOGOS['fabrilar']+'"><strong>FABRILAR</strong></div></div>'
    cards='<div class="fc-simple-cards"><article class="fc-simple-card"><span class="fc-simple-icon">▤</span><h2>Módulo Operativo</h2><p>Inventarios, Clientes, Vendedores, Cobranza y Recaudos</p><a href="/operativo">Abrir módulo →</a></article>'
    if gerencial:
        cards+='<article class="fc-simple-card"><span class="fc-simple-icon">▥</span><h2>Módulo Gerencial</h2><p>Administración de usuarios y análisis gerenciales</p><a href="/gerencial">Abrir módulo →</a></article>'
    cards+='</div>'
    actions='<div class="fc-simple-actions"><a href="/cambiar-clave">Cambiar contraseña</a><form method="post" action="/salir">'+token()+'<button type="submit">Salir</button></form></div>'
    content='<section class="fc-simple-portal">'+header+logos+'<h1>Portal Corporativo</h1><p class="fc-simple-welcome">Bienvenido, '+escape(u['nombre'])+'</p>'+cards+actions+'<p class="fc-simple-user">Usuario: '+escape(u['codigo'])+' · '+escape(u['rol'])+'</p></section>'
    return page('Portal Corporativo',FC_SIMPLE_PORTAL_STYLE+content)

@app.route('/operativo')
@guard
def operativo():
    links=''.join(card('<h2>'+name+'</h2><a class="btn" href="/consulta/'+slug+'">Abrir consulta</a>') for slug,name in [('inventarios','Inventarios'),('clientes','Clientes'),('vendedores','Vendedores'),('cobranza','Cobranza'),('recaudos','Recaudos')])
    return page('Operativo','<h1>Módulo Operativo</h1><div class="grid">'+links+'</div><p class="fc-centered-back"><a class="btn" href="/portal">Volver</a></p>')

def buscador_clientes_seguro(u):
    from cartera.cliente import leer_clientes, normalizar
    from cartera.vendedor import leer_vendedores
    from decimal import Decimal
    legacy=importlib.import_module('webnuevo')
    empresas=('comercializadora','fabrilar')
    consulta=request.form.get('cliente','').strip()[:120] if request.method=='POST' else ''
    seleccion=request.form.get('seleccion','').strip() if request.method=='POST' else ''
    salida=''
    if request.method=='POST':
        verify()
        try:
            registros={e:leer_clientes(e) for e in empresas}
            autorizados={}
            for e in empresas:
                if u['rol']=='VENDEDOR':
                    vendedores=leer_vendedores(e)
                    codigos=codigos_almacen(e) if es_almacen(u) else {u['codigo']}
                    autorizados[e]=set().union(*(vendedores[c]['clientes'] for c in codigos if c in vendedores))
                else:
                    autorizados[e]=None
            def permitido(e,c):
                return autorizados[e] is None or c['codigo'] in autorizados[e]
            if seleccion:
                if not seleccion.isdigit():abort(400)
                matches=[(e,c) for e in empresas for c in registros[e] if c['nit']==seleccion and permitido(e,c)]
                if not matches:
                    salida=legacy.mensaje('CLIENTE NO AUTORIZADO O NO ENCONTRADO')
                elif len({(e,c['codigo']) for e,c in matches})!=len(matches):
                    salida=legacy.mensaje('IDENTIFICACION AMBIGUA. REQUIERE VALIDACION.')
                else:
                    salida=''.join(legacy.ficha_cliente(e,next((c for ee,c in matches if ee==e),None)) for e in empresas)
                    # Estado de cuenta: solo opciones autorizadas y validadas.
                    validas=[(e,c) for e,c in matches if not c['errores'] and c['bandas'] is not None
                             and c['total'] is not None and c['nit']]
                    if validas:
                        salida+='<section class="card"><h2>GENERAR ESTADO DE CUENTA</h2>'
                        for etiqueta,opcion in [('Comercializadora','comercializadora'),('Fabrilar','fabrilar'),('Grupo Fabrilar','grupo')]:
                            elegidas=validas if opcion=='grupo' else [(e,c) for e,c in validas if e==opcion]
                            if not elegidas or (opcion=='grupo' and (len(elegidas)!=2 or len({e for e,c in elegidas})!=2)):
                                continue
                            for formato,texto in [('pantalla','VER EN PANTALLA'),('pdf','DESCARGAR PDF')]:
                                salida+=('<form method="post" action="/estado-cuenta" style="display:inline-block;margin:5px">'
                                         +token()+'<input type="hidden" name="nit" value="'+escape(seleccion,quote=True)+'">'
                                         +'<input type="hidden" name="empresa" value="'+opcion+'">'
                                         +'<input type="hidden" name="formato" value="'+formato+'">'
                                         +'<button type="submit">'+etiqueta+' · '+texto+'</button></form>')
                        salida+='</section>'

                    if len(matches)==2 and len({e for e,c in matches})==2 and all(not c['errores'] and c['bandas'] is not None for e,c in matches):
                        bandas=[sum((c['bandas'][i] for e,c in matches),Decimal('0')) for i in range(6)]
                        salida+='<h2>CONSOLIDADO</h2>'+legacy.consolidado(bandas)
                    else:
                        salida+='<p>Consolidado no disponible para las empresas autorizadas.</p>'
            elif consulta:
                clave=normalizar(consulta)
                digitos=''.join(ch for ch in consulta if ch.isdigit())
                matches=[(e,c) for e in empresas for c in registros[e] if permitido(e,c) and
                         (clave in normalizar(c['nombre']) or clave in normalizar(c['codigo']) or
                          (digitos and digitos in c['nit']))]
                if not matches:
                    salida=legacy.mensaje('CLIENTE NO AUTORIZADO O NO ENCONTRADO')
                else:
                    salida='<h2>Seleccione el cliente</h2><div style="overflow-x:auto"><table class="tabla-cartera"><thead><tr><th>Razón social</th><th>Código</th><th>NIT</th><th>Empresa</th><th>Acción</th></tr></thead><tbody>'
                    for e,c in sorted(matches,key=lambda x:(normalizar(x[1]['nombre']),x[0],x[1]['codigo'])):
                        nit=c['nit']
                        accion=('<form method="post">'+token()+'<input type="hidden" name="seleccion" value="'+escape(nit,quote=True)+'"><button>Consultar</button></form>') if nit else 'Sin NIT verificable'
                        salida+='<tr><td>'+escape(c['nombre'])+'</td><td>'+escape(c['codigo'])+'</td><td>'+escape(nit)+'</td><td>'+escape(e.upper())+'</td><td>'+accion+'</td></tr>'
                    salida+='</tbody></table></div>'
        except Exception:
            app.logger.exception('Error en buscador de clientes')
            salida=legacy.mensaje('No se pudo completar la consulta.')
    form='<h1>CLIENTES</h1><p>Buscar por razón social, nombre, código o NIT completo o parcial.</p><form method="post">'+token()+'<input name="cliente" required value="'+escape(consulta,quote=True)+'" placeholder="Nombre, razón social, código o NIT"><button>Buscar</button></form>'
    return legacy.pagina('Clientes',form+salida+'<p><a class="volver" href="/operativo">VOLVER AL MÓDULO OPERATIVO</a></p>')


@app.post('/estado-cuenta')
@guard
def estado_cuenta_autorizado():
    """Nunca acepta facturas o importes enviados por el navegador."""
    verify()
    u=current()
    nit=request.form.get('nit','').strip()
    empresa=request.form.get('empresa','')
    formato=request.form.get('formato','')
    if not nit.isdigit() or len(nit)>20 or empresa not in ('comercializadora','fabrilar','grupo') or formato not in ('pantalla','pdf'):
        abort(400)
    from cartera.cliente import leer_clientes
    from cartera.vendedor import leer_vendedores
    from decimal import Decimal
    from flask import Response
    from estado_cuenta import pantalla, pdf
    elegidas=('comercializadora','fabrilar') if empresa=='grupo' else (empresa,)
    datos=[]
    for emp in elegidas:
        coincidencias=[c for c in leer_clientes(emp) if c['nit']==nit]
        if len(coincidencias)!=1:
            abort(404)
        c=coincidencias[0]
        if u['rol']=='VENDEDOR':
            # Equivalencia individual confirmada: Harold CA4 / CA10.
            codigo=u['codigo'].upper()
            if codigo in ('CA4','CA10'):
                codigo='CA4' if emp=='comercializadora' else 'CA10'
            codigos=codigos_almacen(emp) if es_almacen(u) else {codigo}
            vendedores=leer_vendedores(emp)
            permitidos=set().union(*(vendedores[x]['clientes'] for x in codigos if x in vendedores))
            if c['codigo'] not in permitidos:
                abort(403)
        elif u['rol'] not in ('ADMINISTRACION','CONSULTA_TOTAL'):
            abort(403)
        if c['errores'] or c['bandas'] is None or c['total'] is None:
            abort(422)
        facturas=[]
        for f in c['facturas']:
            if len(f['bandas'])!=6 or f['dias']<0:
                abort(422)
            saldo=sum(f['bandas'],Decimal('0'))
            facturas.append({'numero':f['numero'],'emision':f['emision'],'dias':f['dias'],'saldo':saldo})
        if sum((f['saldo'] for f in facturas),Decimal('0'))!=c['total']:
            abort(422)
        datos.append({'nombre':emp.upper(),'corte':c['corte'],'facturas':facturas,'cliente':c['nombre']})
    # Un mismo NIT verificado en cada empresa; no combinar por nombre o codigo.
    documento={'cliente':datos[0]['cliente'],'nit':nit,'empresas':datos}
    if formato=='pdf':
        response=Response(pdf(documento),mimetype='application/pdf')
        response.headers['Content-Disposition']='attachment; filename="estado_cuenta.pdf"'
        return response
    return Response(pantalla(documento),mimetype='text/html')

@app.route('/consulta/<modulo>',methods=['GET','POST'])
@guard
def consulta(modulo):
    if modulo not in ('inventarios','clientes','vendedores','cobranza','recaudos'):abort(404)
    u=current()
    if modulo=='clientes':return buscador_clientes_seguro(u)
    if request.method=='POST':verify()
    # IMPORTANTE: equivalencia Oscar/Dilma y codigos D&D por empresa pendientes de confirmar.
    # Consulta de cartera del vendedor: código fijado por la sesión, sin búsqueda libre.
    if u['rol']=='VENDEDOR' and modulo=='vendedores':
        try:
            legacy=importlib.import_module('webnuevo')
            contenido=legacy.resultado_vendedores(u['codigo'])
            return legacy.pagina('Mi cartera', '<h1>MI CARTERA</h1><p>Vendedor: '+escape(u['nombre'])+'</p>'+contenido+'<p><a class="volver" href="/operativo">VOLVER AL MÓDULO OPERATIVO</a></p>')
        except Exception:
            app.logger.exception('Error en cartera del vendedor')
            return page('Error',card('No se ha podido consultar la cartera.')),503
    # Vendedores/Cobranza usan DI02; si D&D usa otro codigo para ALMACEN, validar equivalencia antes de ampliar.
    # Cobranza del vendedor autenticado: nunca aceptar un código enviado por formulario.
    if u['rol']=='VENDEDOR' and modulo=='cobranza':
        try:
            legacy=importlib.import_module('webnuevo')
            contenido=legacy.resultado_cobranza(u['codigo'])
            return legacy.pagina('Mi cobranza', '<h1>MI COBRANZA</h1><p>Vendedor: '+escape(u['nombre'])+'</p>'+contenido+'<p><a class="volver" href="/operativo">VOLVER AL MÓDULO OPERATIVO</a></p>')
        except Exception:
            app.logger.exception('Error en cobranza del vendedor')
            return page('Error',card('No se ha podido consultar Cobranza.')),503
    if u['rol']=='VENDEDOR' and modulo=='inventarios':
        try:
            legacy=importlib.import_module('webnuevo')
            result=legacy.inventarios()
            if isinstance(result,str):
                import re
                result=result.replace('href="/"','href="/operativo"')
                result=re.sub(r'(<form\b[^>]*method=["\']post["\'][^>]*>)',lambda m:m.group(1)+token(),result,flags=re.I)
            return result
        except Exception:
            app.logger.exception('Inventarios vendedor')
            return page('Error',card('Inventarios no disponible.')),503
    if u['rol']=='VENDEDOR' and modulo=='clientes':
        from cartera.vendedor import leer_vendedores
        from cartera.cliente import leer_clientes
        legacy=importlib.import_module('webnuevo')
        codigo=u['codigo'];salida='';consulta=''
        if request.method=='POST':
            verify()
            consulta=request.form.get('cliente','').strip()[:120]
            if consulta:
                try:
                    autorizados={}
                    for empresa in ('comercializadora','fabrilar'):
                        vendedores=leer_vendedores(empresa)
                        codigos=codigos_almacen(empresa) if es_almacen(u) else {codigo}
                        autorizados[empresa]=set().union(*(vendedores[c]['clientes'] for c in codigos if c in vendedores))
                    datos,avisos,error=legacy.buscar_cliente_ambas(consulta)
                    if error:
                        salida=legacy.mensaje(error)
                    elif any(cliente['codigo'] not in autorizados[empresa] for empresa,cliente in datos.items()):
                        salida=legacy.mensaje('CLIENTE NO AUTORIZADO')
                    else:
                        salida=legacy.resultado_clientes(consulta)
                except Exception:
                    app.logger.exception('Clientes vendedor')
                    salida=legacy.mensaje('No se pudo validar la autorización del cliente.')
        form='<h1>MIS CLIENTES</h1><form method="post">'+token()+'<input name="cliente" required placeholder="Código, nombre o NIT" value="'+escape(consulta,quote=True)+'"><button>Consultar</button></form>'
        return legacy.pagina('Mis clientes',form+salida+'<p><a class="volver" href="/operativo">VOLVER AL MÓDULO OPERATIVO</a></p>')
    if u['rol']=='VENDEDOR' and modulo=='recaudos':
        try:
            from recaudos import recaudos as motor
            resultados,totales,anio=motor.calcular_datos()
            html=motor.ESTILOS_RECAUDOS+'<section class="recaudos-corregidos"><h2>MIS RECAUDOS '+str(anio)+'</h2>'
            codigo=u['codigo']
            grupo={'presupuesto':0,'anterior':0,'corriente':0}
            for empresa,nombre in motor.EMPRESAS.items():
                registros=[r for r in resultados[empresa]
                           if not r['sin_presupuesto'] and (r['codigo']==codigo or
                           (es_almacen(u) and any(t in motor.normalizar(r['nombre']).split() for t in ('DILMA','ALMACEN'))))]
                # No asignar importes por semejanza de nombres: si falta el código, no mostrar datos ajenos.
                html+='<h3>'+escape(nombre)+'</h3>'+motor.encabezado_tabla()
                for r in registros:
                    html+=motor.fila_html(r['nombre'],r['presupuesto'],r['anterior'],r['corriente'])
                    for clave in grupo:
                        grupo[clave]+=r[clave]
                html+='</tbody></table></div>'
                if not registros:html+='<p>Sin datos asociados de forma verificable a su código.</p>'
            html+='<h3>CONSOLIDADO DEL GRUPO - MIS RECAUDOS</h3>'+motor.encabezado_tabla()
            html+=motor.fila_html('TOTAL AMBAS EMPRESAS',grupo['presupuesto'],grupo['anterior'],grupo['corriente'],es_total=True)
            html+='</tbody></table></div></section>'
            legacy=importlib.import_module('webnuevo')
            return legacy.pagina('Mis recaudos',html+'<p><a class="volver" href="/operativo">VOLVER AL MÓDULO OPERATIVO</a></p>')
        except Exception:
            app.logger.exception('Recaudos vendedor')
            return page('Error',card('No se pudo validar Recaudos.')),503
    # Los demás motores aún permiten búsquedas libres: mantenerlos cerrados a vendedores.
    if u['rol']=='VENDEDOR':
        return page('Pendiente de filtro',card('<h1>Consulta protegida</h1><p>Esta consulta se habilitará cuando el motor limite los resultados a los datos autorizados de su cuenta.</p><a class="btn" href="/operativo">Volver</a>')),403
    try:
        legacy=importlib.import_module('webnuevo')
        handler=getattr(legacy,modulo)
    except (ImportError,AttributeError):
        app.logger.exception('Motor no disponible')
        return page('Motor no disponible',card('No se ha podido cargar el motor original.')),503
    # El acceso se realiza bajo el único servidor autenticado; webnuevo.py NO debe ejecutarse aparte.
    # Ejecutar el motor en la solicitud autenticada actual; evita separar la sesión CSRF.
    resultado=handler()
    # Adaptar enlaces del menú antiguo al portal autenticado y proteger POST heredados.
    if isinstance(resultado,str):
        import re
        resultado=re.sub(r'(<form\b[^>]*method=["\']post["\'][^>]*>)',lambda m:m.group(1)+token(),resultado,flags=re.I)
        rutas={'/':'/operativo','/cartera':'/operativo',
               '/inventarios':'/consulta/inventarios','/clientes':'/consulta/clientes',
               '/vendedores':'/consulta/vendedores','/cobranza':'/consulta/cobranza',
               '/recaudos':'/consulta/recaudos'}
        def ajustar(m):
            return m.group(1)+rutas.get(m.group(2),m.group(2))+m.group(3)
        resultado=re.sub(r'(href=["\'])(/|/cartera|/inventarios|/clientes|/vendedores|/cobranza|/recaudos)(["\'])',ajustar,resultado)
    if isinstance(resultado,str):resultado=resultado.replace('</head>',ESTILO_VISUAL+ESTILO_CARTERA+'</head>',1)
    return resultado

@app.route('/gerencial')
@guard
def gerencial():
    if current()['rol'] not in ('ADMINISTRACION','CONSULTA_TOTAL'):
        return page('Restringido',card('<h1>Acceso no autorizado</h1><a class="btn" href="/portal">Volver</a>')),403
    return page('Gerencial','<h1>Módulo Gerencial</h1><div class="grid">' + (card('<h2>Administrador de usuarios</h2><p>Crear usuarios, activar o desactivar cuentas y restablecer contraseñas.</p><a class="btn" href="/administrar">Abrir módulo</a>') if current()['rol']=='ADMINISTRACION' else '') + card('<h2>Dashboards</h2><p>Inventarios, Ventas, Cartera y Recaudos.</p><a class="btn" href="/gerencial/dashboards">Abrir dashboards</a>') + card('<h2>Análisis de Ventas</h2><p>Consultas por periodo, proveedor, referencia, color y vendedor.</p><a class="btn" href="/gerencial/ventas">Abrir análisis</a>') + '</div><p><a class="btn" href="/portal">Volver al Portal Corporativo</a></p>')

#  Navegacion gerencial. Los dashboards se sirven solo tras validar la sesion.
@app.route('/gerencial/dashboards')
@guard
def dashboards_menu():
    if current()['rol'] not in ('ADMINISTRACION','CONSULTA_TOTAL'): abort(403)
    opciones=[('inventarios','Inventarios','Existencias y distribucion porcentual'),
              ('ventas','Ventas','Analisis comercial desde 2026'),
              ('cartera','Cartera','Saldos y antiguedad'),
              ('recaudos','Recaudos','Presupuesto y cumplimiento')]
    contenido='<h1>Dashboards Gerenciales</h1><div class="grid">'
    for slug,nombre,detalle in opciones:
        contenido+=card('<h2>'+nombre+'</h2><p>'+detalle+'</p><a class="btn" href="/gerencial/dashboards/'+slug+'">Abrir dashboard</a>')
    contenido+='</div><p class="fc-centered-back"><a class="btn" href="/gerencial">Volver al Modulo Gerencial</a></p>'
    return page('Dashboards',contenido)

@app.route('/gerencial/dashboards/<nombre>')
@guard
def dashboard_integrado(nombre):
    if current()['rol'] not in ('ADMINISTRACION','CONSULTA_TOTAL'): abort(403)
    if nombre == 'ventas':
        contenido = ('<h1>Dashboard de Ventas</h1><div class="grid">'
                     + card('<h2>Mes actual</h2><p>Dashboard mensual aprobado, por empresa, vendedor y proveedor.</p><a class="btn" href="/gerencial/dashboards/ventas_mes">Abrir Mes actual</a>')
                     + card('<h2>Año acumulado</h2><p>Comparativo de 2024, 2025 y 2026, metros, pesos y punto de equilibrio.</p><a class="btn" href="/gerencial/dashboards/ventas_anual">Abrir Año acumulado</a>')
                     + '</div><p><a class="btn" href="/gerencial/dashboards">Volver a Dashboards</a></p>')
        return page('Ventas', contenido)
    if nombre not in ('inventarios','ventas_mes','ventas_anual','cartera','recaudos'): abort(404)
    try:
        import importlib.util
        modulo_nombre = 'ventas' if nombre == 'ventas_mes' else nombre
        ruta=BASE/'dashboards'/('dashboard_'+modulo_nombre+'.py')
        if not ruta.is_file(): raise FileNotFoundError(ruta)
        spec=importlib.util.spec_from_file_location('fc_dashboard_'+nombre,ruta)
        modulo=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(modulo)
        html=modulo.render_dashboard(BASE)
        # Logotipos oficiales ya integrados en Fabrilar Connect.
        # Se insertan solo en los encabezados de empresa de cada dashboard.
        import json as _fc_json
        _logos=_fc_json.dumps(FC_LOGOS,ensure_ascii=False)
        _script=("<style>.fc-dashboard-logo{height:34px;max-width:105px;object-fit:contain;vertical-align:middle;margin-right:9px}.fc-company-logo-wrap{display:inline-flex;align-items:center;gap:4px}</style>"
                 "<script>(function(){const logos="+_logos+";"
                 "const candidates=document.querySelectorAll('h2,h3,summary,.bottom-row span,.company-name');"
                 "candidates.forEach(el=>{if(el.querySelector('img'))return;const text=(el.textContent||'').trim().toLowerCase();"
                 "let k=text==='comercializadora'?'comercializadora':text==='fabrilar'?'fabrilar':null;"
                 "if(!k||!logos[k])return;const im=document.createElement('img');im.src=logos[k];im.alt='Logo '+text;im.className='fc-dashboard-logo';el.prepend(im);});"
                 "})();</script>")
        html=html.replace('</body>',_script+'</body>',1)
        # El enlace se muestra dentro de la sesion autenticada, no como archivo publico.
        html=html.replace('</main>','<p style="text-align:center;margin:25px"><a href="/gerencial/dashboards" style="color:#174d72;font-weight:bold">Volver a Dashboards</a></p></main>',1)
        return html
    except Exception:
        app.logger.exception('Dashboard gerencial no validado: %s',nombre)
        return page('Dashboard no disponible',card('<h1>Dashboard no disponible</h1><p>Se detecto un problema de lectura o conciliacion. No se mostraran cifras incompletas.</p><a class="btn" href="/gerencial/dashboards">Volver a Dashboards</a>')),503

# Integracion de Ventas: la interfaz aprobada se carga sin duplicar motores.
@app.route('/gerencial/ventas', methods=['GET','POST'])
@guard
def ventas_integradas():
    if current()['rol'] not in ('ADMINISTRACION','CONSULTA_TOTAL'):
        abort(403)
    if request.method == 'POST':
        verify()
    import importlib.util, re
    origen = BASE / 'webnuevo_gerencial_2025_directo.py'
    motor = BASE / 'motor de ventas.py'
    if not origen.is_file() or not motor.is_file():
        return page('Ventas no disponible', card(
            '<h1>Faltan archivos de Ventas</h1><p>Se requieren webnuevo_gerencial_2025_directo.py y motor de ventas.py en la carpeta principal.</p>'
            '<a class="btn" href="/gerencial">Volver</a>')), 503
    try:
        spec = importlib.util.spec_from_file_location('fc_ventas_aprobadas', origen)
        modulo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(modulo)
        html = modulo.analisis_ventas()
        # El formulario original no tenia CSRF. Se protege cada POST en esta aplicacion.
        html = re.sub(r'(<form\b[^>]*method=["\']post["\'][^>]*>)',
                      lambda m: m.group(1) + token(), html, flags=re.I)
        return html
    except Exception:
        app.logger.exception('Error en Ventas integradas')
        return page('Error de Ventas', card('<h1>No se pudo completar la consulta.</h1><a class="btn" href="/gerencial">Volver</a>')), 503

@app.route('/administrar',methods=['GET','POST'])
@guard
def administrar():
    if current()['rol']!='ADMINISTRACION':abort(403)
    msg=''
    roles=('ADMINISTRACION','CONSULTA_TOTAL','VENDEDOR')
    if request.method=='POST':
        verify()
        accion=request.form.get('accion','')
        codigo=request.form.get('codigo','').strip().upper()[:24]
        if not codigo or not all(ch.isalnum() or ch in '-_' for ch in codigo):abort(400)
        if accion=='crear':
            nombre=' '.join(request.form.get('nombre','').strip().upper().split())[:120]
            rol=request.form.get('rol','')
            if not nombre or rol not in roles:abort(400)
            if user(codigo):
                msg='El código ya existe. No se creó una cuenta duplicada.'
            else:
                with db() as c:
                    c.execute('INSERT INTO usuarios(codigo,nombre,rol,clave_hash,cambio_obligatorio,activo) VALUES(?,?,?,?,1,1)',
                              (codigo,nombre,rol,generate_password_hash(TEMPORAL)))
                msg='Cuenta creada: '+codigo+'. Cambio de clave obligatorio al ingresar.'
        elif accion in ('activar','desactivar','restablecer'):
            objetivo=user(codigo)
            if not objetivo:abort(404)
            if codigo==current()['codigo'] and accion=='desactivar':
                msg='No puede desactivar su propia cuenta.'
            elif accion=='restablecer':
                with db() as c:
                    c.execute('UPDATE usuarios SET clave_hash=?,cambio_obligatorio=1,fallos=0,bloqueo_hasta=0,version=version+1 WHERE codigo=?',
                              (generate_password_hash(TEMPORAL),codigo))
                msg='Clave temporal restablecida para '+codigo+'. Sesiones anteriores invalidadas.'
            else:
                estado=1 if accion=='activar' else 0
                with db() as c:
                    c.execute('UPDATE usuarios SET activo=?,version=version+1 WHERE codigo=?',(estado,codigo))
                msg='Cuenta '+codigo+(' activada.' if estado else ' desactivada.')
        else:abort(400)
    with db() as c:
        cuentas=c.execute('SELECT codigo,nombre,rol,activo FROM usuarios ORDER BY codigo').fetchall()
    filas=''
    for cuenta in cuentas:
        codigo=escape(cuenta['codigo'],quote=True)
        filas+='<tr><td>'+codigo+'</td><td>'+escape(cuenta['nombre'])+'</td><td>'+escape(cuenta['rol'])+'</td><td>'+('ACTIVO' if cuenta['activo'] else 'INACTIVO')+'</td><td>'
        for accion,etiqueta in [('activar','Activar'),('desactivar','Desactivar'),('restablecer','Restablecer clave')]:
            if accion=='desactivar' and cuenta['codigo']==current()['codigo']:continue
            filas+='<form method="post" style="display:inline">'+token()+'<input type="hidden" name="codigo" value="'+codigo+'"><input type="hidden" name="accion" value="'+accion+'"><button type="submit">'+etiqueta+'</button></form>'
        filas+='</td></tr>'
    opciones=''.join('<option value="'+r+'">'+r+'</option>' for r in roles)
    contenido='<h1>Administrador de usuarios</h1><p>Acceso exclusivo de perfiles de ADMINISTRACIÓN. Las operaciones se aplican en la base de datos y quedan vigentes al reiniciar.</p>'
    if msg:contenido+='<p class="warn">'+escape(msg)+'</p>'
    contenido+='<h2>Agregar usuario</h2><form method="post" class="card">'+token()+'<input type="hidden" name="accion" value="crear"><label>Código<input name="codigo" required maxlength="24"></label><label>Nombre completo<input name="nombre" required maxlength="120"></label><label>Rol<select name="rol">'+opciones+'</select></label><button>Crear cuenta</button></form>'
    contenido+='<h2>Usuarios registrados</h2><div style="overflow-x:auto"><table border="1" cellpadding="7" style="border-collapse:collapse;width:100%;background:white"><thead><tr><th>Código</th><th>Nombre</th><th>Rol</th><th>Estado</th><th>Acciones</th></tr></thead><tbody>'+filas+'</tbody></table></div><p><a class="btn" href="/gerencial">Volver al Módulo Gerencial</a></p>'
    return page('Administrador de usuarios',contenido)

@app.route('/salir',methods=['POST'])
@guard
def salir():
    verify();session.clear();return redirect(url_for('home'))

if __name__=='__main__':
    init_db()
    print('Fabrilar Connect: abrir http://127.0.0.1:5050')
    app.run(host='127.0.0.1',port=5050,debug=False)
