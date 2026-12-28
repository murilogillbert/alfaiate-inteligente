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
| http://localhost:8088/admin | Administração (pede o `ADMIN_TOKEN` do `.env`) |
| http://localhost:8088/privacidade | Aviso de privacidade |
| http://localhost:8088/docs | Documentação da API |

A porta só é publicada em `127.0.0.1`.

## Widget e painel

A loja cola um código do painel (aba **Instalar widget**), em uma de duas formas:

```html
<!-- botão flutuante -->
<script src="https://SEU-DOMINIO/widget.js" data-store-key="pk_..." data-product-id="SKU" defer></script>

<!-- formulário dentro da página -->
<div id="virfi"></div>
<script src="https://SEU-DOMINIO/widget.js" data-store-key="pk_..." data-target="#virfi" defer></script>
```

O cliente informa altura, peso e modelagem, e para cada foto (frente e lado)
escolhe entre tirar na hora, com contorno do corpo e contagem regressiva, ou
enviar do aparelho. A câmera exige https (ou `localhost`); se a loja restringir a
câmera pelo cabeçalho `Permissions-Policy`, resta o envio de arquivo.

A pessoa também informa o caimento da roupa nas fotos, em cima e embaixo: justa,
normal ou larga (na API, `top_fit` e `bottom_fit`). A folga descontada em roupa
normal ou larga é um valor arbitrado, ainda sem calibração com fita métrica.
A foto de lado precisa ser um perfil: em três quartos ela é recusada.

No painel: consumo dos últimos 30 dias, produtos com editor da tabela de medidas,
importação e exportação em CSV, código por produto, créditos e troca de senha.
A cor dos botões do widget é escolhida na instalação (`data-color="#aa3355"`).

## Créditos e pagamento

A loja escolhe um pacote no painel. Os pacotes vêm de `CREDIT_PACKS` no `.env` (`quantidade:preço`, ex.: `1000:220,5000:990`).

- **Sem `MP_ACCESS_TOKEN`:** a compra fica pendente. Depois de receber o pagamento, confirme em `/admin`. `PAYMENT_INSTRUCTIONS` é o texto mostrado ao lojista.
- **Com Mercado Pago:** o lojista é levado ao Checkout Pro. No painel do Mercado Pago, em Webhooks, cadastre `https://SEU_DOMINIO/api/payments/mercadopago` para o evento de *orders*. Cada aviso é conferido consultando o Mercado Pago antes de liberar créditos.

**A integração foi testada só com respostas simuladas.** Antes de cobrar clientes, faça uma compra completa com credenciais de teste.

## Senha esquecida

Com `SMTP_*` preenchido, o lojista recebe um link por e-mail. Sem isso, gere o link em `/admin`. O link vale 1 hora, funciona uma vez, e trocar a senha encerra as sessões anteriores.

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

### Precisão: testada em silhuetas, não em fotos reais

Erro médio em 100 pessoas do conjunto B da
[BodyM](https://registry.opendata.aws/bodym/) (silhuetas de frente e de lado,
medidas de referência tiradas de escaneamento 3D):

| Entrada | Tórax | Cintura | Quadril | Coxa |
|---|---|---|---|---|
| Só a foto de frente e a altura | 10,9 cm | 7,7 cm | 7,8 cm | 6,2 cm |
| Frente, lado, altura e peso | 4,0 cm | 3,4 cm | 2,7 cm | 5,8 cm |

Por isso o widget pede peso e foto de lado. Com o peso informado, metade de
tórax, cintura, quadril e coxa vem de uma fórmula de altura e peso
(`api/app/body/prior.py`), ajustada sobre a
[ANSUR II](https://www.openlab.psu.edu/ansur2/),
pesquisa do Exército dos EUA. População militar pode representar mal o seu
público.

O que esse teste **não** cobre: a detecção da pessoa na foto, roupa, lente e
distância da câmera (assumida em 3 m). A coxa erra para mais em cerca de 6 cm,
talvez por ser medida em altura diferente na referência. A BodyM não está
no repositório.

Os testes automáticos conferem a geometria com corpos renderizados (menos de
4 cm em tórax, cintura e quadril). Antes de vender, meça voluntários com fita
métrica e calibre:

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

## Publicar na Vercel e no Supabase

Gestão na Vercel, dados no Supabase e processamento na sua máquina ou num servidor:
[passo a passo](docs/PUBLICAR_VERCEL_SUPABASE.md).

## Servidor

Requisitos: Linux com Docker (e placa NVIDIA com o NVIDIA Container Toolkit, para a prova virtual), domínio apontando para o servidor e portas 80 e 443 abertas.

No `.env`: `DOMAIN`, `PRIVACY_CONTROLLER`, `PRIVACY_CONTACT` e, se for usar, `MP_ACCESS_TOKEN` e `SMTP_*`. Gere segredos novos no servidor; não copie os da sua máquina.

```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
```

Isso acrescenta o proxy [Caddy](https://caddyserver.com) (HTTPS automático; repassa o IP real, usado no limite de envios) e o backup diário. O modo servidor define `PUBLIC_URL` a partir de `DOMAIN` e zera os créditos de brinde.

### Backup

Fica em `./backups` (14 dias, ajustável em `BACKUP_DAYS`): o banco, sem os pedidos com medidas de clientes, e as fotos de produtos. **Copie essa pasta para fora do servidor.**

```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml exec backup sh /backup.sh agora
```

Para restaurar num banco vazio, com `api` e `worker` parados:

```bash
docker compose cp backups/banco-AAAAMMDD-HHMMSS.dump db:/tmp/r.dump
docker compose exec db pg_restore -U virfi -d virfi --clean --if-exists /tmp/r.dump
```

O backup exclui só o conteúdo da tabela de pedidos; a estrutura é restaurada.

### Antes de publicar

- Revisar o aviso de privacidade (`api/app/static/privacidade.html`) com um advogado.
- A chave e as fotos do sistema antigo continuam no histórico do git (branch `main`).
