"""Rutas oficiales Fabrilar Connect. No contiene reglas comerciales."""
import os
from pathlib import Path
PROYECTO = Path(__file__).resolve().parent
EN_RENDER = os.name != 'nt' and (os.environ.get('RENDER') == 'true' or Path('/var/data/EMPRESAS').exists())
DATOS = Path(os.environ.get('FC_DATA_ROOT', '/var/data/EMPRESAS')) if EN_RENDER else PROYECTO / 'FABRILAR-CONNECT-DATOS'
def actual(modulo, empresa=None):
    base = DATOS / modulo if modulo.casefold() == 'recaudos' else DATOS / modulo / 'actual'
    return base / empresa if empresa else base
def presupuesto():
    return DATOS / 'recaudos' / 'presupuesto'
def ventas_actual(empresa):
    return DATOS / 'ventas' / empresa / 'mes actual'
def ventas_historico(empresa):
    return (DATOS if EN_RENDER else PROYECTO) / 'ventas' / empresa
