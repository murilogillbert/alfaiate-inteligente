"""Fotos das peças: em disco (uma máquina só) ou no Supabase Storage.

A gestão grava e o processamento lê. Quando as duas partes rodam em máquinas diferentes,
o arquivo precisa estar num lugar que ambas alcançam. Fotos de clientes nunca passam por aqui.
"""
import urllib.error
import urllib.request
from pathlib import Path

from . import config


def _remote() -> bool:
    return bool(config.SUPABASE_URL)


def _request(method: str, name: str, data: bytes | None = None) -> bytes:
    url = f"{config.SUPABASE_URL}/storage/v1/object/{config.SUPABASE_BUCKET}/{name}"
    headers = {"apikey": config.SUPABASE_SERVICE_KEY, "Authorization": f"Bearer {config.SUPABASE_SERVICE_KEY}"}
    if data is not None:
        headers["Content-Type"] = "image/jpeg"
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read()


def save(name: str, data: bytes) -> None:
    if _remote():
        _request("POST", name, data)
    else:
        (config.PRODUCTS / name).write_bytes(data)


def path(name: str) -> Path:
    """Caminho local do arquivo; baixa do Supabase na primeira vez (o nome nunca é reaproveitado)."""
    local = config.PRODUCTS / name
    if _remote() and not local.exists():
        data = _request("GET", name)
        local.parent.mkdir(parents=True, exist_ok=True)
        partial = local.with_suffix(".parte")
        partial.write_bytes(data)
        partial.replace(local)
    return local


def delete(name: str) -> None:
    if _remote():
        try:
            _request("DELETE", name)
        except urllib.error.URLError:
            pass  # sobra um arquivo sem uso; não impede apagar o produto
    (config.PRODUCTS / name).unlink(missing_ok=True)
