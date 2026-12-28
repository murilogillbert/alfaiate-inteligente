"""Gestão e processamento separados."""
import json
import os
import subprocess
import sys
from pathlib import Path

from app import config, security, storage

PROBE = """
import json, sys
from fastapi.testclient import TestClient
from app.main import app
with TestClient(app) as client:
    paths = ["/", "/widget.js", "/api/health", "/api/public/config", "/api/store"]
    print(json.dumps({
        "status": {p: client.get(p).status_code for p in paths},
        "widget": client.get("/widget.js").text,
        "torch": "torch" in sys.modules,
    }))
"""


def _probe(tmp_path, **env):
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{tmp_path}/a.db", "DATA_DIR": str(tmp_path), **env}
    out = subprocess.run([sys.executable, "-c", PROBE], env=env, capture_output=True, text=True,
                         cwd=Path(__file__).parents[1], check=True)
    return json.loads(out.stdout.splitlines()[-1])


def test_gestao_nao_recebe_fotos_e_aponta_o_snippet_ao_processamento(tmp_path):
    result = _probe(tmp_path, ROLE="gestao", PROCESSING_URL="https://medidas.exemplo.com/")
    assert result["status"] == {"/": 200, "/widget.js": 200, "/api/health": 200,
                                "/api/public/config": 404, "/api/store": 401}
    assert 'const server = "https://medidas.exemplo.com";' in result["widget"]
    assert not result["torch"]


def test_processamento_nao_expoe_o_painel(tmp_path):
    result = _probe(tmp_path, ROLE="processamento", SECRET_KEY="")
    status = result["status"]
    assert status["/"] == status["/widget.js"] == status["/api/store"] == 404
    assert status["/api/public/config"] == 401


def test_limite_compartilhado_conta_por_chave():
    limit = security.SharedRateLimiter("teste", limit=2, seconds=60)
    assert [limit.allow("a"), limit.allow("a"), limit.allow("a"), limit.allow("b")] == [True, True, False, True]


def test_fotos_de_peca_no_supabase(monkeypatch):
    bucket, calls = {}, []

    def fake(method, name, data=None):
        calls.append(method)
        if method == "POST":
            bucket[name] = data
        elif method == "DELETE":
            bucket.pop(name)
        return bucket.get(name, b"")

    monkeypatch.setattr(config, "SUPABASE_URL", "https://x.supabase.co")
    monkeypatch.setattr(storage, "_request", fake)
    storage.save("peca.jpg", b"jpg")
    assert storage.path("peca.jpg").read_bytes() == b"jpg"
    assert storage.path("peca.jpg").exists() and calls == ["POST", "GET"]  # a segunda vem do cache
    storage.delete("peca.jpg")
    assert not bucket and not (config.PRODUCTS / "peca.jpg").exists()
