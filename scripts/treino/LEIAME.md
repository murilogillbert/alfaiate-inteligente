# Experimento: rede treinada em corpos sintéticos

**Não faz parte do produto.** `gerar.py` cria corpos com o Anny (silhuetas de frente e de lado)
e `treinar.py` treina uma rede que lê o contorno inteiro e devolve as medidas. Só usa dados
sintéticos, sem bases com licença não comercial.

No teste com 87 pessoas da BodyM (só avaliação interna), a melhor variante da rede, somada ao
ajuste e à fórmula, deu 3,19 cm de erro médio; o ajuste com mais níveis do contorno deu
3,11 cm sem ela. Por isso ficou de fora.

Também não passaram dos 3,11 cm: aprender só a diferença em relação à fórmula (3,13), ruído
forte no treino (3,15), imitar erros de recorte (3,22), aproximar a população sintética da
ANSUR (3,23) e combinações disso.

Para retomar, o que ainda difere das fotos reais: mãos, ombros e cabeça. O próximo ganho
provável depende de fotos reais com medidas de fita, não de mais treino sintético.

```
docker run --rm --cpus 4 --memory 4g -v "${PWD}/api/app:/srv/app:ro" -v "${PWD}/scripts/treino:/treino:ro" -v "${PWD}/data/treino:/saida" virfi-api python /treino/gerar.py /saida/lotes 24000 4
docker run --rm --cpus 4 --memory 3g -v "${PWD}/api/app:/srv/app:ro" -v "${PWD}/scripts/treino:/treino:ro" -v "${PWD}/data/treino:/saida" virfi-api python /treino/treinar.py /saida/lotes /saida/rede.npz
```
