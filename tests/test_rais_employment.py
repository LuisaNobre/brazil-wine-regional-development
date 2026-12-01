"""Casos de leitura que afetam a contagem, os denominadores e as remunerações."""
import csv
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import duckdb

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("rais_2025", ROOT / "src/vinhos_rs/ingestion/rais_2025.py")
rais = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rais)


class RaisAggregation(unittest.TestCase):
    def aggregate(self, headers, rows, encoding="utf-8", separator=";"):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        folder = Path(self.folder.name)
        source, target = folder / "fonte.csv", folder / "cache.parquet"
        with source.open("w", encoding=encoding, newline="") as stream:
            writer = csv.writer(stream, delimiter=separator)
            writer.writerow(headers)
            writer.writerows(rows)
        con = duckdb.connect()
        self.addCleanup(con.close)
        rais.aggregate(source, "SUL", target, con)
        return con.sql(f"SELECT * FROM read_parquet('{target.as_posix()}')").fetchall()

    def test_vinculos_nao_sao_deduplicados_e_total_inclui_outros_cnaes(self):
        headers = ["Município - Código", "Ind Vínculo Ativo 31/12 - Código", "CNAE 2.0 Subclasse - Codigo", "Vl Rem Média Nom"]
        rows = self.aggregate(headers, [
            ["430790", "1", "132600", "1200.50"],
            ["430790", "1", "132600", "1200.50"],
            ["430790", "0", "132600", "8000"],
            ["430790", "1", "1112700", "0"],
            ["430790", "1", "4711302", "-1"],
        ], "latin-1", ",")
        self.assertEqual(sum(r[5] for r in rows), 4)
        uva = next(r for r in rows if r[3] == "0132600")
        self.assertEqual(uva[4:], ("01326", 2, 2, 2401.0))
        self.assertTrue(all(r[6] == 0 for r in rows if r[3] != "0132600"))

    def test_classe_e_remuneracao_decimal_com_virgula(self):
        headers = ["Município - Código", "Ind Vínculo Ativo 31/12 - Código", "CNAE 2.0 Classe - Código", "Vl Rem Média Nom"]
        rows = self.aggregate(headers, [["430790", "1", "11127", "1.234,56"], ["430790", "1", "11127", ""]])
        self.assertIsNone(rows[0][3])
        self.assertEqual(rows[0][4:7], ("11127", 2, 1))
        self.assertAlmostEqual(rows[0][7], 1234.56)

    def test_conteudo_nao_numerico_nao_vira_remuneracao_zero_valida(self):
        headers = ["Município", "Ind Vínculo Ativo 31/12 - Código", "CNAE 2.0 Subclasse - Codigo", "Vl Rem Média Nom"]
        rows = self.aggregate(headers, [["430790", "1", "5510801", "NA"], ["430790", "1", "5510801", "inf"]])
        self.assertEqual(rows[0][5:8], (2, 0, 0.0))

    def test_es_adicionado_depois_sem_reprocessar_o_sul(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "dados/RAIS/2025"
            source.mkdir(parents=True)
            headers = ["Município", "Ind Vínculo Ativo 31/12 - Código", "CNAE 2.0 Subclasse - Codigo", "Vl Rem Média Nom"]
            def write(name, code):
                with (source / name).open("w", encoding="utf-8", newline="") as stream:
                    writer = csv.writer(stream, delimiter=";")
                    writer.writerow(headers)
                    writer.writerow([code, "1", "1112700", "2000"])
            write("RAIS_VINC_PUB_SUL.csv", "430790")
            work, processed = root / "artifacts/rais_2025", root / "artifacts/processed"
            with patch.multiple(rais, ROOT=root, WORK=work, PROCESSED=processed):
                rais.main()
                cache = work / "rais_2025_SUL.parquet"
                original_time = cache.stat().st_mtime_ns
                write("RAIS_VINC_PUB_ES.csv", "320506")
                rais.main()
                self.assertEqual(cache.stat().st_mtime_ns, original_time)
                with duckdb.connect() as con:
                    result = con.read_parquet(str(processed / "rais_2025_municipio_cnae.parquet")).aggregate("sum(vinculos_ativos) as n", "uf").fetchall()
                self.assertEqual(sorted(result), [(1,), (1,)])

    def test_arquivo_conjunto_mg_es_rj_seleciona_apenas_es(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "RAIS_VINC_PUB_MG_ES_RJ.csv"
            with source.open("w", encoding="utf-8", newline="") as stream:
                writer = csv.writer(stream, delimiter=";")
                writer.writerow(["Município", "Ind Vínculo Ativo 31/12 - Código", "CNAE 2.0 Subclasse - Codigo", "Vl Rem Média Nom"])
                writer.writerows([["320530", "1", "1112700", "2000"], ["310620", "1", "1112700", "9000"], ["330455", "1", "1112700", "10000"], ["320530", "0", "1112700", "3000"]])
            target = Path(tmp) / "agregado.parquet"
            with duckdb.connect() as con:
                spec = rais.aggregate(source, "ES", target, con)
                result = con.read_parquet(str(target)).project("uf,codigo_municipio_6,vinculos_ativos,remuneracao_soma").fetchall()
            self.assertEqual(result, [("ES", "320530", 1, 2000.0)])
            self.assertIn("Somente municípios do ES", spec["selecao_territorial"])


if __name__ == "__main__":
    unittest.main()
