# Alfaiate Inteligente (Virfi)

Recomendação de tamanho para e-commerces de moda a partir de uma ou duas fotos.
A loja cadastra produtos, cola um snippet no site e consome um crédito por imagem.

## Rodar localmente

Requisitos: Docker Desktop. Para a prova virtual, GPU NVIDIA (testado com RTX 3070 8 GB).

```powershell
powershell -ExecutionPolicy Bypass -File scripts/gerar-env.ps1
```

### Limites de recursos

No Windows, limite o Docker Desktop antes de compilar: crie
`%USERPROFILE%\.wslconfig` e reinicie o Docker.

```ini
[wsl2]
memory=10GB
processors=8
swap=4GB

[experimental]
autoMemoryReclaim=dropcache
```

Cada contêiner tem teto de memória e CPU no `docker-compose.yml`, e a prova
virtual usa no máximo 80% da VRAM (`VRAM_FRACTION`). Compile uma imagem por vez
(`docker compose build api`, depois `docker compose --profile tryon build tryon`).

Durante o desenvolvimento, use também `docker-compose.dev.yml`: ele monta o código
nos contêineres, e uma alteração só pede `restart`, sem recompilar.

```powershell
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d
```

No Windows, mantenha o disco do Docker num SSD com folga (Docker Desktop →
Settings → Resources → Advanced → Disk image location): gravar as imagens num
disco cheio leva dezenas de minutos e pode travar a máquina.

Só medidas e tamanhos (roda em CPU):

```powershell
docker compose up -d --build
```

Com prova virtual (defina `TRYON_ENABLED=1` no `.env`; a primeira subida baixa cerca de 2,4 GB de pesos para `models/`):

```powershell
docker compose --profile tryon up -d --build
```

| Endereço | O que é |
|---|---|
| http://localhost:8088/ | Painel da loja (criar conta, produtos, snippet) |
| http://localhost:8088/demo | Loja de demonstração com o widget |
| http://localhost:8088/docs | Documentação da API |

A porta só é publicada em `127.0.0.1`.

### Creditar uma loja

```powershell
$token = (Select-String -Path .env -Pattern '^ADMIN_TOKEN=(.+)$').Matches.Groups[1].Value
```

```powershell
Invoke-RestMethod http://localhost:8088/api/admin/stores -Headers @{'X-Admin-Token'=$token}
```

```powershell
Invoke-RestMethod http://localhost:8088/api/admin/stores/1/credits -Method Post -Headers @{'X-Admin-Token'=$token} -ContentType 'application/json' -Body '{"amount":1000}'
```

## Testes

```powershell
docker compose run --rm --no-deps api python -m pytest -q -p no:cacheprovider
```

Teste de ponta a ponta com uma foto: veja o cabeçalho de `scripts/smoke.py`.

## Como funciona

```
widget → API (FastAPI) → fila no PostgreSQL → worker de medidas (CPU)
                                            → worker de prova virtual (GPU)
```

1. **Foto:** MediaPipe valida a pose e separa a silhueta.
2. **Corpo:** o modelo [Anny](https://github.com/naver/anny) é ajustado às silhuetas, à altura e ao peso (se informado).
3. **Medidas:** circunferências lidas na malha ajustada, como uma fita métrica.
4. **Tamanho:** comparação com a tabela da loja (medidas do corpo, em cm).

### Precisão: ainda não validada em pessoas

Os testes automáticos renderizam corpos conhecidos e conferem que o ajuste
recupera tórax, cintura e quadril com menos de 4 cm de diferença. Isso valida a
geometria, **não** a precisão com fotos reais, onde roupa, postura, lente e
distância mudam o resultado. Antes de vender, meça voluntários com fita métrica
e calibre:

```powershell
docker compose cp medicoes.csv worker:/tmp/medicoes.csv
```

```powershell
docker compose exec worker python -m app.calibrate /tmp/medicoes.csv
```

O CSV tem as colunas `sex,measure,predicted_cm,tape_cm`.

## Privacidade (LGPD)

- O cliente precisa consentir antes do envio.
- As fotos são regravadas sem EXIF e apagadas logo após o processamento.
- Medidas e imagens geradas são apagadas em até 24 horas, ou na hora pelo botão do widget.
- A loja é, em princípio, a controladora dos dados; formalize isso em contrato.

## Licenças dos componentes

| Componente | Licença |
|---|---|
| Anny (modelo de corpo) | Apache-2.0 (assets CC0) |
| MediaPipe Pose | Apache-2.0 |
| FASHN VTON 1.5 e DWPose | Apache-2.0 |

O pacote `fashn-human-parser` (licença NVIDIA, não comercial) **não é instalado**;
`tryon/fashn_human_parser/` é um substituto vazio, válido apenas para peça em
flat-lay com `segmentation_free=True`. A origem dos dados de treino do FASHN não é
informada: inclua isso na revisão jurídica.

## Antes de ir para um servidor

- HTTPS com proxy reverso na frente da API e `PUBLIC_URL` com o domínio real.
- `SIGNUP_CREDITS=0`.
- Proxy configurado para repassar o IP real (o limite de requisições é por IP).
- Backup do volume `pgdata`.
- A chave e as fotos do sistema antigo continuam no histórico do git (branch `main`).
