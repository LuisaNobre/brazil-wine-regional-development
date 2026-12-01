"""Publica somente agregados da análise de idade existente na página inicial.

Executar na raiz: python -X utf8 src/vinhos_rs/export/economic_home.py
Não lê fontes brutas, não altera a análise e não executa outros processadores.
"""
from contextlib import redirect_stdout
from decimal import Decimal, ROUND_HALF_EVEN
from html import escape
from io import StringIO
from pathlib import Path
import json
import os
import runpy

ROOT = Path(__file__).resolve().parents[3]
SITE = ROOT / "site"


def number(value, decimals=1):
    if value is None:
        return "—"
    rounded = Decimal(str(value)).quantize(Decimal(1).scaleb(-decimals), rounding=ROUND_HALF_EVEN)
    return f"{rounded:,.{decimals}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def chart(rows, fields, title, unit, maximum, ticks, note="", compact=False):
    """SVG local e acessível; todos os valores também constam nas tabelas."""
    grouped = len(fields) > 1
    step = 62 if grouped else 42
    left, top, width = 225, 28, 640 if compact else 960
    plot = 335 if compact else 635
    bottom = top + step * len(rows)
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {bottom + 55}" role="img" aria-label="{escape(title)}"><title>{escape(title)}</title><desc>{escape(note or title)}. Valores por município disponíveis na tabela desta seção.</desc>']
    for tick in ticks:
        x = left + tick / maximum * plot
        svg.append(f'<line x1="{x}" y1="{top-14}" x2="{x}" y2="{bottom}" stroke="#e4e1e3"/><text x="{x}" y="{bottom+25}" text-anchor="middle" class="chart-tick">{number(tick, 0)}</text>')
    for i, row in enumerate(rows):
        y = top + i * step
        name = f'{row["municipio_ibge"]} · {row["uf"]}'
        if row["municipio_ibge"] == "Santa Teresa" and grouped:
            name += " *"
        svg.append(f'<text x="{left-14}" y="{y + (20 if grouped else 15)}" text-anchor="end" class="chart-label">{escape(name)}</text>')
        for j, (field, label, color) in enumerate(fields):
            val = row[field]
            if val is None:
                continue
            by = y + j * 23
            bar_width = val / maximum * plot
            label_value = number(val, 0 if field == "n_anuario" else 1)
            svg.append(f'<rect x="{left}" y="{by}" width="{bar_width:.4f}" height="17" rx="1" fill="{color}"><title>{escape(name)} — {escape(label)}: {label_value} {unit}</title></rect><text x="{left+bar_width+8:.4f}" y="{by+13}" class="chart-value">{label_value}</text>')
    svg.append(f'<text x="{left+plot/2}" y="{bottom+50}" text-anchor="middle" class="chart-tick">{escape(unit)}</text></svg>')
    return "".join(svg)


def render(rows):
    selected = sum(row["n_anuario"] for row in rows)
    analyzed = sum(row["n_vinicolas"] for row in rows)
    valid_cnpj = sum(row["n_com_cnpj"] for row in rows)
    counts = "".join(f'<tr><th scope="row">{escape(r["municipio_ibge"])}</th><td>{r["uf"]}</td><td class="numeric">{number(r["n_anuario"], 0)}</td><td class="numeric">{number(r["n_anuario"]/965*100)}%</td></tr>' for r in rows)
    columns = [("n_anuario", 0), ("n_vinicolas", 0), ("n_com_cnpj", 0), ("primeira_abertura", 0), ("primeiro_registro_mapa", 0), ("idade_media_cnpj", 1), ("idade_mediana_cnpj", 1), ("idade_media_mapa", 1), ("idade_mediana_mapa", 1), ("pct_mais_20_anos", 1), ("pct_menos_10_anos", 1)]
    table = []
    for r in rows:
        small = r["n_com_cnpj"] == 1
        name = escape(r["municipio_ibge"]) + (' <a href="#nota-santa-teresa" aria-label="Santa Teresa: apenas uma data CNPJ válida">*</a>' if small else "")
        cells = "".join(f'<td class="numeric{ " limited-cell" if small and key in ("n_com_cnpj", "idade_media_cnpj", "idade_mediana_cnpj") else ""}">{str(int(r[key])) if key in ("primeira_abertura", "primeiro_registro_mapa") and r[key] is not None else number(r[key], precision)}{"%" if key.startswith("pct_") and r[key] is not None else ""}</td>' for key, precision in columns)
        table.append(f'<tr><th scope="row">{name}</th><td>{r["uf"]}</td>{cells}</tr>')
    by_name = {r["municipio_ibge"]: r for r in rows}
    flores, roque, padua, monte = [by_name[n] for n in ("Flores da Cunha", "São Roque", "Nova Pádua", "Monte Belo do Sul")]
    examples = f'''<p>A tradição empresarial aparece em São Roque, onde a idade cadastral média chega a <strong>{number(roque['idade_media_cnpj'])} anos</strong>, e em Flores da Cunha, com abertura identificada desde <strong>{int(flores['primeira_abertura'])}</strong>. A distância entre as duas referências de idade mostra que a trajetória das empresas pode ser anterior à concessão da atividade vinícola.</p>
    <p>Ao mesmo tempo, concessões com menos de dez anos representam <strong>{number(padua['pct_menos_10_anos'])}% em Nova Pádua</strong> e <strong>{number(monte['pct_menos_10_anos'])}% em Monte Belo do Sul</strong>. A coexistência de empresas antigas e registros recentes sugere processos de renovação e formalização mesmo em polos consolidados.</p>'''
    substitutions = {
        "wine_employment": (SITE / "content/emprego-vitivinicola.html").read_text(encoding="utf-8") if (SITE / "content/emprego-vitivinicola.html").exists() else "",
        "economic_dynamics": (SITE / "content/dinamismo-economico.html").read_text(encoding="utf-8") if (SITE / "content/dinamismo-economico.html").exists() else "",
        "selected": number(selected, 0), "share": number(selected / 965 * 100),
        "rs_share": number(600 / 965 * 100), "analyzed": number(analyzed, 0),
        "valid_cnpj": number(valid_cnpj, 0), "concentration_rows": counts,
        "age_rows": "".join(table), "examples": examples,
        "concentration_chart": chart(rows, [("n_anuario", "Vinícolas no Anuário", "#722b49")], "Vinícolas registradas nos 14 municípios selecionados", "vinícolas registradas · referência 2025", 120, [0, 30, 60, 90, 120], compact=True),
        "age_chart": chart(rows, [("idade_media_cnpj", "CNPJ", "#722b49"), ("idade_media_mapa", "MAPA", "#9a969e")], "Idade média segundo CNPJ e MAPA", "anos de calendário · referência 2025", 45, [0, 10, 20, 30, 40], "Santa Teresa tem apenas uma data CNPJ válida; sua média não descreve o conjunto de estabelecimentos"),
        "recent_chart": chart(rows, [("pct_menos_10_anos", "Concessões MAPA com menos de dez anos", "#722b49")], "Percentual de concessões MAPA com menos de dez anos", "% dos registros MAPA analisados em cada município", 100, [0, 25, 50, 75, 100]),
    }
    html = (SITE / "content/analise-economica.template.html").read_text(encoding="utf-8")
    for key, value in substitutions.items():
        html = html.replace("{{" + key + "}}", value)
    if "{{" in html:
        raise ValueError("Há campos não preenchidos no modelo HTML.")
    return html


def main():
    # O script existente usa caminhos relativos à raiz; preservamos esse contrato.
    previous = Path.cwd()
    try:
        os.chdir(ROOT)
        with redirect_stdout(StringIO()):
            analysis = runpy.run_path(str(ROOT / "analise_idade_vinicolas.py"))
    finally:
        os.chdir(previous)
    result = analysis["resultado"]
    # Lista explícita de campos agregados. Nenhum registro individual é exportado.
    rows = json.loads(result.to_json(orient="records", force_ascii=False))
    data = SITE / "public/data/analise-economica"
    data.mkdir(parents=True, exist_ok=True)
    payload = {
        "ano_referencia_idades": 2025, "referencia_extracoes": "2026-11",
        "fonte_calculos": "analise_idade_vinicolas.py",
        "referencia_anuario": "MAPA. Anuário do Vinho 2026, referência 2025. Tabela 1, página 20.",
        "brasil_anuario": {"vinicolas": 965, "municipios": 327, "municipios_dez_ou_mais": 14, "vinicolas_rs": 600},
        "unidades": {"idades": "anos de calendário", "percentuais": "%", "contagens": "estabelecimentos"},
        "observacao": "Contagens do Anuário e da análise têm critérios e extrações distintos. Datas cadastrais não comprovam início da produção. Percentuais de idade MAPA usam o conjunto com concessão válida até 2025; idades CNPJ usam apenas datas válidas.",
        "municipios": rows,
    }
    (data / "polos-vinicolas.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    result.to_csv(data / "polos-vinicolas.csv", index=False, sep=";", decimal=",", encoding="utf-8-sig")
    (SITE / "index.html").write_text(render(rows), encoding="utf-8")
    print(f"Página inicial gerada: {len(rows)} municípios; {sum(r['n_vinicolas'] for r in rows)} estabelecimentos analisados. Somente agregados publicados.")


if __name__ == "__main__":
    main()
