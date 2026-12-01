"""Agregados anuais das datas cadastrais do mesmo recorte da análise de idade.

Não estima o estoque histórico em operação. Não exporta identificadores pessoais.
Executar: python -X utf8 src/vinhos_rs/export/wine_registration_timeline.py
"""
from datetime import date
import json
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "site/public/data/analise-economica"


def main():
    places = json.loads((DATA / "polos-mapa.geojson").read_text(encoding="utf-8"))["features"]
    previous = json.loads((DATA / "polos-vinicolas.json").read_text(encoding="utf-8"))["municipios"]
    con = duckdb.connect()
    con.read_parquet(str(ROOT / "artifacts/processed/vinicolas_sipeagro_cnpj.parquet")).create_view("vinicolas")
    assert con.sql("SELECT count(*)=count(DISTINCT id_estabelecimento) FROM vinicolas").fetchone()[0]
    result = []
    for feature in places:
        place = feature["properties"]
        # Mesma seleção, por nome municipal e UF, utilizada na análise de idade.
        records = con.execute("""
            SELECT data_inicio_atividade, primeira_data_concessao_producao_vinho
            FROM vinicolas WHERE vinicola_definicao_principal
              AND uf=? AND municipio_ibge=?
              AND primeira_data_concessao_producao_vinho < DATE '2026-01-01'
        """, [place["uf"], place["municipio"]]).fetchall()
        expected = next(r for r in previous if r["uf"] == place["uf"] and r["municipio_ibge"] == place["municipio"])
        valid_openings = [opening for opening, _ in records if opening is not None and opening < date(2026, 1, 1)]
        assert len(records) == expected["n_vinicolas"]
        assert len(valid_openings) == expected["n_com_cnpj"]
        annual = [{"ano": year,
                   "abertura_cnpj_ate_ano": sum(opening.year <= year for opening in valid_openings),
                   "concessao_mapa_ate_ano": sum(grant.year <= year for _, grant in records)}
                  for year in range(2002, 2026)]
        assert annual[-1]["abertura_cnpj_ate_ano"] == len(valid_openings)
        assert annual[-1]["concessao_mapa_ate_ano"] == len(records)
        result.append({"codigo_ibge": place["codigo_ibge"], "municipio": place["municipio"], "uf": place["uf"],
                       "total_recorte": len(records), "datas_cnpj_validas": len(valid_openings),
                       "sem_data_cnpj_valida": len(records) - len(valid_openings), "serie": annual})
    con.close()
    payload = {"fonte": "SIPEAGRO/MAPA e Receita Federal, extrações de novembro de 2026",
               "recorte": "Produtores da definição principal do SIPEAGRO, nos 14 polos, com concessão até 2025; mesmo recorte da análise de idade.",
               "interpretacao": "Contagem cumulativa de datas do cadastro atual, até o fim de cada ano. As datas CNPJ e MAPA são contadas separadamente. Não reconstitui o estoque histórico em atividade nem comprova o início da produção de vinho.",
               "municipios": result}
    (DATA / "trajetoria-cadastral-polos.json").write_text(json.dumps(payload, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"14 polos; {sum(r['total_recorte'] for r in result)} registros; {sum(r['datas_cnpj_validas'] for r in result)} datas CNPJ válidas. Somente agregados anuais exportados.")


if __name__ == "__main__":
    main()
