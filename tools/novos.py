#!/usr/bin/env python3
"""Títulos que entram no catálogo direto do TMDB (os outros vêm do Wikidata e ficam em site/catalog.json).

Critério: nota média do público no TMDB de 6,5 para cima, com um mínimo de votos que muda de fatia para fatia.
As fatias dizem de onde os títulos são colhidos: os mais conhecidos, os lançamentos dos últimos anos, as séries
e uma parte reservada à variedade (outras línguas e países, décadas antigas, documentários, animação).
Em cada fatia entram os mais votados, até o limite de páginas (20 títulos por página).

Este arquivo só escolhe e descreve os títulos; quem conversa com o TMDB e grava os arquivos é tools/streaming.py.
Não usa nada além da biblioteca padrão do Python.
"""
import concurrent.futures
import re
import unicodedata

NOTA_MIN = 6.5       # nota mínima para entrar
NOTA_SAIDA = 6.3     # quem já entrou só sai do sorteio se cair abaixo disso (evita o entra-e-sai de quem está na risca)
DURACAO_MIN = 60     # filme mais curto que isso (em minutos) não entra
TV_FORA = {10762, 10763, 10764, 10766, 10767}       # infantil, jornal, reality, novela, programa de auditório
TV_TIPOS = {"Scripted", "Miniseries", "Documentary"}  # roteirizada, minissérie, documental
EPISODIOS_MAX = 60   # série com atores que passa disso por temporada é novela ou programa diário, e fica de fora
FAMILIA = 10751      # gênero "família": filme infantil com menos de FAMILIA_VOTOS votos não entra (os grandes desenhos têm milhares)
FAMILIA_VOTOS = 300
# Peso no sorteio. A nota entra "amortecida": com poucos votos a média vale menos e é puxada para MEDIA
# (é o cálculo que os sites de cinema usam nas listas de melhores). Depois vem a fama:
# os muito conhecidos pesam menos (a chance de já ter visto é grande) e os de pouquíssimos votos também (nota pouco confiável).
# CONFIANCA alta de propósito: lançamento e título de fã-clube costumam estrear com nota inflada por poucas centenas de votos.
MEDIA, CONFIANCA = 6.8, 400
FATOR = {0: 0.4, 1: 0.7, 2: 0.7}
FATOR_POUCOS_VOTOS = 0.5
FAIXAS = {"br": (1000, 200, 60), "movie": (10000, 2000, 300), "tv": (3000, 700, 150)}  # votos: muito conhecido, conhecido, poucos

# códigos de gênero da página, na ordem em que aparecem no catálogo
ORDEM = ["doc", "an", "te", "su", "cr", "fc", "fa", "aa", "ro", "co", "mu", "hi", "dr"]
GENEROS = {
    28: ["aa"], 12: ["aa"], 16: ["an"], 35: ["co"], 80: ["cr"], 99: ["doc"], 18: ["dr"], 14: ["fa"], 36: ["hi"], 27: ["te"],
    10402: ["mu"], 9648: ["su"], 10749: ["ro"], 878: ["fc"], 53: ["su"], 10752: ["aa", "hi"], 37: ["aa"],
    10759: ["aa"], 10765: ["fc", "fa"], 10768: ["hi"],
}

# nome do país em português, como no resto do catálogo
PAISES = {
    "AD": "Andorra", "AE": "Emirados Árabes Unidos", "AF": "Afeganistão", "AL": "Albânia", "AM": "Armênia", "AO": "Angola",
    "AR": "Argentina", "AT": "Áustria", "AU": "Austrália", "AW": "Aruba", "AZ": "Azerbaijão", "BA": "Bósnia e Herzegovina",
    "BB": "Barbados", "BD": "Bangladesh", "BE": "Bélgica", "BF": "Burquina Fasso", "BG": "Bulgária", "BH": "Bahrein",
    "BI": "Burundi", "BJ": "Benim", "BN": "Brunei", "BO": "Bolívia", "BR": "Brasil", "BS": "Bahamas", "BT": "Butão",
    "BW": "Botsuana", "BY": "Belarus", "BZ": "Belize", "CA": "Canadá", "CD": "República Democrática do Congo",
    "CF": "República Centro-Africana", "CG": "Congo", "CH": "Suíça", "CI": "Costa do Marfim", "CL": "Chile", "CM": "Camarões",
    "CN": "China", "CO": "Colômbia", "CR": "Costa Rica", "CS": "Sérvia e Montenegro", "CU": "Cuba", "CV": "Cabo Verde",
    "CY": "Chipre", "CZ": "República Tcheca", "DE": "Alemanha", "DJ": "Djibuti", "DK": "Dinamarca", "DO": "República Dominicana",
    "DZ": "Argélia", "EC": "Equador", "EE": "Estônia", "EG": "Egito", "ER": "Eritreia", "ES": "Espanha", "ET": "Etiópia",
    "FI": "Finlândia", "FJ": "Fiji", "FO": "Ilhas Faroé", "FR": "França", "GA": "Gabão", "GB": "Reino Unido", "GE": "Geórgia",
    "GH": "Gana", "GL": "Groenlândia", "GM": "Gâmbia", "GN": "Guiné", "GQ": "Guiné Equatorial", "GR": "Grécia", "GT": "Guatemala",
    "GW": "Guiné-Bissau", "GY": "Guiana", "HK": "Hong Kong", "HN": "Honduras", "HR": "Croácia", "HT": "Haiti", "HU": "Hungria",
    "ID": "Indonésia", "IE": "Irlanda", "IL": "Israel", "IN": "Índia", "IQ": "Iraque", "IR": "Irã", "IS": "Islândia", "IT": "Itália",
    "JM": "Jamaica", "JO": "Jordânia", "JP": "Japão", "KE": "Quênia", "KG": "Quirguistão", "KH": "Camboja", "KP": "Coreia do Norte",
    "KR": "Coreia do Sul", "KW": "Kuwait", "KZ": "Cazaquistão", "LA": "Laos", "LB": "Líbano", "LI": "Liechtenstein", "LK": "Sri Lanka",
    "LR": "Libéria", "LS": "Lesoto", "LT": "Lituânia", "LU": "Luxemburgo", "LV": "Letônia", "LY": "Líbia", "MA": "Marrocos",
    "MC": "Mônaco", "MD": "Moldávia", "ME": "Montenegro", "MG": "Madagascar", "MK": "Macedônia do Norte", "ML": "Mali",
    "MM": "Mianmar", "MN": "Mongólia", "MO": "Macau", "MR": "Mauritânia", "MT": "Malta", "MU": "Maurício", "MW": "Malawi",
    "MX": "México", "MY": "Malásia", "MZ": "Moçambique", "NA": "Namíbia", "NE": "Níger", "NG": "Nigéria", "NI": "Nicarágua",
    "NL": "Países Baixos", "NO": "Noruega", "NP": "Nepal", "NZ": "Nova Zelândia", "OM": "Omã", "PA": "Panamá", "PE": "Peru",
    "PG": "Papua-Nova Guiné", "PH": "Filipinas", "PK": "Paquistão", "PL": "Polônia", "PR": "Porto Rico", "PS": "Palestina",
    "PT": "Portugal", "PY": "Paraguai", "QA": "Catar", "RO": "Romênia", "RS": "Sérvia", "RU": "Rússia", "RW": "Ruanda",
    "SA": "Arábia Saudita", "SD": "Sudão", "SE": "Suécia", "SG": "Singapura", "SI": "Eslovênia", "SK": "Eslováquia",
    "SL": "Serra Leoa", "SN": "Senegal", "SO": "Somália", "SR": "Suriname", "ST": "São Tomé e Príncipe", "SU": "União Soviética",
    "SV": "El Salvador", "SY": "Síria", "SZ": "Essuatíni", "TD": "Chade", "TG": "Togo", "TH": "Tailândia", "TJ": "Tadjiquistão",
    "TL": "Timor-Leste", "TM": "Turcomenistão", "TN": "Tunísia", "TR": "Turquia", "TT": "Trinidad e Tobago", "TW": "Taiwan",
    "TZ": "Tanzânia", "UA": "Ucrânia", "UG": "Uganda", "US": "Estados Unidos", "UY": "Uruguai", "UZ": "Uzbequistão",
    "VE": "Venezuela", "VN": "Vietnã", "XC": "Tchecoslováquia", "XG": "Alemanha", "XK": "Kosovo", "YE": "Iêmen", "YU": "Iugoslávia",
    "ZA": "África do Sul", "ZM": "Zâmbia", "ZW": "Zimbábue",
}


def fatias(ano):
    """Lista de (tipo, nome, votos mínimos, páginas, filtros). Cada página traz 20 títulos, do mais votado para o menos."""
    lista = []

    def f(tipo, nome, votos, paginas, **filtros):
        lista.append((tipo, nome, votos, paginas, filtros))

    desde = "%d-01-01" % (ano - 3)

    # ---- filmes ----
    f("movie", "mais conhecidos", 2000, 100)
    f("movie", "lançamentos", 150, 30, **{"primary_release_date.gte": desde})
    for dec, votos, pag in ((1920, 150, 2), (1930, 200, 3), (1940, 200, 4), (1950, 300, 5), (1960, 300, 5),
                            (1970, 300, 6), (1980, 300, 6), (1990, 300, 6), (2000, 300, 6)):
        f("movie", "anos %d" % dec, votos, pag, **{"primary_release_date.gte": "%d-01-01" % dec, "primary_release_date.lte": "%d-12-31" % (dec + 9)})
    for nome, genero, votos, pag in (("documentários", 99, 100, 8), ("animação", 16, 300, 10), ("terror", 27, 300, 10),
                                     ("ficção científica", 878, 300, 8), ("comédia", 35, 300, 10), ("romance", 10749, 300, 8),
                                     ("música", 10402, 200, 3), ("faroeste", 37, 200, 2)):
        f("movie", nome, votos, pag, with_genres=str(genero))
    f("movie", "Brasil", 30, 18, with_origin_country="BR")
    for lingua, votos, pag in (("es", 120, 10), ("fr", 150, 10), ("it", 120, 7), ("de", 120, 5), ("ja", 150, 10), ("ko", 120, 8),
                               ("zh", 80, 4), ("cn", 80, 3), ("hi", 100, 3), ("ta", 80, 1), ("te", 80, 1), ("ml", 60, 1),
                               ("ru", 100, 4), ("sv", 80, 3), ("da", 80, 3), ("no", 60, 2), ("fi", 50, 1), ("is", 30, 1),
                               ("nl", 60, 2), ("pl", 80, 3), ("cs", 50, 2), ("hu", 40, 1), ("ro", 40, 1), ("sr", 40, 1),
                               ("el", 40, 1), ("tr", 80, 3), ("fa", 50, 3), ("ar", 30, 2), ("he", 40, 2), ("th", 60, 2),
                               ("id", 60, 2), ("vi", 30, 1), ("tl", 30, 1), ("uk", 40, 1), ("bn", 40, 1)):
        f("movie", "língua " + lingua, votos, pag, with_original_language=lingua)
    for pais, votos, pag in (("PT", 30, 2), ("AR", 50, 5), ("MX", 50, 5), ("CL", 30, 2), ("CO", 30, 2), ("PE", 20, 1), ("UY", 20, 1),
                             ("CU", 20, 1), ("ZA", 30, 1), ("NG", 20, 1), ("SN", 15, 1), ("EG", 20, 1), ("MA", 20, 1), ("TN", 20, 1),
                             ("DZ", 20, 1), ("GB", 500, 6), ("CA", 300, 3), ("AU", 200, 3), ("IE", 150, 2), ("NZ", 150, 1)):
        f("movie", "país " + pais, votos, pag, with_origin_country=pais)

    # ---- séries ----
    f("tv", "mais conhecidas", 400, 40)
    f("tv", "lançamentos", 80, 15, **{"first_air_date.gte": desde})
    f("tv", "antes de 2000", 150, 4, **{"first_air_date.lte": "1999-12-31"})
    f("tv", "minisséries", 80, 8, with_type="2")
    f("tv", "documentais", 50, 4, with_genres="99")
    f("tv", "Brasil", 10, 6, with_origin_country="BR")
    for lingua, votos, pag in (("es", 60, 5), ("ko", 80, 6), ("ja", 120, 6), ("fr", 50, 3), ("de", 50, 3), ("it", 50, 2), ("tr", 50, 2),
                               ("zh", 40, 2), ("da", 40, 1), ("sv", 40, 1), ("no", 40, 1), ("nl", 30, 1), ("pl", 30, 1), ("he", 25, 1),
                               ("hi", 30, 1), ("th", 40, 1)):
        f("tv", "língua " + lingua, votos, pag, with_original_language=lingua)
    for pais, votos, pag in (("PT", 15, 1), ("GB", 150, 5), ("AR", 30, 1), ("MX", 30, 1), ("CO", 30, 1)):
        f("tv", "país " + pais, votos, pag, with_origin_country=pais)
    return lista


def clean(s):
    """Texto em uma linha só, sem caracteres de controle."""
    return re.sub(r"\s+", " ", "".join(c if c.isprintable() else " " for c in (s if isinstance(s, str) else ""))).strip()


def norm(s):
    """Para comparar títulos: sem acentos, sem maiúsculas, só letras e números."""
    return "".join(c for c in unicodedata.normalize("NFKD", s if isinstance(s, str) else "").casefold() if c.isalnum())


def ident(tipo, tid):
    """Código do título na página: M + número para filme, T + número para série (os do Wikidata começam com Q)."""
    return ("M" if tipo == "movie" else "T") + str(int(tid))


def num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else 0


def ano_de(data):
    y = (data if isinstance(data, str) else "")[:4]
    return int(y) if y.isdigit() and 1880 <= int(y) <= 2100 else None


def candidato(tipo, r, votos):
    """Um resultado da busca que serve vira candidato; o resto (nota baixa, poucos votos, gênero fora) é descartado aqui."""
    if not isinstance(r, dict) or not isinstance(r.get("id"), int) or r["id"] <= 0 or r.get("adult"):
        return None
    if num(r.get("vote_average")) < NOTA_MIN or num(r.get("vote_count")) < votos:
        return None
    if tipo == "tv" and TV_FORA & {g for g in r.get("genre_ids") or [] if isinstance(g, int)}:
        return None
    tk, ok_, dk = ("title", "original_title", "release_date") if tipo == "movie" else ("name", "original_name", "first_air_date")
    t, o, y = clean(r.get(tk)), clean(r.get(ok_)), ano_de(r.get(dk))
    if not (t or o) or not y:
        return None
    return {"k": tipo, "id": r["id"], "t": t or o, "o": o, "y": y, "n": int(num(r.get("vote_count")))}


def pagina(get, tipo, votos, filtros, n):
    p = {"language": "pt-BR", "sort_by": "vote_count.desc", "include_adult": "false", "vote_average.gte": NOTA_MIN, "vote_count.gte": votos, "page": n}
    if tipo == "movie":
        p.update({"include_video": "false", "with_runtime.gte": DURACAO_MIN})
    else:
        p["without_genres"] = ",".join(str(g) for g in sorted(TV_FORA))
    p.update(filtros)
    return get("/discover/" + tipo, **p)


def colher(get, fatia):
    """Percorre as páginas de uma fatia e devolve os candidatos, do mais votado para o menos."""
    tipo, _nome, votos, paginas, filtros = fatia
    achados = []
    for n in range(1, paginas + 1):
        d = pagina(get, tipo, votos, filtros, n) or {}
        res = d.get("results") if isinstance(d.get("results"), list) else []
        for r in res:
            c = candidato(tipo, r, votos)
            if c:
                achados.append(c)
        if not res or n >= int(num(d.get("total_pages"))):
            break
    return achados


def descobrir(get, ano, fatal=(), workers=8):
    """Colhe os candidatos de todas as fatias. Devolve ({(tipo, número): candidato}, [(tipo, nome, achados, inéditos ou None se falhou)]).
    Uma fatia que falha é pulada; erro de chave (fatal) interrompe tudo."""
    lista = fatias(ano)
    cands, resumo = {}, []
    with concurrent.futures.ThreadPoolExecutor(workers) as ex:
        futs = [ex.submit(colher, get, f) for f in lista]
        for f, fut in zip(lista, futs):  # na ordem da lista: cada título fica com a primeira fatia que o trouxe
            try:
                achados = fut.result()
            except fatal:
                raise
            except Exception:
                resumo.append((f[0], f[1], 0, None))
                continue
            ineditos = 0
            for c in achados:
                key = (c["k"], c["id"])
                if key not in cands:
                    cands[key] = dict(c, fatia=f[1])
                    ineditos += 1
            resumo.append((f[0], f[1], len(achados), ineditos))
    return cands, resumo


def nomes(tipo, data, antes=None):
    """(título para o Brasil, título em inglês se for outro, título original se for outro)."""
    tk, ok_ = ("title", "original_title") if tipo == "movie" else ("name", "original_name")
    lingua, orig = data.get("original_language"), clean(data.get(ok_))[:200]
    lista = (data.get("translations") or {}).get("translations")
    if not isinstance(lista, list) or not lista:
        # resposta sem as traduções (falha do TMDB): quem já estava no arquivo fica com os nomes que tinha;
        # em título novo, vale o nome que veio na resposta, pedido em português do Brasil
        if antes and not antes.get("off") and antes.get("t"):
            return antes["t"], antes.get("o", ""), antes.get("ot", "")
        t = clean(data.get(tk))[:200] or orig
        return t, "", (orig if orig and norm(orig) != norm(t) else "")
    tr = {}
    for t in lista:
        if isinstance(t, dict):
            tr.setdefault((t.get("iso_639_1"), t.get("iso_3166_1")), t.get("data") if isinstance(t.get("data"), dict) else {})
    br = clean(tr.get(("pt", "BR"), {}).get(tk))[:200]
    pt = clean(tr.get(("pt", "PT"), {}).get(tk))[:200]
    en = clean(tr.get(("en", "US"), {}).get(tk)) or next((clean(d.get(tk)) for (l, _), d in sorted(tr.items(), key=str) if l == "en" and clean(d.get(tk))), "")
    en = (en or (orig if lingua == "en" else ""))[:200]
    t = br or (orig if lingua == "pt" else "") or pt or en or clean(data.get(tk))[:200] or orig
    o = en if en and norm(en) != norm(t) else ""
    ot = orig if orig and lingua != "en" and norm(orig) not in (norm(t), norm(o)) else ""
    return t, o, ot


def poucos_votos(tipo, br, votos):
    """A nota vem de pouca gente? A página avisa isso ao lado da nota."""
    return votos < FAIXAS["br" if br else tipo][2]


def peso(tipo, br, nota, votos):
    """(faixa de fama, peso no sorteio). Faixa 0 = muito conhecido, 1 = conhecido, 2 = pouco conhecido.
    O peso vai de 0,05 a 0,7, em passos de 0,05 (assim o arquivo não muda toda semana por causa de meia dúzia de votos)."""
    alto, medio, poucos = FAIXAS["br" if br else tipo]
    faixa = 0 if votos >= alto else 1 if votos >= medio else 2
    amortecida = (votos * nota + CONFIANCA * MEDIA) / (votos + CONFIANCA)
    qualidade = max(0.2, min(1.0, (amortecida - 6.0) / 2.0))
    fator = FATOR_POUCOS_VOTOS if votos < poucos else FATOR[faixa]
    return faixa, max(1, int(fator * qualidade * 20 + 0.5)) / 20


def registro(tipo, tid, data, antes=None):
    """Monta o registro de catálogo a partir dos detalhes do TMDB (antes = registro que já estava no arquivo, se havia).
    Devolve (registro ou None, motivo da recusa, nota, votos)."""
    nota, votos = float(num(data.get("vote_average"))), int(num(data.get("vote_count")))
    if data.get("adult"):
        return None, "conteúdo adulto", nota, votos
    generos = [g.get("id") for g in data.get("genres") or [] if isinstance(g, dict)]
    if tipo == "tv":
        if TV_FORA & set(generos):
            return None, "infantil, novela, reality ou auditório", nota, votos
        if data.get("type") not in TV_TIPOS:
            return None, "tipo de programa fora do recorte", nota, votos
        episodios, temporadas = int(num(data.get("number_of_episodes"))), int(num(data.get("number_of_seasons")))
        if 16 not in generos and episodios / max(1, temporadas) > EPISODIOS_MAX:
            return None, "novela ou programa diário", nota, votos
    elif FAMILIA in generos and votos < FAMILIA_VOTOS:
        return None, "infantil pouco conhecido", nota, votos
    t, o, ot = nomes(tipo, data, antes)
    y = ano_de(data.get("release_date" if tipo == "movie" else "first_air_date"))
    if not t or not y:
        return None, "sem título ou sem ano", nota, votos
    m = None
    if tipo == "movie":
        m = int(num(data.get("runtime"))) or None
        if m and m < DURACAO_MIN:
            return None, "curta-metragem", nota, votos
        equipe = (data.get("credits") or {}).get("crew") or []
        gente = [clean(c.get("name")) for c in equipe if isinstance(c, dict) and c.get("job") == "Director"]
        paises = [c for c in data.get("origin_country") or [] if isinstance(c, str)]
        paises += [c.get("iso_3166_1") for c in data.get("production_countries") or [] if isinstance(c, dict)]
        imdb = data.get("imdb_id")
        k = "f"
    else:
        tempos = sorted(int(x) for x in data.get("episode_run_time") or [] if 0 < num(x) < 400)
        m = tempos[len(tempos) // 2] if tempos else (int(num((data.get("last_episode_to_air") or {}).get("runtime"))) or None)
        gente = [clean(c.get("name")) for c in data.get("created_by") or [] if isinstance(c, dict)]
        paises = [c for c in data.get("origin_country") or [] if isinstance(c, str)]
        paises += [c.get("iso_3166_1") for c in data.get("production_countries") or [] if isinstance(c, dict)]
        imdb = (data.get("external_ids") or {}).get("imdb_id")
        k = "m" if data.get("type") == "Miniseries" else "s"
    codigos = list(dict.fromkeys(c for c in paises if isinstance(c, str) and c))
    br = "BR" in codigos and (set(codigos) == {"BR"} or data.get("original_language") == "pt")
    cs = list(dict.fromkeys(PAISES[c] for c in codigos if c in PAISES))[:4]
    if br:
        cs = ["Brasil"] + [c for c in cs if c != "Brasil"]
    achados = {c for g in generos for c in GENEROS.get(g, [])}
    rec = {"id": ident(tipo, tid), "t": t, "y": y, "k": k, "g": [c for c in ORDEM if c in achados]}
    if o:
        rec["o"] = o
    if m:
        rec["m"] = m
    gente = list(dict.fromkeys(g[:80] for g in gente if g))[:3]
    if gente:
        rec["p"] = gente
    rec["tm"] = round(nota, 1)
    if poucos_votos(tipo, br, votos):
        rec["pv"] = 1
    if isinstance(imdb, str) and re.fullmatch(r"tt\d{6,10}", imdb):
        rec["imdb"] = imdb
    rec["c"] = cs
    if ot:
        rec["ot"] = ot
    if br:
        rec["br"] = 1
    if tipo == "tv":
        s = int(num(data.get("number_of_seasons")))
        if s and k == "s":
            rec["s"] = s
        fim = ano_de(data.get("last_air_date"))
        if fim and data.get("status") in ("Ended", "Canceled"):
            rec["end"] = fim
    rec["f"], rec["w"] = peso(tipo, br, nota, votos)
    return rec, "", nota, votos


def apagado(rec):
    """Título que já esteve no catálogo e saiu do sorteio: fica só o bastante para as listas salvas mostrarem o nome."""
    out = {"id": rec["id"], "t": rec.get("t") or "?", "y": rec.get("y") or 0, "k": rec.get("k") or "f", "off": 1}
    if rec.get("o"):
        out["o"] = rec["o"]
    return out
