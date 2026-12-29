"""Punto de entrada WSGI de Fabrilar Connect en Render.

Vincula los directorios de datos persistentes antes de importar la aplicación.
No modifica bases de usuarios, claves ni motores de negocio.
"""

import logging
import os
from pathlib import Path

LOG = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parent
DATA_ROOT = Path(os.environ.get("FC_DATA_ROOT", "/var/data/EMPRESAS"))


def _link_data(link: Path, target: Path) -> None:
    """Crea un enlace solo si no existe; nunca sustituye archivos o carpetas."""
    if not target.is_dir():
        LOG.warning("Directorio de datos no disponible: %s", target)
        return
    if link.is_symlink():
        if link.resolve() != target.resolve():
            LOG.warning("Enlace existente apunta a otra ruta: %s", link)
        return
    if link.exists():
        LOG.info("Se conserva la ruta existente: %s", link)
        return
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(target, target_is_directory=True)
    LOG.info("Datos conectados: %s -> %s", link, target)


def connect_persistent_data() -> None:
    """Conecta historicos persistentes; los motores actuales leen DATA_ROOT directamente."""
    if os.environ.get("RENDER") != "true" and not os.environ.get("FC_DATA_ROOT"):
        return  # En Windows/local se conserva la estructura existente.
    for module, subdirs in (
        ("INVENTARIOS", ("historico",)),
        ("cartera", ("historico",)),
        ("recaudos", ("historico",)),
    ):
        for subdir in subdirs:
            _link_data(ROOT / module / subdir, DATA_ROOT / module / subdir)
    # Compatibilidad para lectores históricos de ventas.
    _link_data(ROOT / "ventas", DATA_ROOT / "ventas")


connect_persistent_data()

from seguridad_gerencial_integrado_PWA import app, init_db

init_db()
