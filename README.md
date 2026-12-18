# Roletédio

Roleta contra o tédio de escolher o que assistir: sorteia filmes e séries bem avaliados, com 1 em cada 4 sugestões nacional.
Projeto pessoal, sem fins comerciais.

## O que tem aqui

- `site/`: a página que vai ao ar (`index.html`), o catálogo (`catalog.json`), os dados que vêm do TMDB (ver abaixo), o logo do TMDB para o crédito (`tmdb.svg`) e as fontes.
- `site/cinema/`: versão de teste do visual novo (cinema antigo), no endereço `/roletedio/cinema/`. Usa os mesmos dados da pasta `site/` e só tem a página e as fontes dela.
- `tools/streaming.py`: rotina que consulta o TMDB e regrava os dados dele.
- `tools/tmdb_ids.json`: código de cada título no TMDB.
- `.github/workflows/site.yml`: publica o site a cada mudança e atualiza os streamings toda segunda-feira.

## Como a atualização funciona

1. Toda segunda-feira o GitHub roda `tools/streaming.py`.
2. A rotina faz uma consulta ao TMDB por título e grava:
   - `site/streaming.json`: em quais serviços cada título está no Brasil (incluso na assinatura, grátis ou grátis com anúncios);
   - `site/titulos.json`: o título usado no Brasil, quando é diferente do que está no catálogo;
   - `site/fichas/00.json` a `63.json`: sinopse em português e nome do arquivo do cartaz. A página só baixa o arquivo do título sorteado.
3. Os arquivos novos são guardados no repositório e o site é publicado de novo.

Os cartazes não ficam guardados aqui: a página carrega cada um direto do servidor de imagens do TMDB (`image.tmdb.org`), na hora do sorteio.

A chave do TMDB fica em Settings > Secrets and variables > Actions, com o nome `TMDB_API_KEY`. Ela nunca aparece nos arquivos.
Para atualizar fora de hora: aba Actions > "Atualizar e publicar o site" > Run workflow.

## Dados e créditos

- Catálogo, notas e prêmios: [Wikidata](https://www.wikidata.org) (domínio público, CC0).
- Disponibilidade nos streamings: [JustWatch](https://www.justwatch.com/br), via API do TMDB.
- Títulos no Brasil, sinopses e cartazes: [TMDB](https://www.themoviedb.org/). O uso gratuito da API vale só para projetos sem fins comerciais.
- Este site usa a API do TMDB, mas não é endossado nem certificado pelo TMDB. O arquivo `site/tmdb.svg` é o logo oficial deles ("Alt short", baixado da [página de logos do TMDB](https://www.themoviedb.org/about/logos-attribution)), usado só no crédito do rodapé e sem alteração.
- Fontes Bodoni Moda e Inter (`site/fonts/OFL.txt`) e, na versão de teste, Rye e Oswald (`site/cinema/fonts/OFL.txt`), todas sob a licença SIL Open Font License 1.1.

Quem usa o site não tem cadastro: giros e listas ficam guardados só no aparelho da pessoa.
