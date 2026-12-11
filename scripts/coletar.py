#!/usr/bin/env python3
"""Coletor do Radar Jaguariúna.

Baixa só dados oficiais da Câmara Municipal de Jaguariúna (jaguariuna.sp.leg.br):
- vereadores e propostas pela API pública;
- presença e votações pelos relatórios do painel eletrônico anexados às atas.

Gera data/dados.json. Sai com erro (código 1) se a coleta vier incompleta ou estranha,
para o robô não publicar dados ruins.
"""
import json, os, re, subprocess, sys, time, unicodedata, urllib.request, urllib.parse
from datetime import datetime, timezone

BASE = "https://jaguariuna.sp.leg.br"
API = BASE + "/api/public/v1/jaguariuna"
UA = "RadarJaguariuna/1.0 (projeto civico; dados publicos; coleta lenta)"
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(RAIZ, "cache")
SAIDA = os.path.join(RAIZ, "data", "dados.json")
INICIO_MANDATO = "2025-01-01"
ANO_PAINEL = "2026"          # anos com relatórios do painel em texto (2025 é escaneado)
PAUSA = 1.0                  # segundos entre pedidos, para não pesar no servidor

TIPOS_PROPOSTA = {
    "INDICACAO": "indicacao", "REQUERIMENTO": "requerimento", "MOCAO": "mocao",
    "PROJETO_LEI": "projeto", "PROJETO_LEI_COMPLEMENTAR": "projeto",
    "PROJETO_DECRETO_LEGISLATIVO": "projeto", "PROJETO_RESOLUCAO": "projeto",
    "EMENDA_LEI_ORGANICA": "projeto", "EMENDA": "projeto",
}

# Nome usado no painel de votação -> slug oficial. Conferido com partido no próprio relatório.
APELIDOS = {
    "paula savioli": "ana-paula-cruz-de-oliveira-savioli",
    "ana paula espina": "ana-paula-espina-de-souza-muniz",
    "polaco": "claudio-roberto-anastacio",
    "cristiano cecon": "cristiano-jose-cecon",
    "dr. elcio": "elcio-shiyoiti-hirano",
    "geruza reis": "geruza-reis",
    "jorge fisioterapeuta": "jorge-luiz-de-souza",
    "ze muniz": "jose-muniz",
    "graca": "maria-das-gracas-hansen-albaran-dos-santos",
    "pri adabo": "priscila-aparecida-adabo",
    "rafael blanco": "rafael-da-silva-blanco",
    "rodriguinho": "rodrigo-reis-de-souza",
    "rose guerreira": "rose-guerreira",
}
# Nome completo no relatório de presença que difere do cadastro da API.
NOMES_PRESENCA = {
    "geruza melo do nascimento reis": "geruza-reis",
    "rose ferreira lopes coutinho": "rose-guerreira",
}


def norm(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", s).strip().lower()


def get(url, binario=False):
    for tentativa in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=90) as r:
                dados = r.read()
            time.sleep(PAUSA)
            return dados if binario else json.loads(dados)
        except Exception as e:
            print(f"  falha ({tentativa+1}/3) {url[:90]}: {e}", file=sys.stderr)
            time.sleep(5 * (tentativa + 1))
    raise RuntimeError(f"não consegui baixar {url}")


def lista_completa(url):
    itens, cursor = [], None
    while True:
        u = url + (("&" if "?" in url else "?") + "cursor=" + cursor if cursor else "")
        d = get(u)
        itens += d["items"]
        cursor = d.get("nextCursor")
        if not cursor:
            return itens


def ano_da_proposta(item):
    # só o número da própria proposta, no começo do título ("Indicação nº 330/2026 - ...")
    m = re.match(r"^\D{0,45}?\bn\s*[ºo°.]+\s*\d{1,4}\s*/\s*(\d{4}|\d{2})\b", item["title"], re.I)
    if m:
        a = m.group(1)
        return a if len(a) == 4 else "20" + a
    return (item.get("publishedAt") or "")[:4]


def pdf_texto(url, nome):
    os.makedirs(CACHE, exist_ok=True)
    caminho_txt = os.path.join(CACHE, nome + ".txt")
    if os.path.exists(caminho_txt):
        return open(caminho_txt, encoding="utf-8").read()
    pdf = get(url, binario=True)
    caminho_pdf = os.path.join(CACHE, nome + ".pdf")
    open(caminho_pdf, "wb").write(pdf)
    txt = subprocess.run(["pdftotext", "-layout", caminho_pdf, "-"],
                         capture_output=True, text=True).stdout
    os.remove(caminho_pdf)
    open(caminho_txt, "w", encoding="utf-8").write(txt)
    return txt


# ---------- leitura dos relatórios do painel ----------

def ler_presenca(txt, slug_por_nome):
    """Primeira chamada do relatório de presenças. Retorna {slug: status}."""
    chamada = re.split(r"Chamada nr\.", txt)
    if len(chamada) < 2:
        return None
    bloco = chamada[1]
    res = {}
    for m in re.finditer(r"^[ \t]*\d+[ \t]+(.+?)[ \t]{2,}(\S+)[ \t]+\d+[ \t]+([A-Za-zÇçÃãÉéÍí ]+?)[ \t]*(\d\d:\d\d:\d\d)?[ \t]*$", bloco, re.M):
        nome, status = m.group(1), m.group(3).strip()
        n = norm(nome)
        slug = NOMES_PRESENCA.get(n) or slug_por_nome.get(n)
        if not slug:
            raise RuntimeError(f"nome desconhecido no relatório de presença: {nome!r}")
        res[slug] = "presente" if status.upper() == "PRESENTE" else ("ausente" if status.upper() == "AUSENTE" else status.lower())
    tot = re.search(r"Habilitados:\s*(\d+)\s*-\s*Presentes:\s*(\d+)\s*-\s*Ausentes:\s*(\d+)", bloco)
    if not tot:
        raise RuntimeError("relatório de presença sem totais")
    if len(res) != int(tot.group(1)):
        raise RuntimeError(f"presença: li {len(res)} nomes, relatório tem {tot.group(1)} habilitados")
    if True:
        pres = sum(1 for s in res.values() if s == "presente")
        if pres != int(tot.group(2)):
            raise RuntimeError(f"presença não fecha: contei {pres}, relatório diz {tot.group(2)}")
    return res


VOTO = {"S": "sim", "N": "nao", "A": "abstencao"}


def limpa_coluna(linha):
    return re.sub(r"\s{3,}(SIM|NÃO|ABST\.|VOTOS|Quorum|Presentes|Ausentes)\s+\S+\s*$", "", linha).strip()


def ler_votacoes(txt):
    votacoes = []
    for bloco in re.split(r"RELATÓRIO DE VOTAÇÃO", txt)[1:]:
        def campo(rotulo, ate):
            m = re.search(rotulo + r"\s*\n(.*?)\n\s*" + ate, bloco, re.S)
            if not m:
                return ""
            linhas = [limpa_coluna(l) for l in m.group(1).splitlines()]
            return " ".join(l for l in linhas if l).strip()
        desc = campo("Descrição", r"(SIM|Proponente)")
        prop = re.search(r"Proponente[^\n]*\n(.*)", bloco)
        proponente = limpa_coluna(prop.group(1)) if prop else ""
        ementa = campo("Ementa", "(Quorum|Inicio votação)")
        secreta = re.search(r"^\s*\d+\s+\d+\s+\d+\s+\d+\s+([SN])\s+(\S+)", bloco, re.M)
        n = lambda r: int(m.group(1)) if (m := re.search(r + r"\s+(\d+)", bloco)) else None
        resultado = re.search(r"\b(APROVADO|REJEITADO)\b", bloco)
        ini = re.search(r"Inicio votação.*\n\s*(\d\d:\d\d:\d\d)", bloco)
        votos = {}
        for m in re.finditer(r"^(\S.*?)[ \t]{2,}([A-Z]{2,12})[ \t]+(?:\S{1,3}[ \t]+)?(\d\d:\d\d:\d\d)[ \t]+(S|N|A|\.\.\.)[ \t]*(.*)$", bloco.split("Parlamentar", 1)[-1], re.M):
            apelido = norm(m.group(1))
            slug = APELIDOS.get(apelido)
            if not slug:
                raise RuntimeError(f"apelido desconhecido no relatório de votação: {m.group(1)!r}")
            v = m.group(4)
            votos[slug] = VOTO.get(v, "nao_votou_presidente" if "NÃO VOTA" in m.group(5) else "sem_voto")
        sim, nao, abst = n("SIM"), n("NÃO"), n("ABST.")
        if secreta and secreta.group(1) == "S":
            votos = {}
        elif sim is not None and votos:
            if sum(v == "sim" for v in votos.values()) != sim or sum(v == "nao" for v in votos.values()) != (nao or 0):
                raise RuntimeError(f"votação não fecha em '{desc[:60]}': lista {votos}, placar SIM {sim} NÃO {nao}")
        votacoes.append({
            "inicio": ini.group(1) if ini else None,
            "descricao": desc, "proponente": proponente, "ementa": ementa,
            "secreta": bool(secreta and secreta.group(1) == "S"),
            "tipo": secreta.group(2) if secreta else "",
            "sim": sim, "nao": nao, "abstencao": abst,
            "resultado": resultado.group(1) if resultado else None,
            "votos": votos,
        })
    return votacoes


def main():
    print("1/4 vereadores")
    vereadores = get(API + "/vereadores")["items"]
    if len(vereadores) != 13:
        raise RuntimeError(f"esperava 13 vereadores, vieram {len(vereadores)}")
    slug_por_nome = {norm(v["name"]): v["slug"] for v in vereadores}

    print("2/4 propostas por vereador")
    propostas = {}
    for v in vereadores:
        itens = lista_completa(f"{API}/publications?autor={v['slug']}&limit=1000")
        lst = []
        for i in itens:
            cat = TIPOS_PROPOSTA.get(i["type"])
            if not cat or (i.get("publishedAt") or "") < INICIO_MANDATO or ano_da_proposta(i) < INICIO_MANDATO[:4]:
                continue
            lst.append({
                "id": i["id"], "tipo": i["tipo"], "cat": cat, "numero": i.get("numero"),
                "ano": ano_da_proposta(i), "data": (i.get("publishedAt") or "")[:10],
                "titulo": i["title"], "resumo": i.get("summary") or "", "url": i["url"],
            })
        propostas[v["slug"]] = sorted(lst, key=lambda x: x["data"], reverse=True)
        print(f"   {v['slug']}: {len(itens)} no total, {len(lst)} propostas no mandato")

    print("3/4 atas e relatórios do painel")
    atas = lista_completa(API + "/publications?type=ATA&limit=1000")
    sessoes = []
    for a in atas:
        if ANO_PAINEL not in a["title"] or "Sess" not in a["title"]:
            continue
        m = re.search(r"(\d{2})/(\d{2})/(\d{4})", a["title"])
        data = f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else (a.get("publishedAt") or "")[:10]
        if not data.startswith(ANO_PAINEL):
            continue
        presenca, votacoes = None, []
        for anexo in a.get("attachments", []):
            if anexo.get("mimeType") != "application/pdf" or anexo.get("sizeBytes", 0) > 3_000_000:
                continue  # o arquivo grande é a ata escaneada inteira
            txt = pdf_texto(anexo["url"], anexo["id"])
            if "RELATÓRIO DE PRESENÇAS" in txt and "Chamada Regimental" in txt and presenca is None:
                presenca = ler_presenca(txt, slug_por_nome)
            elif "RELATÓRIO DE VOTAÇÃO" in txt:
                votacoes += ler_votacoes(txt)
        vistas, unicas = set(), []
        for v in votacoes:
            chave = (v["descricao"], v["inicio"], json.dumps(v["votos"], sort_keys=True))
            if chave not in vistas:
                vistas.add(chave); unicas.append(v)
        votacoes = unicas
        sessoes.append({
            "titulo": re.sub(r"\s+", " ", a["title"]).strip(), "data": data, "url": a["url"],
            "tipo": "Extraordinária" if "Extraordin" in a["title"] else ("Solene" if "Solene" in a["title"] else "Ordinária"),
            "presenca": presenca, "votacoes": votacoes,
        })
        print(f"   {data} {a['title'][:45]}: presença {'ok' if presenca else '—'}, {len(votacoes)} votações")
    sessoes.sort(key=lambda s: s["data"], reverse=True)

    print("4/4 checagens finais")
    if len(sessoes) < 20:
        raise RuntimeError(f"poucas sessões de {ANO_PAINEL}: {len(sessoes)}")
    if sum(1 for s in sessoes if s["presenca"]) < 10:
        raise RuntimeError("poucos relatórios de presença lidos")
    if sum(len(p) for p in propostas.values()) < 1000:
        raise RuntimeError("poucas propostas no mandato")

    os.makedirs(os.path.dirname(SAIDA), exist_ok=True)
    json.dump({
        "gerado_em": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "fonte": BASE, "inicio_mandato": INICIO_MANDATO, "ano_painel": ANO_PAINEL,
        "vereadores": [{
            "slug": v["slug"], "nome": v["name"], "partido": v["partido"],
            "email": v["email"] if (v.get("email") or "").endswith("@jaguariuna.sp.leg.br") else None,
            "ficha": f"{BASE}/jaguariuna/vereadores/{v['slug']}",
            "fonte_propostas": f"{BASE}/jaguariuna/vereadores/{v['slug']}",
        } for v in vereadores],
        "propostas": propostas, "sessoes": sessoes,
    }, open(SAIDA, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("ok ->", SAIDA)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print("ERRO:", e, file=sys.stderr)
        sys.exit(1)
