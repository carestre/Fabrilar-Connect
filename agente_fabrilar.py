"""Fabrilar Connect: N: fuente de verdad; actuales sincronizables, historicos protegidos."""
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import posixpath
import shlex
import subprocess
import sys
import traceback

BASE = Path(r'N:\FABRILAR-CONNECT')
DATOS = BASE / 'FABRILAR-CONNECT-DATOS'
LOG_DIR = DATOS / 'registros'
MANIFEST = LOG_DIR / 'manifiesto_actuales_v2.json'
REMOTE = 'srv-dcp9dfqvcj2c73athnu0@ssh.oregon.render.com'
REMOTE_ROOT = '/var/data/EMPRESAS'
KEY = Path.home() / '.ssh' / 'fabrilar_render_2026'
SSH_OPTS = ['-o', 'BatchMode=yes', '-o', 'IdentitiesOnly=yes', '-o', 'StrictHostKeyChecking=yes', '-o', 'UpdateHostKeys=no', '-i', str(KEY)]
MODULES = ('INVENTARIOS', 'cartera', 'recaudos', 'ventas')
EXTENSIONS = ('.xlsx', '.xls', '.pdf', '.csv')

def run(argv):
    return subprocess.run(argv, capture_output=True, text=True, check=True, timeout=180).stdout

def ssh(command):
    return run(['ssh', *SSH_OPTS, REMOTE, command])

def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1048576), b''):
            h.update(block)
    return h.hexdigest()

def remote_hashes():
    script = '''import os,hashlib,json
root='/var/data/EMPRESAS'; out={}
for base,dirs,files in os.walk(root):
    for name in files:
        p=os.path.join(base,name)
        rel=os.path.relpath(p,root).replace(os.sep,'/')
        h=hashlib.sha256()
        with open(p,'rb') as f:
            for b in iter(lambda:f.read(1048576),b''):h.update(b)
        out[rel]=h.hexdigest()
print(json.dumps(out))'''
    return json.loads(ssh('python3 -c ' + shlex.quote(script)).strip())

def valid_file(p):
    return p.is_file() and p.suffix.lower() in EXTENSIONS and not p.name.startswith('~$')

def collect():
    """Current source: DATOS; historical source: module folders, never delete history."""
    current, historical = {}, {}
    for module in MODULES:
        root = DATOS / module
        if not root.is_dir():
            raise RuntimeError('Falta carpeta de datos actuales: ' + str(root))
        for p in root.rglob('*'):
            if not valid_file(p):
                continue
            relparts = p.relative_to(root).parts
            lower = [x.casefold() for x in relparts]
            if module == 'ventas':
                is_current = 'mes actual' in lower
            elif module == 'recaudos':
                is_current = (len(lower) == 2 and lower[0] in ('comercializadora', 'fabrilar') and p.suffix.lower() == '.xlsx') or (lower[0] == 'presupuesto' and p.suffix.lower() == '.xlsx')
            else:
                is_current = 'actual' in lower or 'presupuesto' in lower
            if is_current:
                rel = (Path(module) / p.relative_to(root)).as_posix()
                current[rel] = p
    # Prevent a partial or missing Recaudos load from being treated as a successful sync.
    for empresa in ('comercializadora', 'fabrilar'):
        folder = DATOS / 'recaudos' / empresa
        files = [p for p in folder.glob('*.xlsx') if valid_file(p)] if folder.is_dir() else []
        if len(files) != 1:
            raise RuntimeError(f'Recaudos: se requiere exactamente un Excel vigente en {folder}; encontrados: {len(files)}')
    folder = DATOS / 'recaudos' / 'presupuesto'
    files = [p for p in folder.glob('*.xlsx') if valid_file(p)] if folder.is_dir() else []
    if len(files) != 1:
        raise RuntimeError(f'Recaudos: se requiere exactamente un Excel de presupuesto en {folder}; encontrados: {len(files)}')
    for module in MODULES:
        root = BASE / module
        if not root.is_dir():
            raise RuntimeError('Falta carpeta del modulo historico: ' + str(root))
        for p in root.rglob('*'):
            if not valid_file(p):
                continue
            lower = [x.casefold() for x in p.relative_to(root).parts]
            if module == 'ventas':
                is_historical = ('año en curso' in lower or 'años anteriores' in lower or 'historico' in lower or 'histórico' in lower)
            else:
                is_historical = ('historico' in lower or 'histórico' in lower)
            if is_historical:
                rel = (Path(module) / p.relative_to(root)).as_posix()
                historical[rel] = p
    if set(current) & set(historical):
        raise RuntimeError('Conflicto entre rutas actuales e historicas')
    return current, historical

def send(rel, path):
    target = posixpath.join(REMOTE_ROOT, rel)
    tmp = target + '.fabrilar_tmp_' + str(os.getpid())
    ssh('mkdir -p ' + shlex.quote(posixpath.dirname(target)))
    run(['scp', '-B', *SSH_OPTS, str(path), REMOTE + ':' + tmp])
    expected = digest(path)
    ssh('echo ' + shlex.quote(expected + '  ' + tmp) + ' | sha256sum -c - && mv -f ' + shlex.quote(tmp) + ' ' + shlex.quote(target))

def delete(rel):
    # Only manifest-managed current paths; no shell glob or recursive deletion.
    target = posixpath.join(REMOTE_ROOT, rel)
    ssh('rm -f -- ' + shlex.quote(target))

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--automatico', action='store_true')
    parser.add_argument('--enviar', action='store_true')
    args = parser.parse_args()
    writing = args.automatico or args.enviar
    stamp = dt.datetime.now().strftime('%Y-%m-%d_%H-%M-%S_%f')
    lines = []
    def log(msg):
        lines.append(msg)
        print(msg, flush=True)
    failed = False
    try:
        if not DATOS.is_dir():
            raise RuntimeError('No se encuentra DATOS: ' + str(DATOS))
        current, historical = collect()
        remote = remote_hashes()
        log('INICIO ' + stamp + (' ENVIO' if writing else ' SIMULACION'))
        log('ORIGEN ACTUALES: ' + str(DATOS))
        log('ORIGEN HISTORICOS: carpetas de los modulos')
        counts = dict(IGUAL=0, NUEVO=0, ACTUALIZAR=0, CONFLICTO_HISTORICO=0, ELIMINADO=0)
        for rel, path in sorted({**current, **historical}.items()):
            old = remote.get(rel)
            h = digest(path)
            hist = rel in historical
            status = ('NUEVO' if old is None else 'IGUAL' if old == h else 'CONFLICTO_HISTORICO' if hist else 'ACTUALIZAR')
            counts[status] += 1
            log(status + ' ' + rel)
            if writing and status in ('NUEVO', 'ACTUALIZAR'):
                send(rel, path)
                log('ENVIADO ' + rel)
        # Safe migration: never delete remote files automatically. In particular,
        # old recaudos/actual paths remain until separately audited.
        log('PROTECCION: eliminacion remota deshabilitada; no se borra ningun archivo')
        if writing:
            LOG_DIR.mkdir(parents=True, exist_ok=True)
            tmp = MANIFEST.with_suffix('.tmp')
            tmp.write_text(json.dumps({'actuales': sorted(current)}, ensure_ascii=False, indent=2), encoding='utf-8')
            os.replace(tmp, MANIFEST)
        log('RESUMEN ' + str(counts))
        log('ENVIO FINALIZADO' if writing else 'SIMULACION: nada transferido ni eliminado')
    except Exception:
        failed = True
        log('ERROR ' + traceback.format_exc())
    finally:
        try:
            LOG_DIR.mkdir(parents=True, exist_ok=True)
            (LOG_DIR / ('agente_' + stamp + '.log')).write_text('\n'.join(lines) + '\n', encoding='utf-8')
        except Exception as exc:
            print('ERROR DE REGISTRO: ' + str(exc), file=sys.stderr)
            failed = True
    return 1 if failed else 0

if __name__ == '__main__':
    sys.exit(main())
