"""Casos de integração para o diagnóstico do cadastro."""
import csv
import json
from pathlib import Path
import tempfile
import unittest
from vinhos_rs.ingestion.cnpj import run


class CnpjTest(unittest.TestCase):
    def test_recorte_layout_e_contagem_secundaria(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            folder = root / 'dados/receita_cnpj'
            folder.mkdir(parents=True)
            with (folder / 'municipios.csv').open('w', encoding='utf-8', newline='') as f:
                csv.writer(f, delimiter=';').writerow(['8801', 'BENTO GONÇALVES'])
            def record(uf='RS', status='02', main='1112700', municipality='8801'):
                row = [''] * 30
                for i, value in {0:'00000001', 1:'0001', 2:'01', 3:'1', 5:status,
                        10:'20200101', 11:main, 12:'1112700,1112700', 14:'COLÔNIA',
                        15:'S/N', 18:'95700000', 19:uf, 20:municipality}.items():
                    row[i] = value
                return row
            with (folder / 'estabelecimento0.csv').open('w', encoding='latin-1', newline='') as f:
                csv.writer(f, delimiter=';').writerows([
                    record(), record(uf='SP'), record(main='0000000'),
                    record(status='08', municipality='9999'), ['incompleto']])
            run(root)
            def load(name):
                return json.loads((root / 'artifacts/cnpj' / name).read_text(encoding='utf-8'))
            report = load('diagnostico.json')
            self.assertEqual(report['rs_registros'], 3)
            self.assertEqual(report['rs_ativos'], 2)
            self.assertEqual(report['qualidade_rs']['municipio_sem_correspondencia'], 1)
            self.assertEqual(report['arquivos'][0]['linhas_fora_layout'], 1)
            active = [r for r in load('fabricacao_vinho.json') if r['situacao']=='02']
            self.assertEqual(sum(r['registros'] for r in active), 2)
            self.assertEqual({r['papel'] for r in active}, {'principal', 'secundario_apenas'})
            self.assertTrue(all(r['municipio']=='BENTO GONÇALVES' for r in active))


if __name__ == '__main__':
    unittest.main()
