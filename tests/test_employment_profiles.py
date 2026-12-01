"""Mediana ponderada, exclusão de capital e supressão nas novas faixas etárias."""
import csv
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import duckdb

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ingestion = load("profile_ingestion", "src/vinhos_rs/ingestion/rais_profiles.py")
export = load("profile_export", "src/vinhos_rs/export/employment_profiles.py")


class Profiles(unittest.TestCase):
    def test_faixas_idade_porte_e_vinculos_invalidos_preservados(self):
        with tempfile.TemporaryDirectory() as temp:
            source, target = Path(temp) / "fonte.csv", Path(temp) / "cache.parquet"
            with source.open("w", encoding="utf-8", newline="") as stream:
                writer = csv.writer(stream, delimiter=";")
                writer.writerow(["Município", "Ind Vínculo Ativo 31/12 - Código", "CNAE 2.0 Subclasse - Codigo", "Vl Rem Média Nom", "Idade", "Tamanho Estabelecimento - Código"])
                writer.writerows([["430790", 1, "1112700", "1000", 24, 2], ["430790", 1, "1112700", "2000", 25, 4], ["430790", 1, "1112700", "0", 999, 1], ["430790", 0, "1112700", "9000", 35, 8], ["410690", 1, "1112700", "7000", 35, 8]])
            with duckdb.connect() as con:
                ingestion.aggregate(source, "SUL", target, con)
                rows = con.read_parquet(str(target)).project("idade,porte,remuneracao,vinculos").fetchall()
            self.assertEqual(sum(r[3] for r in rows), 3)
            self.assertIn((24, 0, 1000.0, 1), rows)
            self.assertIn((25, 1, 2000.0, 1), rows)
            self.assertIn((None, None, None, 1), rows)

    def test_mediana_conjunta_e_supressao_abaixo_cinco(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            processed = root / "artifacts/processed"
            data = root / "public"
            processed.mkdir(parents=True)
            data.mkdir()
            (data / "emprego-vitivinicola-2025.json").write_text(json.dumps({"municipios": [{"codigo_ibge": "4307902", "municipio": "Teste", "uf": "RS"}], "atividades": [{"id": "vinho", "nome": "Fabricação de vinho"}]}), encoding="utf-8")
            with duckdb.connect() as con:
                con.execute("CREATE TABLE h(uf VARCHAR,codigo_municipio_6 VARCHAR,atividade VARCHAR,idade INTEGER,porte INTEGER,remuneracao DOUBLE,vinculos BIGINT)")
                con.executemany("INSERT INTO h VALUES (?,?,?,?,?,?,?)", [
                    ("RS", "430790", "vinho", 20, 0, 1000, 4),
                    ("RS", "430790", "vinho", 20, 0, 5000, 1),
                    ("RS", "430790", "vinho", 26, 1, 7777, 4),
                    ("RS", "431490", "vinho", 20, 4, 9000, 9),
                ])
                con.sql(f"COPY h TO '{(processed / 'rais_2025_perfis_histograma.parquet').as_posix()}' (FORMAT PARQUET)")
            with patch.multiple(export, ROOT=root, DATA=data):
                full = export.calculate()
                excluded = export.calculate(True)
            own = full["municipios"][0]["atividades"]["vinho"]["idades"]
            self.assertEqual(own[0]["remuneracao_media"], 1800)
            self.assertEqual(own[0]["remuneracao_mediana"], 1000)
            self.assertTrue(own[0]["poucas_observacoes"])
            self.assertEqual(own[1]["remuneracoes_validas"], 4)
            self.assertIsNone(own[1]["remuneracao_media"])
            self.assertIsNone(own[1]["remuneracao_mediana"])
            self.assertIsNone(own[1]["diferenca_pct"])
            self.assertEqual(full["estados"]["RS"]["atividades"]["vinho"]["idades"][0]["remuneracao_mediana"], 9000)
            self.assertEqual(excluded["estados"]["RS"]["atividades"]["vinho"]["idades"][0]["remuneracao_mediana"], 1000)


if __name__ == "__main__":
    unittest.main()
