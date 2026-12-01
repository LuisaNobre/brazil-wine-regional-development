"""Perfis de porte e idade; salários publicados apenas para células com n>=5."""
from html import escape
import importlib.util
import json
from pathlib import Path
import sys

import duckdb

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from vinhos_rs.export.state_reference import CAPITALS, reference

ROOT = Path(__file__).resolve().parents[3]
SITE = ROOT / "site"
DATA = SITE / "public/data/analise-economica"
AGES = ["Até 24 anos", "25 a 29 anos", "30 a 39 anos", "40 a 49 anos", "50 a 59 anos", "60 anos ou mais"]
SIZES = ["1 a 4 empregados", "5 a 19 empregados", "20 a 49 empregados", "50 a 99 empregados", "100 ou mais empregados"]


def calculate(exclude_capital=False):
    prior = json.loads((DATA / "emprego-vitivinicola-2025.json").read_text(encoding="utf-8"))
    places = prior["municipios"]
    con = duckdb.connect()
    con.execute("SET memory_limit='768MB'")
    con.execute("SET threads=2")
    con.read_parquet(str(ROOT / "artifacts/processed/rais_2025_perfis_histograma.parquet")).create_view("hist")
    codes = ",".join("'" + r["codigo_ibge"][:6] + "'" for r in places)
    capitals = ",".join("'" + r["codigo_ibge"][:6] + "'" for r in CAPITALS.values())
    condition = f"WHERE codigo_municipio_6 NOT IN ({capitals})" if exclude_capital else ""
    con.execute(f"""CREATE VIEW escopos AS
       SELECT 'M'||codigo_municipio_6 AS escopo,* FROM hist WHERE codigo_municipio_6 IN ({codes})
       UNION ALL SELECT 'S'||uf AS escopo,* FROM hist {condition}""")
    con.execute("""CREATE VIEW faixas AS SELECT *, CASE WHEN idade<=24 THEN 0 WHEN idade<=29 THEN 1
       WHEN idade<=39 THEN 2 WHEN idade<=49 THEN 3 WHEN idade<=59 THEN 4 WHEN idade>=60 THEN 5 END AS faixa
       FROM escopos""")
    totals = con.sql("""SELECT escopo,atividade,sum(vinculos)::BIGINT,
       coalesce(sum(vinculos) FILTER(WHERE idade IS NOT NULL),0)::BIGINT,
       sum(idade*vinculos)::DOUBLE,
       coalesce(sum(vinculos) FILTER(WHERE idade<=29),0)::BIGINT,
       coalesce(sum(vinculos) FILTER(WHERE porte IS NOT NULL),0)::BIGINT
       FROM faixas GROUP BY escopo,atividade""").fetchall()
    sizes = con.sql("SELECT escopo,atividade,porte,sum(vinculos)::BIGINT FROM faixas WHERE porte IS NOT NULL GROUP BY escopo,atividade,porte").fetchall()
    age_counts = con.sql("""SELECT escopo,atividade,faixa,sum(vinculos)::BIGINT,
         coalesce(sum(vinculos) FILTER(WHERE remuneracao IS NOT NULL),0)::BIGINT,
         sum(remuneracao*vinculos)::DOUBLE FROM faixas WHERE faixa IS NOT NULL GROUP BY escopo,atividade,faixa""").fetchall()
    medians = con.sql("""WITH valores AS (
       SELECT escopo,atividade,faixa,remuneracao,sum(vinculos) AS n FROM faixas
       WHERE faixa IS NOT NULL AND remuneracao IS NOT NULL GROUP BY escopo,atividade,faixa,remuneracao
     ), ordenados AS (
       SELECT *,sum(n) OVER(PARTITION BY escopo,atividade,faixa ORDER BY remuneracao ROWS UNBOUNDED PRECEDING) AS acumulado,
         sum(n) OVER(PARTITION BY escopo,atividade,faixa) AS total FROM valores
     ) SELECT escopo,atividade,faixa,
       (min(remuneracao) FILTER(WHERE acumulado>=floor((total+1)/2.0))+
        min(remuneracao) FILTER(WHERE acumulado>=floor((total+2)/2.0)))/2.0 AS mediana
       FROM ordenados GROUP BY escopo,atividade,faixa""").fetchall()
    totals = {(r[0], r[1]): r[2:] for r in totals}
    sizes = {(r[0], r[1], r[2]): r[3] for r in sizes}
    age_counts = {(r[0], r[1], r[2]): r[3:] for r in age_counts}
    medians = {(r[0], r[1], r[2]): r[3] for r in medians}
    def stats(scope, group):
        n, valid, age_sum, young, sized = totals.get((scope, group), (0, 0, None, 0, 0))
        ages = []
        for i, label in enumerate(AGES):
            count, wages, wage_sum = age_counts.get((scope, group, i), (0, 0, None))
            ages.append({"faixa": label, "vinculos": count, "percentual": 100 * count / valid if valid else None,
                         "remuneracoes_validas": wages, "remuneracao_media": wage_sum / wages if wages >= 5 else None,
                         "remuneracao_mediana": medians.get((scope, group, i)) if wages >= 5 else None,
                         "poucas_observacoes": 5 <= wages < 20, "remuneracao_suprimida": 0 < wages < 5})
        return {"vinculos": n, "idades_validas": valid, "idades_invalidas": n - valid,
                "idade_media": age_sum / valid if valid else None, "jovens_ate29_pct": 100 * young / valid if valid else None,
                "porte_valido": sized, "porte_ignorado": n - sized,
                "portes": [{"faixa": label, "vinculos": sizes.get((scope, group, i), 0),
                           "percentual": 100 * sizes.get((scope, group, i), 0) / sized if sized else None} for i, label in enumerate(SIZES)],
                "idades": ages}
    groups = prior["atividades"]
    municipalities = [{"codigo_ibge": r["codigo_ibge"], "municipio": r["municipio"], "uf": r["uf"],
                        "atividades": {g["id"]: stats("M" + r["codigo_ibge"][:6], g["id"]) for g in groups}} for r in places]
    states = {uf: {"atividades": {g["id"]: stats("S" + uf, g["id"]) for g in groups}} for uf in CAPITALS}
    for place in municipalities:
        for group in groups:
            own = place["atividades"][group["id"]]["idades"]
            statewide = states[place["uf"]]["atividades"][group["id"]]["idades"]
            for local, state in zip(own, statewide):
                a, b = local["remuneracao_media"], state["remuneracao_media"]
                local["diferenca_pct"] = 100 * (a / b - 1) if a is not None and b is not None and b > 0 else None
    con.close()
    return {"ano": 2025, "fonte": "Ministério do Trabalho e Emprego — RAIS 2025", "referencia": reference(exclude_capital),
            "estabelecimentos_identificaveis": False, "faixas_etarias": AGES, "faixas_porte": SIZES,
            "criterio_idade": "Idades inteiras de 14 a 100 anos; percentuais etários entre idades válidas",
            "salarios": "Média mensal nominal positiva, mesmo conceito dos indicadores anteriores. Média e mediana não divulgadas com menos de cinco vínculos válidos; 5 a 19 sinalizados.",
            "mediana": "Mediana exata dos vínculos; distribuição de remunerações com suas frequências, nunca mediana de medianas municipais",
            "atividades": groups, "municipios": municipalities, "estados": states}


def narratives(payload):
    result = {}
    youth_activities = []
    for key, label in [("vinho", "fabricação de vinho"), ("alojamento", "alojamento"), ("alimentacao", "alimentação")]:
        valid = sum(r["atividades"][key]["idades_validas"] for r in payload["municipios"])
        young = sum(sum(a["vinculos"] for a in r["atividades"][key]["idades"][:2]) for r in payload["municipios"])
        if valid:
            youth_activities.append(f'{100*young/valid:.1f}% em {label}'.replace(".", ","))
    comparison = '<p>No conjunto dos 14 polos, a participação dos jovens de até 29 anos entre os vínculos com idade válida é de ' + '; '.join(youth_activities) + '. As proporções consideram todos os vínculos observados em cada atividade, sem média simples entre municípios.</p>'
    for group in payload["atividades"]:
        key = group["id"]
        valid_size, small_above, large = 0, 0, 0
        valid_age, young_above = 0, 0
        pay = []
        for place in payload["municipios"]:
            own = place["atividades"][key]
            state = payload["estados"][place["uf"]]["atividades"][key]
            if own["porte_valido"] and state["porte_valido"]:
                valid_size += 1
                small_above += sum(r["percentual"] for r in own["portes"][:2]) > sum(r["percentual"] for r in state["portes"][:2])
                large += own["portes"][4]["percentual"] > 50
            if own["jovens_ate29_pct"] is not None and state["jovens_ate29_pct"] is not None:
                valid_age += 1
                young_above += own["jovens_ate29_pct"] > state["jovens_ate29_pct"]
        for i in [0, 1]:
            valid = [(r["atividades"][key]["idades"][i], payload["estados"][r["uf"]]["atividades"][key]["idades"][i]) for r in payload["municipios"]]
            valid = [(a, b) for a, b in valid if a["remuneracao_media"] is not None and b["remuneracao_media"] is not None]
            above = sum(a["remuneracao_media"] > b["remuneracao_media"] for a, b in valid)
            pay.append(f'{above} dos {len(valid)} polos entre {"os vínculos de até 24 anos" if i == 0 else "os de 25 a 29 anos"}')
        reference = "estado sem a capital" if payload["referencia"]["id"] == "sem_capital" else "estado completo"
        candidates = [r for r in payload["municipios"] if r["atividades"][key]["jovens_ate29_pct"] is not None]
        highest = ""
        if candidates:
            place = max(candidates, key=lambda r: r["atividades"][key]["jovens_ate29_pct"])
            values = place["atividades"][key]
            percentage = f'{values["jovens_ate29_pct"]:.1f}'.replace(".", ",")
            highest = f' A maior participação observada é a de {escape(place["municipio"])}, com {percentage}% entre {values["idades_validas"]} vínculos com idade válida.'
            if values["idades_validas"] < 20:
                highest += ' É um resultado baseado em poucas observações.'
        result[key] = {
            "porte": f'<p>Em {small_above} dos {valid_size} polos com porte válido, a participação do emprego em estabelecimentos de até 19 empregados supera a referência do {reference}. Em {large}, estabelecimentos com 100 ou mais empregados concentram mais da metade dos vínculos da atividade. Isso descreve a distribuição do emprego, não a quantidade de empregadores.</p>',
            "idade": comparison + f'<p>A participação de jovens de até 29 anos supera a referência do {reference} em {young_above} dos {valid_age} polos com idades válidas nesta atividade.{highest} O indicador mede a composição dos vínculos existentes, não uma taxa de emprego ou desemprego juvenil.</p>',
            "remuneracao": f'<p>As médias municipais superam a referência do {reference} em {pay[0]} e em {pay[1]}. Cada comparação mantém a mesma atividade e faixa etária e exige pelo menos cinco remunerações válidas em ambos os lados.</p>'}
    return result


def main():
    spec = importlib.util.spec_from_file_location("employment", Path(__file__).with_name("wine_employment.py"))
    employment = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(employment)
    home = employment.home_module()
    for excluded, suffix in [(False, ""), (True, "-sem-capitais")]:
        payload = calculate(excluded)
        payload["interpretacoes"] = narratives(payload)
        (DATA / f"perfis-emprego-2025{suffix}.json").write_text(json.dumps(payload, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n", encoding="utf-8")
    prior = json.loads((DATA / "emprego-vitivinicola-2025.json").read_text(encoding="utf-8"))
    options = "".join(f'<option value="{r["codigo_ibge"]}">{escape(r["municipio"])} · {r["uf"]}</option>' for r in prior["municipios"])
    activities = "".join(f'<option value="{g["id"]}"{" selected" if g["id"]=="vinho" else ""}>{escape(g["nome"])}</option>' for g in prior["atividades"])
    html = (SITE / "content/perfis-emprego.template.html").read_text(encoding="utf-8").replace("{{municipios}}", options).replace("{{atividades}}", activities)
    (SITE / "content/perfis-emprego.html").write_text(html, encoding="utf-8")
    (SITE / "content/emprego-vitivinicola.html").write_text(employment.render(prior, home.number), encoding="utf-8")
    rows = json.loads((DATA / "polos-vinicolas.json").read_text(encoding="utf-8"))["municipios"]
    (SITE / "index.html").write_text(home.render(rows), encoding="utf-8")
    print("Perfis complementares exportados: 14 polos, cinco atividades, duas referências. Salários com n<5 suprimidos.")


if __name__ == "__main__":
    main()
