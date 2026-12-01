import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import duckdb

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('bf_section',ROOT/'src/vinhos_rs/export/bolsa_familia_section.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)


class BolsaFamiliaAggregation(unittest.TestCase):
    def test_agregacao_ponderada_e_exclusao_da_capital_em_ambos_totais(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);data=root/'site/public/data/analise-economica';data.mkdir(parents=True)
            (root/'artifacts/geography').mkdir(parents=True);(root/'artifacts/processed').mkdir()
            geo=[];polos=[];families=[];population={}
            for uf,capital in module.CAPITALS.items():
                other=capital[:2]+'00001'
                for code,family,pop in [(capital,100,1000),(other,0,100)]:
                    geo.append({'id':int(code),'nome':code,'regiao-imediata':{'regiao-intermediaria':{'UF':{'sigla':uf}}}})
                    families.append((code,'202611',family));population[code]=pop
                polos.append({'codigo_ibge':other})
            (root/'artifacts/geography/municipios_ibge_br.json').write_text(json.dumps(geo))
            (data/'perfis-emprego-2025.json').write_text(json.dumps({'municipios':polos}))
            pop_path=root/'pop.json';pop_path.write_text(json.dumps({'ano':2026,'fonte':'Teste','municipios':population}))
            with duckdb.connect() as db:
                db.execute('CREATE TABLE dados(codigo_ibge VARCHAR,competencia VARCHAR,familias_beneficiarias BIGINT)')
                db.executemany('INSERT INTO dados VALUES (?,?,?)',families)
                db.execute('COPY dados TO ? (FORMAT PARQUET)',[str(root/'artifacts/processed/bolsa_familia_municipal_2026.parquet')])
            with patch.multiple(module,ROOT=root,DATA=data):
                result=module.calculate(pop_path)
                for state in result['estados'].values():
                    self.assertAlmostEqual(state['completo']['por_10mil'],100/1100*10000)
                    self.assertEqual(state['sem_capital']['por_10mil'],0)
                    self.assertEqual(state['sem_capital']['populacao'],100)
                self.assertEqual(result['medias']['completo']['municipal'],0)
                self.assertEqual(result['serie'][0]['competencia'],'202611')
                self.assertEqual(result['serie'][0]['n'],4)
                self.assertEqual(result['serie'][0]['media'],0)
                self.assertAlmostEqual(result['serie'][0]['estados']['RS']['completo'],100/1100*10000)
                population[polos[0]['codigo_ibge']]=None
                pop_path.write_text(json.dumps({'ano':2026,'fonte':'Teste','municipios':population}))
                with self.assertRaisesRegex(ValueError,'incompleta'):
                    module.calculate(pop_path)


if __name__=='__main__':
    unittest.main()
