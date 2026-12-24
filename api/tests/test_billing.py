import pytest

from app import config, payments
from tests.test_api import client, register  # noqa: F401

ADMIN = {"X-Admin-Token": "admin-test"}


def balance(client, auth):
    return client.get("/api/store", headers=auth).json()["credits"]


def test_compra_manual_so_credita_uma_vez(client):
    auth, _ = register(client, "manual@loja.com")
    assert client.post("/api/orders", headers=auth, json={"credits": 7}).status_code == 400  # preço é do servidor
    order = client.post("/api/orders", headers=auth, json={"credits": 1000}).json()
    assert (order["status"], order["price"], balance(client, auth)) == ("pending", 220, 0)
    url = f"/api/admin/orders/{order['id']}/confirm"
    assert client.post(url).status_code == 401
    assert client.post(url, headers=ADMIN).status_code == 200
    assert client.post(url, headers=ADMIN).status_code == 409
    assert balance(client, auth) == 1000


def test_outra_loja_nao_mexe_na_compra(client):
    auth, _ = register(client, "dona@loja.com")
    other, _ = register(client, "outra@loja.com")
    order = client.post("/api/orders", headers=auth, json={"credits": 1000}).json()
    assert client.delete(f"/api/orders/{order['id']}", headers=other).status_code == 404


@pytest.fixture
def mercado_pago(monkeypatch):
    """Simula as respostas da API de Orders."""
    state = {"status": "created", "status_detail": "created", "total_paid_amount": "0.00"}

    def fake(method, url, **kwargs):
        if method == "POST":
            state["external_reference"] = kwargs["json"]["external_reference"]
            return {"id": "ORD" + state["external_reference"], "checkout_url": "https://pagar.example/x"}
        return dict(state)

    monkeypatch.setattr(config, "MP_ACCESS_TOKEN", "token-de-teste")
    monkeypatch.setattr(payments, "_call", fake)
    return state


def test_aviso_do_mercado_pago_e_conferido(client, mercado_pago):
    auth, _ = register(client, "mp@loja.com")
    order = client.post("/api/orders", headers=auth, json={"credits": 1000}).json()
    assert order["checkout_url"] == "https://pagar.example/x"
    notify = lambda: client.post(f"/api/payments/mercadopago?type=order&data.id=ORD{order['id']}")

    assert notify().status_code == 200 and balance(client, auth) == 0  # aviso sem pagamento não vale
    mercado_pago.update(status="processed", status_detail="accredited", total_paid_amount="1.00")
    assert notify().status_code == 200 and balance(client, auth) == 0  # pagou menos
    mercado_pago["total_paid_amount"] = "220.00"
    notify(), notify()
    assert balance(client, auth) == 1000
    mercado_pago["status"] = "refunded"
    notify(), notify()
    assert balance(client, auth) == 0
    assert client.post("/api/payments/mercadopago?data.id=desconhecido").status_code == 200


def test_recuperacao_de_senha_usa_o_link_uma_vez(client):
    auth, store = register(client, "senha@loja.com")
    assert client.post("/api/auth/forgot", json={"email": "ninguem@loja.com"}).status_code == 202
    link = client.post(f"/api/admin/stores/{store['id']}/reset-link", headers=ADMIN).json()["link"]
    token = link.split("#reset=")[1]
    assert client.get("/api/store", headers={"Authorization": f"Bearer {token}"}).status_code == 401
    body = {"token": token, "password": "outra-senha-longa"}
    assert client.post("/api/auth/reset", json=body).status_code == 200
    assert client.post("/api/auth/reset", json=body).status_code == 400
    assert client.get("/api/store", headers=auth).status_code == 401  # sessão antiga cai
    login = {"email": "senha@loja.com", "password": "outra-senha-longa"}
    assert client.post("/api/auth/login", json=login).status_code == 200


def test_aviso_de_privacidade(client):
    page = client.get("/privacidade")
    assert page.status_code == 200 and "LGPD" in page.text and "{{" not in page.text
