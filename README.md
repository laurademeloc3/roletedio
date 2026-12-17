# Roletédio

Roleta contra o tédio de escolher o que assistir: sorteia filmes e séries bem avaliados, com 1 em cada 4 sugestões nacional.
Projeto pessoal, sem fins comerciais.

## O que tem aqui

- `site/`: a página que vai ao ar (`index.html`), o catálogo (`catalog.json`), os streamings de cada título (`streaming.json`), o logo do TMDB para o crédito (`tmdb.svg`) e as fontes.
- `tools/streaming.py`: rotina que consulta o TMDB e regrava `site/streaming.json`.
- `tools/tmdb_ids.json`: código de cada título no TMDB.
- `.github/workflows/site.yml`: publica o site a cada mudança e atualiza os streamings toda segunda-feira.

## Como a atualização funciona

1. Toda segunda-feira o GitHub roda `tools/streaming.py`.
2. A rotina pergunta ao TMDB em quais serviços cada título está no Brasil (incluso na assinatura, grátis ou grátis com anúncios).
3. O arquivo novo é guardado no repositório e o site é publicado de novo.

A chave do TMDB fica em Settings > Secrets and variables > Actions, com o nome `TMDB_API_KEY`. Ela nunca aparece nos arquivos.
Para atualizar fora de hora: aba Actions > "Atualizar e publicar o site" > Run workflow.

## Dados e créditos

- Catálogo, notas e prêmios: [Wikidata](https://www.wikidata.org) (domínio público, CC0).
- Disponibilidade nos streamings: [JustWatch](https://www.justwatch.com/br), via API do TMDB.
- Este site usa a API do TMDB, mas não é endossado nem certificado pelo TMDB. O arquivo `site/tmdb.svg` é o logo oficial deles ("Alt short", baixado da [página de logos do TMDB](https://www.themoviedb.org/about/logos-attribution)), usado só no crédito do rodapé e sem alteração.
- Fontes Bodoni Moda e Inter, sob a licença SIL Open Font License 1.1 (`site/fonts/OFL.txt`).

Quem usa o site não tem cadastro: giros e listas ficam guardados só no aparelho da pessoa.
