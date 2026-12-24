# Alfaiate Inteligente: diagnóstico e plano de modernização

Data: 23/12/2026. Máquina alvo: RTX 3070 (8 GB), 24 GB RAM, i5-10400F, Windows 11, tudo local.

## 0. Estado atual (24/12/2026)

**O que foi implementado difere do plano original num ponto central:** as medidas não usam o SAM 3D Body. Os pesos dele exigem pedido de acesso, então o motor é o [Anny](https://github.com/naver/anny) ajustado às silhuetas do MediaPipe (a alternativa prevista na seção 3.1).

| Fase | Situação |
|---|---|
| 0. Limpeza | Feita no ramo `v2`. Chave e fotos antigas continuam no histórico do git |
| 1. Provas de conceito | FASHN sem parser na RTX 3070: cerca de 31 s por imagem, pico de 3,6 GB de VRAM. SAM 3D Body não testado |
| 2. Medidas | Feita com Anny. Entre 4 fotos da mesma pessoa, tórax, cintura e quadril variaram até 1,6 cm |
| 3. Validação | **Parcial.** 100 silhuetas da BodyM: tórax 4,0, cintura 3,6, quadril 2,6 e coxa 6,8 cm de erro médio com frente, lado e peso (detalhes no README). Nenhuma comparação com fita métrica nem com fotos reais |
| 4. Tamanhos | Feita |
| 5. Prova virtual | Funciona; testada só com uma peça desenhada |
| 6. Produto | API, fila, widget, painel, créditos, pagamento (Mercado Pago, não testado em conta real), recuperação de senha, administração, proxy HTTPS e backup. Revisão jurídica pendente |

Como está construído e como rodar: [README](../README.md). As seções 4 e 5 abaixo registram o plano original.

## 1. Resumo

- **O projeto é comercial** (decidido em 23/12/2026). Só entram modelos e bibliotecas que permitam venda; veja a seção 3.1.
- **Recomeçar o núcleo** em vez de atualizar. O fluxo atual (OpenPose + SHAPY) usa dependências de 2021, não roda a partir do que está no repositório (faltam os pesos em `shapy/data` e o build do OpenPose) e tem erros que invalidam as medidas.
- **Medidas:** foto de frente (e de lado, opcional) + altura informada → silhueta (MediaPipe) → ajuste do Anny → medição geométrica na malha → calibração com fita métrica (pendente).
- **Prova virtual:** FASHN VTON v1.5 **sem o parser humano**, com peças fotografadas estendidas (flat-lay).
- **Tamanho:** regra separada, comparando as medidas com a tabela da loja. A imagem da prova virtual mostra aparência, **não caimento**.

## 1.1 Negócio (Virfi)

Serviço para e-commerces de moda: a loja cadastra produtos com as medidas de cada tamanho, cola um snippet no site e compra pacotes de créditos de processamento (cobrança por milheiro de imagens). O cliente da loja envia uma foto pelo botão flutuante e recebe os tamanhos com compatibilidade acima de 50%.

O modelo não é vendido, mas o serviço cobrado **é uso comercial**: as restrições da seção 3.1 valem também para SaaS.

O que isso acrescenta ao produto:

- **Prioridade:** medidas e recomendação de tamanho. A prova virtual é extra e pode vir depois.
- **Várias lojas:** contas, chave por loja, domínios permitidos no CORS, painel de produtos e tabelas de tamanho (que substituem o item 4 da seção 7).
- **Créditos:** débito por imagem processada com sucesso, saldo e histórico.
- **LGPD:** em princípio a loja é a controladora dos dados e a Virfi a operadora (confirmar em contrato).
- **Capacidade:** um PC local atende um pedido por vez e precisa ficar ligado e exposto na internet com HTTPS e autenticação. Serve para desenvolvimento e piloto.
- **Uma ou duas fotos:** o fluxo atual pede uma. Na fase 3, medir o erro com uma e com duas antes de decidir.

## 2. Diagnóstico do código atual

### Problemas que afetam o resultado

| Onde | Problema |
|---|---|
| `keypoints_and_scale.py` | Os 25 keypoints não são detectados: são calculados a partir da caixa da pessoa, e em ordem diferente da BODY_25. |
| `keypoints_and_scale.py` | A escala usa 2,4 cm entre os pontos 33 e 263 (cantos externos dos olhos), que na vida real distam perto de 9 cm. O fator calculado nem é gravado. |
| `process_pipeline_scaled.py` | `apply_real_scale_to_mesh` roda **depois** que o JSON de medidas já foi gerado, então não muda nada. Além disso usa os índices 15 e 16, que nos keypoints falsos correspondem à largura da caixa, não aos olhos. |
| Saída (`pipeline_stdout.txt`) | `under_bust` é idêntico a `chest`; `arm_length` é idêntico a `sleeve_length`; `head` = 0,05 m não é uma circunferência de cabeça. |
| `virtual_measurements.py` | Não gera `body_length`, `shoulder_width` nem `leg_length`, que aparecem na saída: o código que produziu o log não é o que está no repositório. |
| Altura | Era estimada pela rede a partir de uma foto, sem referência real. |
| `api.py` | Chama `run_pipeline()`, uma função `async`, sem `await`: o pipeline nunca executa por essa API. |

### Arquitetura

Cinco servidores Flask sobrepostos (`api.py`, `server.py`, `servidor.py`, `iterator2.py`, `flaskoso.py`); modelos recarregados a cada requisição em subprocessos; comunicação por pastas compartilhadas, limpas a cada pedido; `python3.10` e caminhos Linux fixos.

### Segurança e privacidade (resolver antes de qualquer publicação)

- `mykey.key` é uma **chave privada versionada no git**. Considere-a comprometida e não a reutilize.
- `images/` e `imag.jpg` versionam fotos de pessoas, que são dados pessoais (LGPD).
- `system-info/env_variables.txt` é um despejo do ambiente da máquina antiga.
- `server.py` e `iterator2.py` rodam Flask com `debug=True` em `0.0.0.0`; `servidor.py` ainda abre um túnel ngrok público sem autenticação.

Apagar os arquivos num commit novo **não** os remove do histórico. Para isso é preciso reescrever o histórico (`git filter-repo`) e forçar o push.

## 3. O que há de novo (e gratuito)

"Gratuito" não é o mesmo que "pode usar comercialmente". As licenças abaixo foram lidas em 23/12/2026, salvo indicação.

### Corpo e medidas

| Modelo | Licença | Uso comercial | Observação |
|---|---|---|---|
| [SAM 3D Body](https://github.com/facebookresearch/sam-3d-body) (Meta) | SAM License | Sem proibição no texto; há restrições (uso militar, sanções, indenização) | Pesos com pedido de acesso no Hugging Face |
| [MHR](https://github.com/facebookresearch/MHR) (modelo de corpo do SAM 3D) | Apache-2.0 | Sim | 45 coeficientes de identidade, 20 para o corpo |
| [Anny](https://github.com/naver/anny) (Naver) | Apache-2.0, assets CC0 | Sim (exceto a topologia SMPL-X) | Parâmetros interpretáveis; não traz função de medição documentada |
| [Multi-HMR com Anny](https://github.com/naver/multi-hmr) | Pesos **não comerciais** | Não | |
| [NLF](https://github.com/isarandi/nlf) | Código MIT, pesos só pesquisa | Não | |
| SHAPY / SMPL-X / OpenPose (atual) | Acadêmicas | Não | |

Não encontrei nenhum projeto gratuito e validado que entregue medidas de alfaiate prontas a partir de fotos. A camada de medição é nossa.

### Prova virtual

| Modelo | Licença | VRAM informada | Observação |
|---|---|---|---|
| [FASHN VTON v1.5](https://github.com/fashn-AI/fashn-vton-1.5) | Apache-2.0* | ~8 GB | Sem máscara por padrão; tops, partes de baixo e peças únicas; saída 576×864 |
| [FLUX.2 klein 4B + LoRA de try-on](https://huggingface.co/xocialize/tryon-FLUX.2-klein-4B-lora) | Apache-2.0 | Não informada; em 8 GB exige quantização GGUF | Experimental (treinada com 273 exemplos); precisa mascarar a roupa da pessoa |
| [Leffa](https://github.com/franciszzj/Leffa) | Código MIT | Não informada | Verificar a licença dos dados de treino antes de uso comercial |
| CatVTON | CC BY-NC-SA 4.0 (fonte secundária) | ~8 GB | Não comercial |

\* O pacote original **não pode ser usado comercialmente como vem**: ver abaixo.

### 3.1 Uso comercial

**O problema do FASHN.** O código carrega e executa em todo pedido o [parser humano](https://github.com/fashn-AI/fashn-human-parser), derivado do SegFormer, cuja [licença](https://github.com/NVlabs/SegFormer/blob/master/LICENSE) só permite uso não comercial ("for research or evaluation purposes only").

**A saída.** Pela leitura do código (`pipeline.py` e `preprocessing/agnostic.py`), o resultado do parser **não é usado** quando as duas condições valem:

- pessoa processada com `segmentation_free=True` (o padrão);
- peça enviada como `garment_photo_type="flat-lay"`.

Então fazemos um fork (Apache-2.0 permite) que remove o parser: sem dependência instalada e sem pesos baixados. Consequência para o produto: o catálogo precisa de **fotos da peça estendida, sem modelo vestindo**. Na fase 1, comparar as saídas com e sem parser usando a mesma semente, num ambiente de avaliação.

| Entra | Sai | Motivo da saída |
|---|---|---|
| SAM 3D Body, MHR | SHAPY, SMPL-X, OpenPose | Licenças acadêmicas |
| FASHN VTON (fork sem parser), DWPose, YOLOX | fashn-human-parser, outros SegFormer | Não comercial |
| YOLOX também como detector de pessoa | YOLOv8 | AGPL-3.0 |
| SAM 2 ou BiRefNet para silhueta (confirmar licença na fase 1) | Sapiens v1; Sapiens2 | Não comercial; a licença do 2 veta processamento biométrico |
| | Multi-HMR, NLF, CatVTON | Pesos não comerciais |
| | Leffa (suspenso) | Dados de treino não verificados |

**Pendências para revisão jurídica:**

- **FASHN:** a origem dos 18 milhões de pares de treino não é informada.
- **SAM License:** não proíbe venda, mas traz indenização à Meta, restrições de uso final e exige cumprir leis de privacidade.
- **LGPD:** fotos de corpo exigem consentimento, finalidade declarada, prazo de apagamento e exclusão a pedido. Confirmar se as medidas contam como dado sensível (biométrico).

Se o SAM 3D Body for barrado, a alternativa é otimizar o [Anny](https://github.com/naver/anny) diretamente sobre silhuetas e pontos do corpo: tudo Apache, com mais trabalho e precisão desconhecida.

## 4. Arquitetura proposta (plano original)

```
Navegador (widget)
   │  fotos + altura (peso opcional)
   ▼
FastAPI ── SQLite (pedidos, medidas, catálogo)
   │
   ▼
Fila com UM worker de GPU (um modelo na VRAM por vez)
   ├─ Medidas:  validação da foto → SAM 3D Body → MHR neutro → medição → calibração
   ├─ Tamanho:  medidas × tabela da loja (CPU)
   └─ Prova:    FASHN VTON v1.5 (sem parser)
```

### Como as medidas serão calculadas

1. **Captura guiada:** frente e lado, corpo inteiro, roupa justa, câmera na altura da cintura. Rejeitar foto cortada ou pose errada antes de processar.
2. **Distância focal** lida do EXIF, quando existir, em vez de estimada (economiza VRAM).
3. **SAM 3D Body** em cada foto; combinar os parâmetros de forma numa única identidade.
4. **Pose neutra** e escala pela altura informada.
5. **Medição na malha:** cortes por planos em alturas anatômicas fixas, perímetro do contorno (como a fita, sem entrar nas concavidades); comprimentos por caminhos entre vértices marcados.
6. **Ajuste pela silhueta** (se o erro for alto): otimizar a forma para coincidir com os contornos das duas fotos.
7. **Calibração:** correção por medida aprendida contra fita métrica.

Cada medida sai com uma margem de erro, obtida na validação.

### Ambiente

- Python 3.11 com `uv`, um ambiente por motor (medidas e prova), para isolar conflitos de dependências.
- Começar no **Windows nativo**. O SAM 3D Body não documenta Windows e usa detectron2 compilado; se travar, fornecer a caixa da pessoa por outro detector ou migrar o worker para WSL2 (definindo `memory=18GB` no `.wslconfig`).
- Pesos em `D:` (`HF_HOME=D:\modelos\hf`): o `C:` tem só 44 GB livres.
- Substituir YOLOv8 (AGPL-3.0) pelo YOLOX.

### Estrutura

```
app/            API, fila, banco
engines/body/   SAM 3D Body + medições
engines/tryon/  FASHN (fork sem parser)
sizing/         tabelas de tamanho e regras de folga
web/            widget
tests/          medições em malhas conhecidas
docs/
```

## 5. Fases (plano original)

| Fase | Entrega | Critério para seguir |
|---|---|---|
| 0. Limpeza | Ramo novo sem SHAPY/OpenPose; fotos, chave e despejos fora; `.gitignore`; registro das licenças de cada dependência | Repositório sem dados sensíveis nem código não comercial |
| 1. Provas de conceito | Scripts isolados: SAM 3D Body e FASHN sem parser na 3070 | Ambos rodam sem estourar a VRAM; tempos e picos anotados |
| 2. Medidas | Módulo de medição sobre o MHR + CLI | Mesma pessoa em fotos diferentes varia pouco (meta: ≤ 2 cm) |
| 3. Validação | 5 a 10 voluntários medidos com fita, com consentimento; calibração | Erro médio de circunferências ≤ 3 cm (meta a confirmar) |
| 4. Tamanhos | Tabelas por peça e recomendação com explicação ("cintura justa no M") | Acerto conferido com peças reais |
| 5. Prova virtual | Worker FASHN + catálogo de peças em flat-lay | Qualidade aceitável num conjunto fixo de fotos |
| 6. Produto | FastAPI, fila, widget novo, consentimento, apagamento automático das fotos, autenticação | Fluxo completo local e revisão jurídica feita |

A **fase 3 decide o projeto**. Se o erro ficar acima do aceitável, as saídas são: ajuste por silhueta, pedir peso e uma medida de referência (por exemplo, a cintura), ou otimizar o Anny diretamente sobre as silhuetas (caminho 100% Apache).

## 6. Riscos

| Risco | Mitigação |
|---|---|
| Precisão do ajuste do Anny para medidas não é comprovada | Fases 2 e 3 antes de construir interface |
| Roupa larga distorce as medidas | Instrução de captura e aviso de baixa confiança |
| 8 GB de VRAM | Um modelo por vez, precisão reduzida, sem estimador de FOV |
| Cabelo, sapatos e postura alteram a altura aparente | Altura informada como referência; fotos sem sapato |
| Prova virtual parecer promessa de caimento | Rotular como "visualização"; tamanho vem das medidas |
| Licenças | Seção 3.1; revisão jurídica antes de vender |
| Uma GPU atende um pedido por vez | Fila agora; medir tempos na fase 1 antes de prometer volume |

## 7. O que depende de você

1. Fotos de frente e de lado e medidas de fita de voluntários, com consentimento (fase 3).
2. Fotos de peças reais estendidas (flat-lay).
3. Conta no Mercado Pago, servidor, domínio e dados para o aviso de privacidade.
4. Decidir sobre a reescrita do histórico do git para remover chave e fotos.
5. Revisão jurídica das pendências da seção 3.1 e do aviso de privacidade.
6. Opcional: pedir acesso aos pesos [facebook/sam-3d-body-dinov3](https://huggingface.co/facebook/sam-3d-body-dinov3), se a validação mostrar que o motor atual não basta.
