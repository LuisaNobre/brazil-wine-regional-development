"""Indicadores e seção editorial de emprego, a partir dos agregados RAIS locais."""
from html import escape
import importlib.util
import json
import math
import sys
from pathlib import Path

import duckdb

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from vinhos_rs.export.state_reference import CAPITALS, reference

ROOT = Path(__file__).resolve().parents[3]
SITE = ROOT / "site"
DATA = SITE / "public/data/analise-economica"
GROUPS = [
    {"id": "uva", "nome": "Cultivo de uva", "cnae": "0132-6/00"},
    {"id": "vinho", "nome": "Fabricação de vinho", "cnae": "1112-7/00"},
    {"id": "alojamento", "nome": "Alojamento", "cnae": "Divisão 55"},
    {"id": "alimentacao", "nome": "Alimentação", "cnae": "Divisão 56"},
    {"id": "agencias", "nome": "Agências de viagens e operadores turísticos", "cnae": "Divisão 79"},
]


def home_module():
    spec = importlib.util.spec_from_file_location("economic_home", Path(__file__).with_name("economic_home.py"))
    home = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(home)
    return home


def calculate(exclude_capital=False):
    manifest = json.loads((ROOT / "artifacts/rais_2025/cache_manifest.json").read_text(encoding="utf-8"))
    places = [f["properties"] for f in json.loads((DATA / "polos-mapa.geojson").read_text(encoding="utf-8"))["features"]]
    references = json.loads((SITE / "public/data/municipios-indicadores.json").read_text(encoding="utf-8"))["records"]
    coverage = {uf: {"disponivel": source["status"] == "disponivel", "status": source["status"]}
                for source in manifest["fontes"].values() for uf in source["ufs"]}
    con = duckdb.connect()
    con.read_parquet(str(ROOT / "artifacts/processed/rais_2025_municipio_cnae.parquet")).create_view("rais")
    totals = con.sql("SELECT uf,codigo_municipio_6,sum(vinculos_ativos)::BIGINT FROM rais GROUP BY uf,codigo_municipio_6").fetchall()
    local_totals = {(uf, code): n for uf, code, n in totals}
    state_totals = {}
    for uf, code, n in totals:
        if exclude_capital and uf in CAPITALS and code == CAPITALS[uf]["codigo_ibge"][:6]:
            continue
        state_totals[uf] = state_totals.get(uf, 0) + n
    con.execute("""CREATE VIEW grupos AS SELECT *, CASE
       WHEN cnae_subclasse='0132600' OR (cnae_subclasse IS NULL AND cnae_classe='01326') THEN 'uva'
       WHEN cnae_subclasse='1112700' OR (cnae_subclasse IS NULL AND cnae_classe='11127') THEN 'vinho'
       WHEN left(cnae_classe,2)='55' THEN 'alojamento'
       WHEN left(cnae_classe,2)='56' THEN 'alimentacao'
       WHEN left(cnae_classe,2)='79' THEN 'agencias' END AS grupo FROM rais""")
    grouped = con.sql("""SELECT uf,codigo_municipio_6,grupo,sum(vinculos_ativos)::BIGINT,
                       sum(remuneracoes_validas)::BIGINT,sum(remuneracao_soma)::DOUBLE
                       FROM grupos WHERE grupo IS NOT NULL GROUP BY uf,codigo_municipio_6,grupo""").fetchall()
    local = {(uf, code, group): (n, valid, pay) for uf, code, group, n, valid, pay in grouped}
    statewide = {}
    for uf, code, group, n, valid, pay in grouped:
        if exclude_capital and uf in CAPITALS and code == CAPITALS[uf]["codigo_ibge"][:6]:
            continue
        old = statewide.get((uf, group), (0, 0, 0.0))
        statewide[(uf, group)] = (old[0] + n, old[1] + valid, old[2] + pay)
    # População mais recente com cobertura completa por UF; Idese já publicado,
    # depois a aproximação PIB/PIB per capita de 2023, já processada.
    populations = {}
    population_meta = {}
    for uf in sorted({r["uf"] for r in places}):
        members = [r for r in references if r["uf"] == uf]
        years = sorted({y for r in members for y in r["valores"].get("populacao", {})}, reverse=True)
        year = next((y for y in years if all(r["valores"].get("populacao", {}).get(y) is not None and r["valores"]["populacao"][y] > 0 for r in members)), None)
        if year:
            for r in members:
                populations[r["codigo_ibge"]] = float(r["valores"]["populacao"][year])
            population_meta[uf] = {"ano": int(year), "fonte": "Base Idese", "aproximada": False,
                                   "habitantes": math.fsum(populations[r["codigo_ibge"]] for r in members)}
        else:
            pop = con.execute("""SELECT codigo_ibge,pib::DOUBLE/pib_per_capita::DOUBLE
                  FROM read_parquet(?) WHERE ano=2023 AND sigla_uf=? AND pib>0 AND pib_per_capita>0""",
                              [str(ROOT / "artifacts/processed/pib_municipios.parquet"), uf]).fetchall()
            assert len(pop) == len(members), (uf, len(pop), len(members))
            populations.update(dict(pop))
            population_meta[uf] = {"ano": 2023, "fonte": "IBGE — PIB municipal / PIB per capita", "aproximada": True,
                                   "habitantes": math.fsum(n for _, n in pop)}
    if exclude_capital:
        for uf, meta in population_meta.items():
            meta["habitantes"] -= populations[CAPITALS[uf]["codigo_ibge"]]
            assert meta["habitantes"] > 0
    def indicators(counts, total, population, available, state_share=None):
        n, valid, pay = counts if available else (None, None, None)
        share = 100 * n / total if available and total and total > 0 else None
        return {"vinculos": n, "por_mil_habitantes": 1000 * n / population if available and population and population > 0 else None,
                "remuneracao_media": pay / valid if available and valid and valid > 0 else None,
                "remuneracoes_validas": valid, "participacao_pct": share,
                "ql": share / state_share if share is not None and state_share is not None and state_share > 0 else None}
    states = {}
    for uf, pop in population_meta.items():
        available = coverage.get(uf, {}).get("disponivel", False)
        total = state_totals.get(uf, 0) if available else None
        states[uf] = {"uf": uf, "disponivel": available, "total_vinculos": total, "populacao": pop,
                      "atividades": {g["id"]: indicators(statewide.get((uf, g["id"]), (0, 0, 0)), total, pop["habitantes"], available) for g in GROUPS}}
    municipalities = []
    for place in places:
        code, uf = place["codigo_ibge"], place["uf"]
        available = states[uf]["disponivel"]
        total = local_totals.get((uf, code[:6]), 0) if available else None
        values = {g["id"]: indicators(local.get((uf, code[:6], g["id"]), (0, 0, 0)), total,
                    populations.get(code), available, states[uf]["atividades"][g["id"]]["participacao_pct"]) for g in GROUPS}
        municipalities.append({"codigo_ibge": code, "municipio": place["municipio"], "uf": uf,
                               "disponivel": available, "total_vinculos": total, "populacao": populations.get(code),
                               "ano_populacao": population_meta[uf]["ano"], "atividades": values})
    con.close()
    return {"ano": 2025, "fonte": "Ministério do Trabalho e Emprego — RAIS 2025",
            "unidade": "Vínculos empregatícios ativos em 31/12/2025; não trabalhadores únicos",
            "remuneracao": "Média mensal nominal do vínculo (Vl Rem Média Nom), somente valores positivos e finitos",
            "ql": "Participação da atividade no emprego formal municipal total / participação da atividade no emprego formal total dos municípios da referência estadual selecionada",
            "referencia": reference(exclude_capital),
            "atividades": GROUPS, "cobertura": coverage, "estados": states, "municipios": municipalities,
            "vinculos_sul_sem_uf": manifest["fontes"].get("SUL", {}).get("sem_uf", 0)}


def render(payload, fmt, fragments=False):
    rows = payload["municipios"]
    known = [r for r in rows if r["disponivel"]]
    no_data = [r for r in rows if not r["disponivel"]]
    options = "".join(f'<option value="{g["id"]}"{" selected" if g["id"] == "vinho" else ""}>{escape(g["nome"])}</option>' for g in GROUPS)
    headers = "".join(f'<th scope="col">{escape(g["nome"])}</th>' for g in GROUPS)
    heat = []
    for r in rows:
        cells = []
        for g in GROUPS:
            value = r["atividades"][g["id"]]["ql"]
            if value is None:
                cls, text, title = "ql-missing", "—", "Sem informação RAIS disponível" if not r["disponivel"] else "QL não definido: referência de emprego igual a zero"
            else:
                cls = "ql-low" if value <= 1 else "ql-one" if value <= 2 else "ql-two" if value <= 5 else "ql-three" if value <= 10 else "ql-high"
                text = fmt(value, 2)
                title = f'QL {text}; {r["atividades"][g["id"]]["vinculos"]} vínculos ativos'
            cells.append(f'<td class="{cls}" title="{escape(title)}">{text}</td>')
        heat.append(f'<tr><th scope="row">{escape(r["municipio"])} <span>· {r["uf"]}</span></th>{"".join(cells)}</tr>')
    def specialized(group):
        return [r for r in known if r["atividades"][group]["ql"] is not None and r["atividades"][group]["ql"] > 1]
    def top(group):
        valid = [r for r in known if r["atividades"][group]["por_mil_habitantes"] is not None]
        return max(valid, key=lambda r: r["atividades"][group]["por_mil_habitantes"]) if valid else None
    lodging, food = specialized("alojamento"), specialized("alimentacao")
    reading = f'<p class="prose">Entre os <strong>{len(known)} polos com dados disponíveis</strong>, {len(lodging)} apresentam especialização relativa em alojamento e {len(food)} em alimentação. A concentração de vinícolas, portanto, não corresponde a um padrão uniforme de especialização nas atividades que também atendem visitantes.</p>'
    leaders = []
    for group in ["alojamento", "alimentacao"]:
        r = top(group)
        if r:
            leaders.append(f'<strong>{escape(r["municipio"])}</strong> em {group.replace("alimentacao", "alimentação")}, com {fmt(r["atividades"][group]["por_mil_habitantes"])} vínculos por mil habitantes')
    intensity_reading = f'<p class="prose">Na intensidade de emprego, destacam-se {"; e ".join(leaders)}. As referências populacionais são anteriores a 2025 e devem ser consideradas na leitura das taxas.</p>' if leaders else ""
    pay_readings = []
    for group, label in [("alojamento", "alojamento"), ("alimentacao", "alimentação")]:
        valid = [r for r in known if r["atividades"][group]["remuneracao_media"] is not None and payload["estados"][r["uf"]]["atividades"][group]["remuneracao_media"] is not None]
        above = sum(r["atividades"][group]["remuneracao_media"] > payload["estados"][r["uf"]]["atividades"][group]["remuneracao_media"] for r in valid)
        pay_readings.append(f'{above} dos {len(valid)} polos com remuneração válida em {label}')
    pay_reading = '<p class="prose">A remuneração média supera a referência da própria UF em ' + ' e em '.join(pay_readings) + '. As diferenças descrevem os vínculos formais registrados, sem controlar a composição das ocupações ou a jornada.</p>'
    missing_note = ""
    if no_data:
        names = ", ".join(escape(r["municipio"]) + " (" + r["uf"] + ")" for r in no_data)
        missing_note = f'<p class="employment-coverage"><strong>Cobertura parcial:</strong> {names} ainda não têm informação RAIS disponível nesta seção. Esses casos são apresentados como ausentes, não como zero vínculos. A análise abrange apenas os polos com informação disponível.</p>'
    if payload["vinculos_sul_sem_uf"]:
        missing_note += f'<p class="figure-source">{payload["vinculos_sul_sem_uf"]} vínculos da região Sul sem UF identificável foram excluídos das referências estaduais.</p>'
    pop_notes = []
    for uf, state in payload["estados"].items():
        p = state["populacao"]
        pop_notes.append(f'{uf}: {p["ano"]}' + (' (aproximação por PIB/PIB per capita)' if p["aproximada"] else ' (base Idese)'))
    changes = {"options": options, "heat_headers": headers, "heat_rows": "".join(heat), "reading": reading,
               "intensity_reading": intensity_reading, "pay_reading": pay_reading,
               "coverage": missing_note, "population": "; ".join(pop_notes)}
    if not fragments:
        changes["employment_profiles"] = (SITE / "content/perfis-emprego.html").read_text(encoding="utf-8") if (SITE / "content/perfis-emprego.html").exists() else ""
    if payload.get("referencia", {}).get("id") == "sem_capital":
        changes["reading"] = changes["reading"].replace("especialização relativa", "especialização relativa à UF sem a capital")
        changes["pay_reading"] = changes["pay_reading"].replace("referência da própria UF", "referência da própria UF sem a capital")
    if fragments:
        return changes
    html = (SITE / "content/emprego-vitivinicola.template.html").read_text(encoding="utf-8")
    for key, value in changes.items():
        html = html.replace("{{" + key + "}}", value)
    assert "{{" not in html
    return html


def main():
    home = home_module()
    variants = {}
    for excluded, suffix in [(False, ""), (True, "-sem-capitais")]:
        payload = calculate(excluded)
        payload["apresentacao"] = render(payload, home.number, fragments=True)
        (DATA / f"emprego-vitivinicola-2025{suffix}.json").write_text(json.dumps(payload, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n", encoding="utf-8")
        variants[excluded] = payload
    payload = variants[False]
    (SITE / "content/emprego-vitivinicola.html").write_text(render(payload, home.number), encoding="utf-8")
    rows = json.loads((DATA / "polos-vinicolas.json").read_text(encoding="utf-8"))["municipios"]
    (SITE / "index.html").write_text(home.render(rows), encoding="utf-8")
    print(f"Seção de emprego publicada localmente: {sum(r['disponivel'] for r in payload['municipios'])}/14 polos com RAIS disponível.")
    for r in payload["municipios"]:
        print(r["municipio"], r["uf"], r["total_vinculos"], {k: v["ql"] for k, v in r["atividades"].items()})


if __name__ == "__main__":
    main()
