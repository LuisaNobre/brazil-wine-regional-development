"""Dois indicadores dos 14 polos, calculados exclusivamente do PIB já processado.

Executar: python -X utf8 src/vinhos_rs/export/economic_dynamics.py
Não executa processadores nem acessa bases brutas ou serviços externos.
"""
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
INDICATORS = {"pib_per_capita": 2023, "servicos": 2021}


def growth(initial, final, years):
    valid = all(value is not None and math.isfinite(value) for value in (initial, final))
    accumulated = (final / initial - 1) * 100 if valid and initial != 0 else None
    cagr = ((final / initial) ** (1 / years) - 1) * 100 if valid and initial > 0 and final >= 0 else None
    return accumulated, cagr


def calculate(exclude_capital=False):
    selected = json.loads((DATA / "polos-mapa.geojson").read_text(encoding="utf-8"))["features"]
    selected = [f["properties"] for f in selected]
    assert len(selected) == len({r["codigo_ibge"] for r in selected}) == 14
    con = duckdb.connect()
    path = ROOT / "artifacts/processed/pib_municipios.parquet"
    con.read_parquet(str(path)).create_view("pib")
    assert con.sql("SELECT count(*) = count(DISTINCT (codigo_ibge, ano)) FROM pib").fetchone()[0]
    ufs = sorted({r["uf"] for r in selected})
    parameters = ",".join("?" for _ in ufs)
    records = con.execute(f"""
        SELECT codigo_ibge, nome_municipio, sigla_uf, ano,
               pib::DOUBLE, pib_per_capita::DOUBLE,
               vab_servicos_exceto_administracao_publica::DOUBLE
        FROM pib WHERE sigla_uf IN ({parameters}) AND ano BETWEEN 2002 AND 2023
        ORDER BY codigo_ibge, ano
    """, ufs).fetchall()
    # Não formar agregados estaduais com cobertura numérica incompleta.
    assert all(p is not None and pc is not None and math.isfinite(p) and math.isfinite(pc) and p > 0 and pc > 0
               and (year > 2021 or s is not None and math.isfinite(s)) for _, _, _, year, p, pc, s in records)
    states = {}
    for uf in ufs:
        series = []
        for year in range(2002, 2024):
            members = [r for r in records if r[2] == uf and r[3] == year
                       and (not exclude_capital or r[0] != CAPITALS[uf]["codigo_ibge"])]
            assert members
            population = math.fsum(r[4] / r[5] for r in members)
            per_capita = math.fsum(r[4] for r in members) / population
            services = math.fsum(r[6] for r in members) if year <= 2021 else None
            series.append({"ano": year, "pib_per_capita": per_capita, "servicos": services})
        states[uf] = series
    municipalities = []
    for place in selected:
        code = place["codigo_ibge"]
        members = [r for r in records if r[0] == code]
        assert len(members) == 22 and {r[3] for r in members} == set(range(2002, 2024)), code
        assert all(r[2] == place["uf"] for r in members)
        series = [{"ano": r[3], "pib_per_capita": r[5], "servicos": r[6] if r[3] <= 2021 else None} for r in members]
        summaries = {}
        for indicator, end in INDICATORS.items():
            first, last = series[0][indicator], next(r[indicator] for r in series if r["ano"] == end)
            state_series = states[place["uf"]]
            state_first = state_series[0][indicator]
            state_last = next(r[indicator] for r in state_series if r["ano"] == end)
            g, c = growth(first, last, end - 2002)
            sg, sc = growth(state_first, state_last, end - 2002)
            assert all(v is not None for v in (g, c, sg, sc))
            summaries[indicator] = {"ano_inicial": 2002, "ano_final": end, "valor_inicial": first,
                "valor_final": last, "crescimento_municipal_pct": g, "crescimento_estadual_pct": sg,
                "diferenca_pp": g - sg, "cagr_municipal_pct": c, "cagr_estadual_pct": sc}
        municipalities.append({"codigo_ibge": code, "municipio": place["municipio"], "uf": place["uf"],
                               "serie": series, "indicadores": summaries})
    for series in [*states.values(), *(r["serie"] for r in municipalities)]:
        for row in series:
            for indicator, end in INDICATORS.items():
                row[indicator + "_indice"] = (100 * row[indicator] / series[0][indicator]
                                                if row["ano"] <= end and row[indicator] is not None else None)
    con.close()
    return {"fonte": "IBGE — Produto Interno Bruto dos Municípios", "precos": "correntes",
            "ano_base_indice": 2002, "periodos": {"pib_per_capita": [2002, 2023], "servicos": [2002, 2021]},
            "metodo_estadual": "PIB per capita = soma do PIB / soma(PIB municipal / PIB per capita municipal). Serviços = soma do VAB dos serviços, excluindo administração pública. " + ("Capital excluída de todos os agregados em cada ano." if exclude_capital else "Todos os municípios da UF em cada ano."),
            "comparacao": "Descritiva, não causal; valores nominais sem deflacionamento.",
            "referencia": reference(exclude_capital),
            "estados": states, "municipios": municipalities}


def renderer():
    spec = importlib.util.spec_from_file_location("economic_home", Path(__file__).with_name("economic_home.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def section(payload, fmt, fragments=False):
    rows = payload["municipios"]
    options = '<option value="todos">Todos os 14 municípios e os 4 estados</option>' + "".join(f'<option value="{r["codigo_ibge"]}"{" selected" if i == 0 else ""}>{escape(r["municipio"])} · {r["uf"]}</option>' for i, r in enumerate(rows))

    def table(indicator):
        body = []
        for r in rows:
            s = r["indicadores"][indicator]
            values = ([s["valor_inicial"], s["valor_final"]] if indicator == "pib_per_capita" else [])
            if indicator == "pib_per_capita":
                values.append(next(year["pib_per_capita"] for year in payload["estados"][r["uf"]] if year["ano"] == 2023))
            values += [s[k] for k in ("crescimento_municipal_pct", "crescimento_estadual_pct", "diferenca_pp", "cagr_municipal_pct", "cagr_estadual_pct")]
            cells = "".join(f'<td class="numeric">{fmt(v, 2 if indicator == "pib_per_capita" and i < 3 else 1)}</td>' for i, v in enumerate(values))
            body.append(f'<tr data-municipio="{r["codigo_ibge"]}"><th scope="row">{escape(r["municipio"])}</th><td>{r["uf"]}</td>{cells}</tr>')
        return "".join(body)

    def reading(indicator):
        ordered = sorted(rows, key=lambda r: r["indicadores"][indicator]["diferenca_pp"])
        lower, upper = ordered[0], ordered[-1]
        above = sum(r["indicadores"][indicator]["diferenca_pp"] > 0 for r in rows)
        below = sum(r["indicadores"][indicator]["diferenca_pp"] < 0 for r in rows)
        metric = "PIB per capita" if indicator == "pib_per_capita" else "VAB dos serviços"
        def name(r):
            return f'{escape(r["municipio"])} ({r["uf"]})'
        return f'<p class="prose">O crescimento nominal do {metric} superou o do respectivo estado em <strong>{above} dos 14 polos</strong>; em {below}, ficou abaixo. {name(upper)} teve a maior diferença positiva, de <strong>{fmt(upper["indicadores"][indicator]["diferenca_pp"])} pontos percentuais</strong>. Na outra ponta, {name(lower)} ficou {fmt(abs(lower["indicadores"][indicator]["diferenca_pp"]))} pontos abaixo da referência estadual.</p>'

    divergent = [r for r in rows if r["indicadores"]["pib_per_capita"]["diferenca_pp"] < 0
                 and r["indicadores"]["servicos"]["diferenca_pp"] > 0]
    pattern = ""
    if divergent:
        names = [escape(r["municipio"]) for r in divergent]
        listed = ", ".join(names[:-1]) + " e " + names[-1] if len(names) > 1 else names[0]
        pattern = f'<p class="prose">O desempenho varia entre os indicadores: {listed} ficaram abaixo do estado no PIB per capita, mas acima nos serviços. A expansão dos serviços e o crescimento do PIB por habitante captam dimensões distintas da evolução municipal.</p>'
    higher_level = sum(
        r["indicadores"]["pib_per_capita"]["valor_final"] > next(y["pib_per_capita"] for y in payload["estados"][r["uf"]] if y["ano"] == 2023)
        for r in rows)
    higher_cagr = sum(r["indicadores"]["pib_per_capita"]["cagr_municipal_pct"] > r["indicadores"]["pib_per_capita"]["cagr_estadual_pct"] for r in rows)
    slower = [r for r in rows if r["indicadores"]["pib_per_capita"]["cagr_municipal_pct"] < r["indicadores"]["pib_per_capita"]["cagr_estadual_pct"]]
    findings = f'Em 2023, <strong>{higher_level} dos {len(rows)} municípios</strong> tinham PIB per capita superior ao do respectivo estado. Entre 2002 e 2023, <strong>{higher_cagr}</strong> registraram crescimento nominal médio anual composto acima da referência estadual.'
    if slower:
        ages = json.loads((DATA / "polos-vinicolas.json").read_text(encoding="utf-8"))
        lookup = {(r["uf"], r["municipio_ibge"]): r for r in ages["municipios"]}
        group = [lookup[(r["uf"], r["municipio"])] for r in slower]
        valid = [r for r in group if r["idade_media_mapa"] is not None and r["n_vinicolas"] > 0]
        n = sum(r["n_vinicolas"] for r in valid)
        names = [escape(r["municipio"]) for r in slower]
        listed = ", ".join(names[:-1]) + " e " + names[-1] if len(names) > 1 else names[0]
        if n:
            # Média conjunta dos estabelecimentos, não média simples dos municípios.
            mean_age = math.fsum(r["idade_media_mapa"] * r["n_vinicolas"] for r in valid) / n
            findings += f' Nos {len(slower)} polos com crescimento inferior — {listed} —, o tempo médio desde a concessão de produção de vinho no MAPA era de <strong>{fmt(mean_age)} anos em {ages["ano_referencia_idades"]}</strong>, considerando os {n} estabelecimentos analisados nesses municípios.'
    changes = {"options": options, "pc_table": table("pib_per_capita"), "services_table": table("servicos"),
               "pc_reading": reading("pib_per_capita"), "services_reading": reading("servicos") + pattern,
               "pc_findings": findings}
    if payload.get("referencia", {}).get("id") == "sem_capital":
        for key in ["pc_reading", "services_reading", "pc_findings"]:
            changes[key] = changes[key].replace("respectivo estado", "respectivo estado sem a capital").replace("referência estadual", "referência estadual sem a capital").replace("abaixo do estado", "abaixo do estado sem a capital")
    if fragments:
        return changes
    html = (SITE / "content/dinamismo-economico.template.html").read_text(encoding="utf-8")
    for key, value in changes.items():
        html = html.replace("{{" + key + "}}", value)
    assert "{{" not in html
    return html


def main():
    home = renderer()
    variants = {}
    for excluded, suffix in [(False, ""), (True, "-sem-capitais")]:
        payload = calculate(excluded)
        payload["apresentacao"] = section(payload, home.number, fragments=True)
        (DATA / f"dinamismo-polos{suffix}.json").write_text(json.dumps(payload, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n", encoding="utf-8")
        variants[excluded] = payload
    payload = variants[False]
    (SITE / "content/dinamismo-economico.html").write_text(section(payload, home.number), encoding="utf-8")
    existing = json.loads((DATA / "polos-vinicolas.json").read_text(encoding="utf-8"))["municipios"]
    (SITE / "index.html").write_text(home.render(existing), encoding="utf-8")
    print("Indicadores calculados do PIB processado: 14 municípios, 4 UFs; PIB per capita 2002–2023 e serviços 2002–2021.")
    for key in INDICATORS:
        print("\n" + key)
        for row in payload["municipios"]:
            s = row["indicadores"][key]
            print(f'{row["municipio"]} ({row["uf"]}): município {home.number(s["crescimento_municipal_pct"])}%; UF {home.number(s["crescimento_estadual_pct"])}%; diferença {home.number(s["diferenca_pp"])} p.p.')


if __name__ == "__main__":
    main()
