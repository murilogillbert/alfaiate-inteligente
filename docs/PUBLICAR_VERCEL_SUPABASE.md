# Publicar: Vercel, Supabase e processamento no seu PC

| Parte | Onde roda | O que faz |
|---|---|---|
| Gestão | Vercel | cadastro, painel, pagamento, administração e o `widget.js` |
| Dados | Supabase | banco e fotos das peças |
| Processamento | seu PC (depois, um servidor) | recebe as fotos do navegador, calcula e desconta o crédito |

As fotos dos clientes vão do navegador direto ao processamento e são apagadas após o cálculo.
Com o PC desligado, o painel continua no ar e o widget mostra "indisponível no momento".

Você precisa de um domínio cujo DNS esteja na Cloudflare (para o endereço fixo do túnel).

## 1. Supabase

1. Crie o projeto na região São Paulo.
2. Em **Storage**, crie o bucket `produtos`, **privado**.
3. Anote: a URL do projeto, a chave secreta (service role) e, em **Connect**, as duas conexões:
   - *Transaction pooler* (porta 6543): para a Vercel;
   - *Session pooler* (porta 5432): para o PC.

As tabelas são criadas sozinhas no primeiro acesso, com RLS ligado: a API pública do
Supabase não consegue lê-las. A chave secreta dá acesso total; não a coloque em página nenhuma.

## 2. Vercel

1. Importe o repositório e defina **Root Directory** = `api`.
2. Em **Settings > Git**, use como ramo de produção o que tem este código (hoje, `v2`).
3. Cadastre as variáveis de [`.env.vercel.example`](../.env.vercel.example).
   `PUBLIC_URL` é o endereço do próprio projeto; `PROCESSING_URL`, o do túnel (passo 3).
4. Publique. A região (`gru1`, São Paulo) já vem de `api/vercel.json`.

Uso comercial exige o plano Pro da Vercel.

## 3. Túnel (Cloudflare)

1. Em **Zero Trust > Networks > Tunnels**, crie um túnel *Cloudflared* e copie o token.
2. No túnel, adicione um *Public Hostname* (ex.: `medidas.seudominio.com.br`) apontando para
   o serviço `http://api:8000`.

## 4. Seu PC

```powershell
Copy-Item .env.pc.example .env.pc
```

Preencha o `.env.pc` e suba:

```powershell
docker compose --env-file .env.pc -f docker-compose.pc.yml --profile tunel up -d --build
```

Os pesos opcionais em `api/pesos/` não estão no Git: copie-os antes do `--build` em cada máquina.
Se a pilha local de desenvolvimento estiver de pé, pare-a (`docker compose down`) para não
ocupar memória em dobro.

## 5. Conferir

- `https://medidas.seudominio.com.br/api/health` responde `{"status":"ok"}`.
- No painel, crie uma loja, adicione créditos em `/admin`, cadastre um produto e use o botão de teste.
- Depois autorize o endereço da loja no painel e cole o snippet no site dela.

## Mudar para um servidor alugado

Leve o `.env.pc` e a pasta `api/pesos/`, rode o mesmo comando no servidor e desligue o do PC.
O endereço do túnel não muda, então as lojas não mexem em nada. Para a prova virtual
(GPU), use `TRYON_ENABLED=1` e acrescente `--profile tryon`.

## O que não vem junto

- Os dados do banco local não são levados ao Supabase.
- O backup do `docker-compose.prod.yml` não vale aqui: no plano grátis o Supabase não faz
  backup e pode pausar o projeto parado.
- O aviso de privacidade precisa citar Vercel, Supabase e Cloudflare como operadores;
  revise com um advogado.
