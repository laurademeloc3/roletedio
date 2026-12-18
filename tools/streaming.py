#!/usr/bin/env python3
"""Atualiza os dados que o site tira do TMDB, com uma consulta por título do catálogo:

- site/streaming.json: em quais serviços de streaming cada título está no Brasil (dados da JustWatch);
- site/titulos.json: o título usado no Brasil, quando é diferente do que está no catálogo;
- site/fichas/NN.json: sinopse em português e caminho do cartaz, em 64 arquivos pequenos
  (a página só baixa o arquivo do título sorteado).

Os cartazes não são copiados para cá: a página os carrega direto do servidor de imagens do TMDB.
A chave vem da variável de ambiente TMDB_API_KEY (no GitHub: Settings > Secrets and variables > Actions).
Nos streamings só entram ofertas inclusas na assinatura, grátis ou grátis com anúncios. Aluguel e compra ficam de fora.
Não usa nada além da biblioteca padrão do Python.
"""
import collections
import concurrent.futures
import datetime
import gzip
import json
import os
import re
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CATALOG = os.path.join(ROOT, "site", "catalog.json")
OUT = os.path.join(ROOT, "site", "streaming.json")
TITULOS = os.path.join(ROOT, "site", "titulos.json")
FICHAS = os.path.join(ROOT, "site", "fichas")
PARTES = 64                          # em quantos arquivos as fichas são divididas (pelo número do código Q)
SINOPSE_MAX = 900                    # sinopse mais longa que isso é cortada no fim de uma frase
CARTAZ = re.compile(r"^/[A-Za-z0-9_-]{6,60}\.(?:jpg|jpeg|png|webp)$")  # só nome de arquivo, nunca um endereço
TAMANHOS = ["w185", "w342"]          # larguras de cartaz pedidas ao TMDB (tela comum e tela de alta densidade)
LOGO = os.path.join(ROOT, "site", "tmdb.svg")
IDS = os.path.join(ROOT, "tools", "tmdb_ids.json")
API_PADRAO = "https://api.themoviedb.org/3"
API = os.environ.get("TMDB_API_BASE", API_PADRAO).rstrip("/")
KEY = os.environ.get("TMDB_API_KEY", "").strip()
REGION = "BR"
KINDS = ("flatrate", "free", "ads")  # assinatura, grátis, grátis com anúncios
WORKERS, PER_SECOND = 8, 20          # bem abaixo do limite do TMDB
MIN_ANSWERED = 0.9                   # com menos respostas que isso, o arquivo anterior é mantido
PAGINA_DOS_LOGOS = "https://www.themoviedb.org/about/logos-attribution"

# o mesmo serviço aparece com nomes diferentes (plano com anúncios, canal vendido dentro de outra loja)
ALIAS = {
    "amazon prime video": "Prime Video", "apple tv": "Apple TV+", "max": "HBO Max", "claro video": "Claro tv+",
    "mubi": "MUBI", "star+": "Disney+",
}


class Fatal(Exception):
    """Erro que não adianta tentar de novo (chave recusada)."""


_lock = threading.Lock()
_next = [0.0]


def _wait():
    with _lock:
        now = time.monotonic()
        t = max(now, _next[0])
        _next[0] = t + 1.0 / PER_SECOND
    if t > now:
        time.sleep(t - now)


def get(path, **params):
    """Chama a API e devolve o JSON; None quando o TMDB não conhece o endereço (404).
    As mensagens de erro citam só o caminho, nunca o endereço completo, para a chave não ir parar no registro."""
    headers = {"Accept": "application/json", "Accept-Encoding": "gzip", "User-Agent": "roletedio (site pessoal, sem fins comerciais)"}
    if len(KEY) > 60:
        headers["Authorization"] = "Bearer " + KEY  # token de leitura (o comprido)
    else:
        params["api_key"] = KEY                     # chave curta
    url = API + path + ("?" + urllib.parse.urlencode(params) if params else "")
    for attempt in range(6):
        _wait()
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as r:
                raw = r.read()
                if (r.headers.get("Content-Encoding") or "").lower() == "gzip":
                    raw = gzip.decompress(raw)
                return json.loads(raw.decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if e.code in (401, 403):
                raise Fatal("O TMDB recusou a chave (erro %d). Confira o segredo TMDB_API_KEY." % e.code) from None
            if e.code == 429:
                try:
                    pause = float(e.headers.get("Retry-After") or 2)
                except ValueError:
                    pause = 2.0
                time.sleep(min(pause, 30) + attempt)
            elif e.code >= 500:
                time.sleep(2 + 2 * attempt)
            else:
                raise RuntimeError("erro %d em %s" % (e.code, path)) from None
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError, EOFError, ValueError):
            time.sleep(2 + 2 * attempt)
    raise RuntimeError("sem resposta em %s" % path)


def service(name):
    """Nome do serviço como a pessoa conhece: sem o sufixo de canal ou de plano com anúncios."""
    n = re.sub(r"\s+", " ", name or "").strip()
    n = re.sub(r"\s+(amazon|apple tv|roku premium)\s+channel$", "", n, flags=re.I)
    n = re.sub(r"\s+(standard\s+|basic\s+)?with\s+ads$", "", n, flags=re.I)
    n = re.sub(r"\s+(premium|essential|beta)$", "", n, flags=re.I)  # planos e versões do mesmo serviço
    n = re.sub(r"\s+plus$", "+", n, flags=re.I)                     # "MGM Plus" e "MGM+" são o mesmo
    return ALIAS.get(n.lower(), n)


def norm(s):
    """Para comparar títulos: sem acentos, sem maiúsculas, só letras e números."""
    return "".join(c for c in unicodedata.normalize("NFKD", s or "").casefold() if c.isalnum())


def clean(s):
    """Texto em uma linha só, sem caracteres de controle."""
    return re.sub(r"\s+", " ", "".join(c if c.isprintable() else " " for c in (s or ""))).strip()


def cut(s, limit=SINOPSE_MAX):
    """Sinopse comprida demais termina na última frase que cabe."""
    if len(s) <= limit:
        return s
    head = s[:limit]
    stop = max(head.rfind(". "), head.rfind("! "), head.rfind("? "))
    if stop >= limit * 0.6:
        return head[:stop + 1]
    return head[:head.rfind(" ")].rstrip(",;: ") + "…"


def ficha(rec, kind, data):
    """Título no Brasil, sinopse em português e cartaz de um título.
    Devolve None quando o registro do TMDB parece ser de outra obra (nome diferente e ano distante)."""
    tk, ok_, dk = ("title", "original_title", "release_date") if kind == "movie" else ("name", "original_name", "first_air_date")
    tr = {}
    for t in (data.get("translations") or {}).get("translations") or []:
        tr[(t.get("iso_639_1"), t.get("iso_3166_1"))] = t.get("data") or {}
    orig = clean(data.get(ok_))
    theirs = {norm(orig), norm(data.get(tk))} | {norm(d.get(tk)) for d in tr.values()}
    ours = {norm(rec.get(k)) for k in ("t", "o", "ot")}
    year = (data.get(dk) or "")[:4]
    near = year.isdigit() and isinstance(rec.get("y"), int) and abs(int(year) - rec["y"]) <= 1
    if not near and not ((theirs & ours) - {""}):
        return None
    br, pt = tr.get(("pt", "BR")), tr.get(("pt", "PT"))
    title = clean((br or {}).get(tk))  # só vale o título brasileiro escrito no TMDB; em branco, o do catálogo fica
    overview = clean((br or {}).get("overview")) or clean((pt or {}).get("overview"))
    poster = data.get("poster_path") or ""
    return {"t": title[:200], "o": cut(overview), "p": poster if isinstance(poster, str) and CARTAZ.match(poster) else ""}


def lookup(rec, ids):
    """Devolve (situação, serviços, ficha) de um título do catálogo."""
    kind, tid = ids.get(rec["id"], (None, None))
    if not tid:  # sem código do TMDB no Wikidata: procura pelo código do IMDb
        found = get("/find/" + rec["imdb"], external_source="imdb_id") if rec.get("imdb") else None
        order = ("movie", "tv") if rec["k"] == "f" else ("tv", "movie")
        for k in order:
            hits = (found or {}).get(k + "_results") or []
            if hits:
                kind, tid = k, hits[0]["id"]
                break
        if not tid:
            return "sem código", {}, None
    data = get("/%s/%d" % (kind, tid), language="pt-BR", append_to_response="watch/providers,translations")
    if data is None:
        return "não encontrado", {}, None
    here = ((data.get("watch/providers") or {}).get("results") or {}).get(REGION) or {}
    names = {}  # serviço -> True se ali o título exige assinatura; False se é grátis (com ou sem anúncios)
    for k in KINDS:
        for p in here.get(k) or []:
            s = service(p.get("provider_name"))
            if s:
                names[s] = names.get(s, False) or k == "flatrate"
    f = ficha(rec, kind, data)
    if f is None:
        tk, dk = ("title", "release_date") if kind == "movie" else ("name", "first_air_date")
        f = {"x": "%s (%s) aparece no TMDB como %s (%s)" % (rec["t"], rec.get("y"), clean(data.get(tk)) or "?", (data.get(dk) or "?")[:4])}
    return "ok", names, f


def parte(qid):
    return int(qid[1:]) % PARTES


def one_per_line(recs):
    """Um registro por linha, na ordem dos códigos: o histórico do repositório mostra só o que mudou."""
    rows = sorted(recs.items(), key=lambda kv: int(kv[0][1:]))
    return ",\n".join("%s:%s" % (json.dumps(q), json.dumps(v, ensure_ascii=False, separators=(",", ":"))) for q, v in rows)


def count_fichas():
    n = 0
    for i in range(PARTES):
        try:
            with open(os.path.join(FICHAS, "%02d.json" % i), encoding="utf-8") as fh:
                n += len(json.load(fh))
        except Exception:
            pass
    return n


def write_fichas(today, cat, extras, sizes):
    """Grava site/titulos.json e site/fichas/NN.json a partir das fichas aceitas."""
    by = {r["id"]: r for r in cat}
    titles = {q: f["t"] for q, f in extras.items() if f.get("t") and norm(f["t"]) != norm(by[q]["t"])}
    fichas = {q: [f.get("o") or "", f.get("p") or ""] for q, f in extras.items() if f.get("o") or f.get("p")}
    before = count_fichas()
    if before and len(fichas) < 0.5 * before:
        print("::warning::As fichas (sinopse e cartaz) caíram de %d para %d de uma vez. Parece erro: mantive as anteriores." % (before, len(fichas)))
        return
    os.makedirs(FICHAS, exist_ok=True)
    for i in range(PARTES):
        part = {q: v for q, v in fichas.items() if parte(q) == i}
        with open(os.path.join(FICHAS, "%02d.json" % i), "w", encoding="utf-8") as fh:
            fh.write("{\n" + one_per_line(part) + "\n}\n")
    head = json.dumps({"date": today, "source": "TMDB", "fichas": PARTES, "sizes": sizes}, ensure_ascii=False, separators=(",", ":"))
    with open(TITULOS, "w", encoding="utf-8") as fh:
        fh.write(head[:-1] + ',"titles":{\n' + one_per_line(titles) + "\n}}\n")
    n_o, n_p = sum(1 for v in fichas.values() if v[0]), sum(1 for v in fichas.values() if v[1])
    print("Gravei %s e %s: %d títulos com nome brasileiro diferente do catálogo, %d sinopses, %d cartazes." % (
        os.path.relpath(TITULOS, ROOT), os.path.relpath(FICHAS, ROOT), len(titles), n_o, n_p))
    for q in sorted(titles, key=lambda q: int(q[1:]))[:12]:
        print("  título: %s -> %s" % (by[q]["t"], titles[q]))


def poster_sizes(cfg):
    """Escolhe, entre as larguras que o TMDB oferece, a menor a partir de 180 e a menor a partir de 320."""
    have = [s for s in ((cfg or {}).get("images") or {}).get("poster_sizes") or [] if isinstance(s, str) and re.fullmatch(r"w\d{2,4}", s)]
    widths = sorted(int(s[1:]) for s in have)
    pick = [next((w for w in widths if w >= need), None) for need in (180, 320)]
    if None in pick or pick[0] == pick[1]:
        return list(TAMANHOS)
    return ["w%d" % w for w in pick]


def fetch_logo():
    """O TMDB pede que o crédito use um logo oficial: baixa uma vez, do próprio site deles."""
    if os.path.exists(LOGO) or API != API_PADRAO:
        return
    try:
        ua = {"User-Agent": "Mozilla/5.0 (roletedio; site pessoal)"}
        with urllib.request.urlopen(urllib.request.Request(PAGINA_DOS_LOGOS, headers=ua), timeout=30) as r:
            page = r.read().decode("utf-8", "replace")
        m = re.search(r"https://www\.themoviedb\.org/assets/[^\"'\s]*blue_short[^\"'\s]*\.svg", page)
        if not m:
            raise RuntimeError("logo não achado na página")
        with urllib.request.urlopen(urllib.request.Request(m.group(0), headers=ua), timeout=30) as r:
            svg = r.read()
        if b"<svg" not in svg[:600] or len(svg) > 40000 or b"<script" in svg.lower():
            raise RuntimeError("arquivo inesperado")
        with open(LOGO, "wb") as fh:
            fh.write(svg)
        print("Logo do TMDB baixado.")
    except Exception as e:  # o crédito em texto continua valendo
        print("::notice::Não consegui baixar o logo do TMDB (%s). O crédito fica só em texto." % e)


def main():
    if not KEY:
        print("::notice::Sem a chave do TMDB (segredo TMDB_API_KEY): os dados não foram atualizados.")
        return 0
    today = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=-3))).strftime("%Y-%m-%d")  # dia em Brasília
    if os.environ.get("FORCAR") != "1":
        try:
            with open(OUT, encoding="utf-8") as fh:
                prev = json.load(fh)
        except Exception:
            prev = {}
        try:
            with open(TITULOS, encoding="utf-8") as fh:
                prev_t = json.load(fh)
        except Exception:
            prev_t = {}
        if prev.get("date") == today and prev.get("titles") and prev_t.get("date") == today:
            print("::notice::Os dados do TMDB já foram conferidos hoje; pulei a busca.")
            return 0
    with open(CATALOG, encoding="utf-8") as fh:
        cat = [r for r in json.load(fh) if not r.get("off")]
    with open(IDS, encoding="utf-8") as fh:
        ids = {k: tuple(v) for k, v in json.load(fh).items()}
    try:
        cfg = get("/configuration")  # uma consulta antes de disparar milhares: chave errada aparece logo
        results, extras, odd, status, shown = {}, {}, [], collections.Counter(), 0
        with concurrent.futures.ThreadPoolExecutor(WORKERS) as ex:
            futs = {ex.submit(lookup, r, ids): r for r in cat}
            for n, f in enumerate(concurrent.futures.as_completed(futs), 1):
                r = futs[f]
                try:
                    st, names, extra = f.result()
                except Fatal:
                    raise
                except Exception as e:
                    st, names, extra = "erro", {}, None
                    if shown < 5:
                        shown += 1
                        print("  falhou: %s (%s)" % (r["t"], e))
                status[st] += 1
                if names:
                    results[r["id"]] = names
                if extra and "x" in extra:
                    odd.append(extra["x"])
                elif extra:
                    extras[r["id"]] = extra
                if n % 500 == 0:
                    print("  %d de %d títulos" % (n, len(cat)), flush=True)
    except Fatal as e:
        print("::error::%s" % e)
        return 2
    answered = len(cat) - status["erro"]
    print("Situação:", dict(status), "| com streaming no Brasil:", len(results))
    if answered < MIN_ANSWERED * len(cat):
        print("::warning::Só %d de %d consultas tiveram resposta. Mantive os dados anteriores." % (answered, len(cat)))
        return 1
    try:
        with open(OUT, encoding="utf-8") as fh:
            before = len(json.load(fh).get("titles") or {})
    except Exception:
        before = 0
    if before and len(results) < 0.5 * before:
        print("::warning::Os títulos com streaming caíram de %d para %d de uma vez. Parece erro: mantive os dados anteriores." % (before, len(results)))
        return 1
    fetch_logo()
    count = collections.Counter(s for v in results.values() for s in v)
    paid = {s for v in results.values() for s, sub in v.items() if sub}
    services = [s for s, _ in sorted(count.items(), key=lambda kv: (-kv[1], kv[0]))]
    idx = {s: i for i, s in enumerate(services)}
    out = {
        "date": today,
        "region": REGION,
        "source": "TMDB / JustWatch",
        "checked": len(cat),
        "logo": os.path.exists(LOGO),
        "services": services,
        "count": [count[s] for s in services],
        "free": [0 if s in paid else 1 for s in services],  # 1 = serviço gratuito
        "titles": {q: sorted(idx[s] for s in results[q]) for q in sorted(results)},
    }
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, separators=(",", ":"))
        fh.write("\n")
    print("Gravei %s: %d títulos em %d serviços. Os maiores: %s" % (
        os.path.relpath(OUT, ROOT), len(results), len(services), ", ".join("%s (%d)" % (s, count[s]) for s in services[:10])))
    print("Gratuitos (sem assinatura): %s" % (", ".join("%s (%d)" % (s, count[s]) for s in services if s not in paid) or "nenhum"))
    write_fichas(today, cat, extras, poster_sizes(cfg))
    if odd:
        print("::notice::%d títulos ficaram sem ficha porque o registro do TMDB parece ser de outra obra." % len(odd))
        for line in sorted(odd)[:40]:
            print("  " + line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
