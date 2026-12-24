import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import config, queue
from app.main import app
from app.sizing import recommend


def photo():
    buf = io.BytesIO()
    Image.new("RGB", (300, 600), "white").save(buf, "JPEG")
    return ("f.jpg", buf.getvalue(), "image/jpeg")


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def register(client, email):
    r = client.post("/api/auth/register", json={"name": "Loja", "email": email, "password": "senha-bem-longa"})
    assert r.status_code == 201, r.text
    auth = {"Authorization": f"Bearer {r.json()['token']}"}
    return auth, client.get("/api/store", headers=auth).json()


PRODUCT = {
    "external_id": "blusa-1",
    "name": "Blusa",
    "category": "top",
    "sizes": [{"label": "P", "chest": [70, 75]}, {"label": "M", "chest": [86, 94]}],
}
FORM = {"height_cm": "165", "sex": "female", "consent": "true"}


def fake_result(_inputs):
    return {"measurements": {"chest": {"value": 0.90, "unit": "m"}}, "confidence": "boa", "warnings": []}


def submit(client, key, **form):
    return client.post(
        "/api/public/measurements",
        headers={"X-Store-Key": key},
        data={**FORM, **form},
        files={"front": photo()},
    )


def test_fluxo_completo_debita_recomenda_e_apaga_fotos(client):
    auth, store = register(client, "a@loja.com")
    key = store["public_key"]
    assert client.post("/api/products", headers=auth, json=PRODUCT).status_code == 201
    assert submit(client, key).status_code == 402  # sem créditos
    assert not list(config.UPLOADS.iterdir())  # foto recusada não fica em disco

    admin = {"X-Admin-Token": "admin-test"}
    client.post(f"/api/admin/stores/{store['id']}/credits", headers=admin, json={"amount": 2})
    assert submit(client, key, consent="false").status_code == 400
    job = submit(client, key).json()["job_id"]
    assert queue.process_one("measure", fake_result)
    assert not list(config.UPLOADS.iterdir())

    body = client.get(f"/api/public/jobs/{job}", headers={"X-Store-Key": key}).json()
    assert body["status"] == "done"
    assert body["recommendations"][0]["sizes"][0] == {"size": "M", "compatibility": 100, "notes": []}
    assert client.get("/api/store", headers=auth).json()["credits"] == 1
    assert client.delete(f"/api/public/jobs/{job}", headers={"X-Store-Key": key}).status_code == 204


def test_falha_devolve_o_credito(client):
    auth, store = register(client, "b@loja.com")
    client.post(f"/api/admin/stores/{store['id']}/credits", headers={"X-Admin-Token": "admin-test"}, json={"amount": 1})
    job = submit(client, store["public_key"]).json()["job_id"]

    def broken(_):
        raise queue.UserError("Foto ruim.")

    queue.process_one("measure", broken)
    body = client.get(f"/api/public/jobs/{job}", headers={"X-Store-Key": store["public_key"]}).json()
    assert (body["status"], body["error"]) == ("failed", "Foto ruim.")
    assert client.get("/api/store", headers=auth).json()["credits"] == 1


def test_isolamento_entre_lojas_e_origem(client):
    auth_a, a = register(client, "c@loja.com")
    auth_b, b = register(client, "d@loja.com")
    pid = client.post("/api/products", headers=auth_a, json=PRODUCT).json()["id"]
    assert client.delete(f"/api/products/{pid}", headers=auth_b).status_code == 404
    bad = {"X-Store-Key": a["public_key"], "Origin": "https://intruso.example"}
    assert client.get("/api/public/config", headers=bad).status_code == 403
    client.put("/api/store", headers=auth_a, json={"allowed_origins": ["https://minhaloja.com.br/"]})
    good = {**bad, "Origin": "https://minhaloja.com.br"}
    assert client.get("/api/public/config", headers=good).status_code == 200
    assert client.get("/api/store").status_code == 401
    assert client.get("/api/admin/stores").status_code == 401


def test_tamanho_apertado_pontua_menos_que_folgado():
    sizes = [{"label": "P", "chest": [80, 88]}, {"label": "G", "chest": [92, 100]}]
    result = {r["size"]: r["compatibility"] for r in recommend({"chest": 0.90}, "top", "regular", sizes)}
    assert result["G"] > result.get("P", 0)
    assert recommend({"chest": 1.30}, "top", "regular", sizes) == []


def test_consumo_conta_imagens_cobradas_e_desconta_estorno(client):
    auth, store = register(client, "uso@loja.com")
    admin = {"X-Admin-Token": "admin-test"}
    client.post(f"/api/admin/stores/{store['id']}/credits", headers=admin, json={"amount": 5})

    def boom(_inputs):
        raise RuntimeError("falhou")

    submit(client, store["public_key"])
    assert queue.process_one("measure", fake_result)
    submit(client, store["public_key"])
    assert queue.process_one("measure", boom)
    days = client.get("/api/store", headers=auth).json()["usage"]["days"]
    assert len(days) == 30
    assert sum(d["count"] for d in days) == 1 and days[-1]["count"] == 1


def test_troca_de_senha_exige_a_atual_e_encerra_sessoes(client):
    auth, _ = register(client, "troca@loja.com")
    body = {"current": "errada", "new": "outra-senha-longa"}
    assert client.post("/api/store/password", headers=auth, json=body).status_code == 400
    r = client.post("/api/store/password", headers=auth, json={**body, "current": "senha-bem-longa"})
    assert r.status_code == 200
    assert client.get("/api/store", headers=auth).status_code == 401
    assert client.get("/api/store", headers={"Authorization": f"Bearer {r.json()['token']}"}).status_code == 200
