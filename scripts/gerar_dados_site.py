#!/usr/bin/env python3
"""Transforma data/dados.json (coleta bruta) em site/dados.json (o que a página mostra)."""
import json, os, collections as C

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
d = json.load(open(os.path.join(RAIZ, "data", "dados.json"), encoding="utf-8"))

# Nome usado no painel eletrônico da Câmara (como aparece nas votações).
APELIDO = {
    "ana-paula-cruz-de-oliveira-savioli": "Paula Savioli",
    "ana-paula-espina-de-souza-muniz": "Ana Paula Espina",
    "claudio-roberto-anastacio": "Polaco",
    "cristiano-jose-cecon": "Cristiano Cecon",
    "elcio-shiyoiti-hirano": "Dr. Elcio",
    "geruza-reis": "Geruza Reis",
    "jorge-luiz-de-souza": "Jorge Fisioterapeuta",
    "jose-muniz": "Zé Muniz",
    "maria-das-gracas-hansen-albaran-dos-santos": "Graça",
    "priscila-aparecida-adabo": "Pri Adabo",
    "rafael-da-silva-blanco": "Rafael Blanco",
    "rodrigo-reis-de-souza": "Rodriguinho",
    "rose-guerreira": "Rose Guerreira",
}

sessoes = d["sessoes"]
nominais = [(s, v) for s in sessoes for v in s["votacoes"] if v["votos"]]

props = {}          # id -> [cat, data, titulo, resumo, url]
autores = C.defaultdict(list)
ver = []
for v in d["vereadores"]:
    sl = v["slug"]
    for p in d["propostas"][sl]:
        props[p["id"]] = [p["cat"], p["data"], p["titulo"], p["resumo"], p["url"]]
        autores[p["id"]].append(sl)

    aus = []
    for s in sessoes:
        st = (s["presenca"] or {}).get(sl)
        if st and st != "presente":
            votou = any(sl in x["votos"] and x["votos"][sl] != "sem_voto" for x in s["votacoes"])
            aus.append({"data": s["data"], "sessao": s["titulo"], "url": s["url"], "votouDepois": votou})
    com_pres = [s for s in sessoes if s["presenca"] and sl in s["presenca"]]

    cont = C.Counter()
    for s, x in nominais:
        cont[x["votos"].get(sl, "sem_voto")] += 1

    ver.append({
        "slug": sl, "nome": v["nome"], "apelido": APELIDO[sl], "partido": v["partido"],
        "email": v["email"], "ficha": v["ficha"],
        "pres": {"sessoes": len(com_pres), "presente": len(com_pres) - len(aus), "aus": aus},
        "votos": {"total": len(nominais), "sim": cont["sim"], "nao": cont["nao"],
                  "abst": cont["abstencao"], "sem": cont["sem_voto"], "presid": cont["nao_votou_presidente"]},
        "props": [p["id"] for p in d["propostas"][sl]],
    })

divididas = []
for s, x in nominais:
    if (x["nao"] or 0) + (x["abstencao"] or 0) > 0:
        divididas.append({
            "data": s["data"], "sessao": s["titulo"], "url": s["url"],
            "desc": x["descricao"], "ementa": x["ementa"], "proponente": x["proponente"],
            "sim": x["sim"], "nao": x["nao"], "abst": x["abstencao"], "res": x["resultado"],
            "votos": x["votos"],
        })

saida = {
    "geradoEm": d["gerado_em"], "fonte": d["fonte"], "inicioMandato": d["inicio_mandato"],
    "anoPainel": d["ano_painel"],
    "totais": {
        "sessoes": len(sessoes), "votacoes": sum(len(s["votacoes"]) for s in sessoes),
        "nominais": len(nominais), "secretas": sum(v["secreta"] for s in sessoes for v in s["votacoes"]),
        "divididas": len(divididas), "propostas": len(props),
        "semVotacaoTexto": [s["data"] for s in sessoes if not s["votacoes"]],
    },
    "vereadores": ver, "propostas": props,
    "coautoria": {k: v for k, v in autores.items() if len(v) > 1},
    "divididas": divididas,
    "sessoes": [{"data": s["data"], "titulo": s["titulo"], "url": s["url"], "tipo": s["tipo"],
                 "votacoes": len(s["votacoes"])} for s in sessoes],
}
os.makedirs(os.path.join(RAIZ, "site"), exist_ok=True)
caminho = os.path.join(RAIZ, "site", "dados.json")
json.dump(saida, open(caminho, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
print("ok ->", caminho, os.path.getsize(caminho) // 1024, "KB;", len(props), "propostas,", len(divididas), "votações divididas")
