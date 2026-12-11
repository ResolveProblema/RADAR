# Radar Jaguariúna

O que cada vereador de Jaguariúna-SP faz — presença, propostas e votos — só com dados oficiais da Câmara Municipal ([jaguariuna.sp.leg.br](https://jaguariuna.sp.leg.br)).

Site: https://resolveproblema.github.io/RADAR/

## Como funciona

- `scripts/coletar.py` baixa os dados oficiais: vereadores e propostas pela API pública da Câmara; presença e votos pelos relatórios do painel eletrônico anexados às atas. Confere cada número (presença com os totais do relatório, votos com o placar oficial). Se algo não bater, para com erro e nada é publicado.
- `scripts/gerar_dados_site.py` monta `site/dados.json`, que a página `site/index.html` lê.
- `.github/workflows/atualizar-e-publicar.yml` roda tudo todo dia de madrugada e publica no GitHub Pages. Se a coleta falhar, o site fica com a última versão boa.

## Regras

Só dado oficial. A mesma regra para todos os vereadores. Sem nota nem opinião. Só contato público. Dado ausente não é falta.

Baseado no manual "Como criar o Radar da sua cidade" (radarptlandia.org).
