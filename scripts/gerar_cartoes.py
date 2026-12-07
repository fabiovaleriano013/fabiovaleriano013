"""Gera os cartões de estatísticas do README do perfil (profile/*.svg).

Roda na GitHub Action diária, usando apenas a biblioteca padrão do Python
e a API REST do GitHub.

Variáveis de ambiente:
    GH_USER     usuário do GitHub (padrão: fabiovaleriano013)
    GH_TOKEN    token de acesso (na Action: secrets.GITHUB_TOKEN)
    EXCLUIR     repositórios ignorados, separados por vírgula
    REPOS       lista fixa de repositórios (opcional; senão busca todos os públicos)
"""

import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone
from xml.sax.saxutils import escape

USER = os.environ.get("GH_USER", "fabiovaleriano013")
TOKEN = os.environ.get("GH_TOKEN", "")
EXCLUIR = {r.strip().lower() for r in os.environ.get("EXCLUIR", "").split(",") if r.strip()}
API = "https://api.github.com"
SAIDA = os.path.join(os.path.dirname(__file__), "..", "profile")

CORES_LINGUAGENS = {
    "Python": "#3776ab", "HTML": "#e34f26", "CSS": "#663399", "JavaScript": "#f1e05a",
    "C++": "#f34b7d", "C": "#555555", "TypeScript": "#3178c6", "Shell": "#89e051",
    "Dockerfile": "#384d54", "Makefile": "#427819",
}
EXTENSOES = {
    ".py": "Python", ".html": "HTML", ".htm": "HTML", ".css": "CSS", ".scss": "CSS",
    ".js": "JavaScript", ".ts": "TypeScript", ".c": "C", ".h": "C", ".cpp": "C++",
    ".hpp": "C++", ".ino": "C++", ".sh": "Shell",
}
IGNORAR = ("venv/", ".venv/", "env/", ".env/", "node_modules/", "site-packages/", "migrations/", ".min.")
FONTE = "'Segoe UI', Ubuntu, 'Helvetica Neue', Arial, sans-serif"


def get(path):
    req = urllib.request.Request(API + path, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": USER,
        **({"Authorization": f"Bearer {TOKEN}"} if TOKEN else {}),
    })
    with urllib.request.urlopen(req) as resp:
        return json.load(resp)


def paginar(path):
    itens, pagina = [], 1
    while True:
        sep = "&" if "?" in path else "?"
        lote = get(f"{path}{sep}per_page=100&page={pagina}")
        itens.extend(lote)
        if len(lote) < 100:
            return itens
        pagina += 1


def coletar():
    if os.environ.get("REPOS"):
        repos = [get(f"/repos/{USER}/{r.strip()}") for r in os.environ["REPOS"].split(",")]
    else:
        repos = [r for r in paginar(f"/users/{USER}/repos?type=owner") if not r["private"]]
    repos = [r for r in repos if not r["fork"] and r["name"].lower() not in EXCLUIR]

    linguagens, estrelas, commits = {}, 0, 0
    for repo in repos:
        nome = repo["full_name"]
        estrelas += repo["stargazers_count"]
        # Conta pelos arquivos atuais do repositório (ignora dependências e código gerado)
        try:
            arvore = get(f"/repos/{nome}/git/trees/{repo['default_branch']}?recursive=1")
        except urllib.error.HTTPError:  # repositório vazio
            arvore = {"tree": []}
        for item in arvore["tree"]:
            caminho = item["path"].lower()
            ext = os.path.splitext(caminho)[1]
            if item["type"] == "blob" and ext in EXTENSOES and not any(p in caminho for p in IGNORAR):
                lang = EXTENSOES[ext]
                linguagens[lang] = linguagens.get(lang, 0) + item.get("size", 0)
        try:
            commits += len(paginar(f"/repos/{nome}/commits?author={USER}"))
        except urllib.error.HTTPError:  # repositório vazio
            pass
    return {"repos": len(repos), "estrelas": estrelas, "commits": commits, "linguagens": linguagens}


def cartao(largura, altura, titulo, corpo):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{largura}" height="{altura}" viewBox="0 0 {largura} {altura}" role="img" aria-label="{escape(titulo)}">
  <rect x="0.5" y="0.5" width="{largura - 1}" height="{altura - 1}" rx="12" fill="#07170e" stroke="#1c6b3c"/>
  <circle cx="24" cy="30" r="5" fill="#4ade80"/>
  <text x="38" y="36" font-family="{FONTE}" font-size="17" font-weight="700" fill="#bbf7d0">{escape(titulo)}</text>
{corpo}
</svg>
"""


def cartao_resumo(d):
    atualizado = datetime.now(timezone.utc).strftime("%d/%m/%Y")
    itens = [("Repositórios públicos", d["repos"]), ("Commits nos meus repositórios", d["commits"]),
             ("Linguagens usadas", len(d["linguagens"]))]
    if d["estrelas"]:
        itens.append(("Estrelas recebidas", d["estrelas"]))
    linhas = []
    for i, (rotulo, valor) in enumerate(itens):
        y = 74 + i * 30
        linhas.append(
            f'  <text x="24" y="{y}" font-family="{FONTE}" font-size="14" fill="#a7c4b2">{escape(rotulo)}</text>\n'
            f'  <text x="356" y="{y}" text-anchor="end" font-family="{FONTE}" font-size="15" font-weight="700" fill="#f0fdf4">{valor}</text>'
        )
    linhas.append(f'  <text x="24" y="182" font-family="{FONTE}" font-size="11" fill="#4b7a5e">atualizado em {atualizado}</text>')
    return cartao(380, 200, "Resumo do GitHub", "\n".join(linhas))


def cartao_linguagens(d, maximo=6):
    total = sum(d["linguagens"].values()) or 1
    top = sorted(d["linguagens"].items(), key=lambda x: -x[1])[:maximo]
    partes, x = [], 24
    for lang, qtd in top:
        w = 332 * qtd / total
        partes.append(f'  <rect x="{x:.1f}" y="56" width="{w:.1f}" height="10" fill="{CORES_LINGUAGENS.get(lang, "#4ade80")}"/>')
        x += w
    barra = (f'  <clipPath id="barra"><rect x="24" y="56" width="332" height="10" rx="5"/></clipPath>\n'
             f'  <rect x="24" y="56" width="332" height="10" rx="5" fill="#123222"/>\n'
             f'  <g clip-path="url(#barra)">\n' + "\n".join(partes) + "\n  </g>")
    legenda = []
    for i, (lang, qtd) in enumerate(top):
        col, lin = i % 2, i // 2
        lx, ly = 24 + col * 170, 98 + lin * 28
        legenda.append(
            f'  <circle cx="{lx + 5}" cy="{ly - 5}" r="5" fill="{CORES_LINGUAGENS.get(lang, "#4ade80")}"/>\n'
            f'  <text x="{lx + 16}" y="{ly}" font-family="{FONTE}" font-size="13" fill="#d1fae5">{escape(lang)} '
            f'<tspan fill="#6b9c7f">{100 * qtd / total:.1f}%</tspan></text>'
        )
    return cartao(380, 200, "Linguagens nos repositórios", barra + "\n" + "\n".join(legenda))


def main():
    dados = coletar()
    os.makedirs(SAIDA, exist_ok=True)
    with open(os.path.join(SAIDA, "stats.svg"), "w", encoding="utf-8") as f:
        f.write(cartao_resumo(dados))
    with open(os.path.join(SAIDA, "top-langs.svg"), "w", encoding="utf-8") as f:
        f.write(cartao_linguagens(dados))
    print(json.dumps({k: v for k, v in dados.items()}, ensure_ascii=False))


if __name__ == "__main__":
    main()
