r"""Teste de ponta a ponta contra o sistema em execução.

Uso (PowerShell, na raiz do projeto):
    docker compose run --rm -v "C:\caminho\fotos:/fotos" -v "${PWD}/scripts:/scripts" api `
        python /scripts/smoke.py /fotos/frente.jpg 180 male [/fotos/lado.jpg] [--peca /fotos/peca.jpg]

Cria uma loja e um produto de teste, envia a foto e imprime o resultado.
"""
import json
import os
import sys
import time
import uuid

import httpx

args = sys.argv[1:]
garment = None
if "--peca" in args:
    i = args.index("--peca")
    garment = args[i + 1]
    del args[i : i + 2]
front, height, sex = args[:3]
side = args[3] if len(args) > 3 else None

api = httpx.Client(base_url=os.getenv("SMOKE_URL", "http://api:8000"), timeout=60)


def check(response):
    if response.status_code >= 400:
        sys.exit(f"{response.request.method} {response.request.url} -> {response.status_code} {response.text}")
    return response


account = {"name": "Loja teste", "email": f"teste-{uuid.uuid4().hex[:8]}@example.com", "password": uuid.uuid4().hex}
token = check(api.post("/api/auth/register", json=account)).json()["token"]
auth = {"Authorization": f"Bearer {token}"}
store = check(api.get("/api/store", headers=auth)).json()
admin = {"X-Admin-Token": os.environ["ADMIN_TOKEN"]}
check(api.post(f"/api/admin/stores/{store['id']}/credits", headers=admin, json={"amount": 5, "reason": "teste"}))
product = {
    "external_id": "camiseta-teste",
    "name": "Camiseta teste",
    "category": "top",
    "sizes": [
        {"label": "P", "chest": [82, 90], "waist": [68, 76]},
        {"label": "M", "chest": [90, 98], "waist": [76, 84]},
        {"label": "G", "chest": [98, 106], "waist": [84, 92]},
    ],
}
product_id = check(api.post("/api/products", headers=auth, json=product)).json()["id"]
widget = {"X-Store-Key": store["public_key"]}


def wait(job_id, limit=900):
    started = time.time()
    while time.time() - started < limit:
        job = check(api.get(f"/api/public/jobs/{job_id}", headers=widget)).json()
        if job["status"] in ("done", "failed"):
            print(f"  {job['status']} em {time.time() - started:.1f} s")
            return job
        time.sleep(1)
    sys.exit("tempo esgotado")


files = {"front": ("frente.jpg", open(front, "rb"), "image/jpeg")}
if side:
    files["side"] = ("lado.jpg", open(side, "rb"), "image/jpeg")
data = {"height_cm": height, "sex": sex, "consent": "true", "product_id": "camiseta-teste"}
print("Medidas:")
job = wait(check(api.post("/api/public/measurements", headers=widget, data=data, files=files)).json()["job_id"])
print(json.dumps(job, indent=2, ensure_ascii=False))

if garment:
    with open(garment, "rb") as handle:
        check(api.put(f"/api/products/{product_id}/image", headers=auth, files={"image": ("p.jpg", handle, "image/jpeg")}))
    print("Prova virtual:")
    response = api.post(
        "/api/public/tryon",
        headers=widget,
        data={"product_id": "camiseta-teste", "consent": "true"},
        files={"front": ("frente.jpg", open(front, "rb"), "image/jpeg")},
    )
    job_id = check(response).json()["job_id"]
    tryon = wait(job_id)
    if tryon["status"] != "done":
        sys.exit(tryon["error"])
    image = check(api.get(f"/api/public/jobs/{job_id}/image", headers=widget))
    target = os.path.join(os.path.dirname(front), "resultado-prova.jpg")
    with open(target, "wb") as handle:
        handle.write(image.content)
    print("imagem salva em", target)

print("saldo final:", check(api.get("/api/store", headers=auth)).json()["credits"])
