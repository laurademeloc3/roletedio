#!/usr/bin/env python3
"""Atualiza site/streaming.json: em quais serviços de streaming cada título do catálogo está no Brasil.

Fonte: API do TMDB, com dados de disponibilidade fornecidos pela JustWatch.
A chave vem da variável de ambiente TMDB_API_KEY (no GitHub: Settings > Secrets and variables > Actions).
Só entram ofertas inclusas na assinatura, grátis ou grátis com anúncios. Aluguel e compra ficam de fora.
Não usa nada além da biblioteca padrão do Python.
"""
import collections
import concurrent.futures
import datetime
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CATALOG = os.path.join(ROOT, "site", "catalog.json")
OUT = os.path.join(ROOT, "site", "streaming.json")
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
    headers = {"Accept": "application/json", "User-Agent": "roletedio (site pessoal, sem fins comerciais)"}
    if len(KEY) > 60:
        headers["Authorization"] = "Bearer " + KEY  # token de leitura (o comprido)
    else:
        params["api_key"] = KEY                     # chave curta
    url = API + path + ("?" + urllib.parse.urlencode(params) if params else "")
    for attempt in range(6):
        _wait()
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as r:
                return json.load(r)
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
        except (urllib.error.URLError, TimeoutError, ConnectionError, json.JSONDecodeError):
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


def lookup(rec, ids):
    """Devolve (situação, serviços) de um título do catálogo."""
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
            return "sem código", {}
    data = get("/%s/%d/watch/providers" % (kind, tid))
    if data is None:
        return "não encontrado", {}
    here = (data.get("results") or {}).get(REGION) or {}
    names = {}  # serviço -> True se ali o título exige assinatura; False se é grátis (com ou sem anúncios)
    for k in KINDS:
        for p in here.get(k) or []:
            s = service(p.get("provider_name"))
            if s:
                names[s] = names.get(s, False) or k == "flatrate"
    return "ok", names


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
        print("::notice::Sem a chave do TMDB (segredo TMDB_API_KEY): os streamings não foram atualizados.")
        return 0
    today = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=-3))).strftime("%Y-%m-%d")  # dia em Brasília
    if os.environ.get("FORCAR") != "1":
        try:
            with open(OUT, encoding="utf-8") as fh:
                prev = json.load(fh)
        except Exception:
            prev = {}
        if prev.get("date") == today and prev.get("titles"):
            print("::notice::Os streamings já foram conferidos hoje; pulei a busca.")
            return 0
    with open(CATALOG, encoding="utf-8") as fh:
        cat = [r for r in json.load(fh) if not r.get("off")]
    with open(IDS, encoding="utf-8") as fh:
        ids = {k: tuple(v) for k, v in json.load(fh).items()}
    try:
        get("/configuration")  # uma consulta antes de disparar milhares: chave errada aparece logo
        results, status, shown = {}, collections.Counter(), 0
        with concurrent.futures.ThreadPoolExecutor(WORKERS) as ex:
            futs = {ex.submit(lookup, r, ids): r for r in cat}
            for n, f in enumerate(concurrent.futures.as_completed(futs), 1):
                r = futs[f]
                try:
                    st, names = f.result()
                except Fatal:
                    raise
                except Exception as e:
                    st, names = "erro", {}
                    if shown < 5:
                        shown += 1
                        print("  falhou: %s (%s)" % (r["t"], e))
                status[st] += 1
                if names:
                    results[r["id"]] = names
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
    return 0


if __name__ == "__main__":
    sys.exit(main())
