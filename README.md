# Roletédio

Roleta contra o tédio de escolher o que assistir: sorteia filmes e séries bem avaliados, com 1 em cada 4 sugestões nacional.
Projeto pessoal, sem fins comerciais.

## O que tem aqui

- `site/`: a página que vai ao ar (`index.html`), o catálogo em duas partes (`catalog.json`, do Wikidata, e `catalog-tmdb.json`, direto do TMDB), os outros dados que vêm do TMDB (ver abaixo), o logo do TMDB para o crédito (`tmdb.svg`) e as fontes.
- `site/cinema/`: endereço usado para testar o visual atual antes de ele ir para a página principal. Hoje só redireciona para ela.
- `tools/streaming.py`: rotina que consulta o TMDB e regrava os dados dele.
- `tools/novos.py`: regras dos títulos que entram no catálogo direto do TMDB (nota mínima, votos mínimos e de onde são colhidos).
- `tools/tmdb_ids.json`: código de cada título no TMDB.
- `.github/workflows/site.yml`: publica o site a cada mudança e atualiza os streamings toda segunda-feira.

## Como a atualização funciona

1. Toda segunda-feira o GitHub roda `tools/streaming.py`.
2. A rotina primeiro colhe no TMDB os títulos que ainda não estão no catálogo, pelas regras de `tools/novos.py`: nota do público de 6,5 para cima e um mínimo de votos, entre os mais conhecidos, os lançamentos dos últimos anos, as séries e uma parte reservada à variedade (outras línguas e países, décadas antigas, documentários, animação).
3. Depois faz uma consulta ao TMDB por título e grava:
   - `site/catalog-tmdb.json`: os títulos colhidos, com a nota do TMDB. Quem já entrou só sai do sorteio se a nota cair abaixo de 6,3, e mesmo assim o nome fica guardado para as listas de quem usa o site;
   - `site/streaming.json`: em quais serviços cada título está no Brasil (incluso na assinatura, grátis ou grátis com anúncios);
   - `site/titulos.json`: o título usado no Brasil, quando é diferente do que está no catálogo do Wikidata;
   - `site/fichas/00.json` a `127.json`: sinopse em português, nome do arquivo do cartaz e código do trailer no YouTube. A página só baixa o arquivo do título sorteado.
4. Os arquivos novos são guardados no repositório e o site é publicado de novo.

Os cartazes não ficam guardados aqui: a página carrega cada um direto do servidor de imagens do TMDB (`image.tmdb.org`), na hora do sorteio.

A chave do TMDB fica em Settings > Secrets and variables > Actions, com o nome `TMDB_API_KEY`. Ela nunca aparece nos arquivos.
Para atualizar fora de hora: aba Actions > "Atualizar e publicar o site" > Run workflow.

## Dados e créditos

- Primeira parte do catálogo, com notas e prêmios: [Wikidata](https://www.wikidata.org) (domínio público, CC0).
- Segunda parte do catálogo, com a nota do público: [TMDB](https://www.themoviedb.org/).
- Disponibilidade nos streamings: [JustWatch](https://www.justwatch.com/br), via API do TMDB.
- Títulos no Brasil, sinopses, cartazes e trailers (o link abre o vídeo no YouTube): [TMDB](https://www.themoviedb.org/). O uso gratuito da API vale só para projetos sem fins comerciais.
- Este site usa a API do TMDB, mas não é endossado nem certificado pelo TMDB. O arquivo `site/tmdb.svg` é o logo oficial deles ("Alt short", baixado da [página de logos do TMDB](https://www.themoviedb.org/about/logos-attribution)), usado só no crédito do rodapé e sem alteração.
- Fontes Rye e Oswald, sob a licença SIL Open Font License 1.1 (`site/fonts/OFL.txt`).
- Som do giro (a bolinha rolando e batendo nas casas e um projetor de cinema ao fundo): criado na hora pelo navegador, dentro da própria página. Não há arquivo de áudio nem gravação de terceiros.

Quem usa o site não tem cadastro: giros e listas ficam guardados só no aparelho da pessoa.
