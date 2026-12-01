import csv
import io
import json
from pathlib import Path
import tempfile
import unittest

from vinhos_rs.ingestion.wine_establishments import csv_candidates, run
from vinhos_rs.geography.wine_map import locate
from vinhos_rs.geography.cnefe import payload_for, street_key


class WineMapTest(unittest.TestCase):
    def test_stream_multiline_e_duplicatas(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / 'dados/receita_cnpj'
            folder.mkdir(parents=True)
            (folder / 'municipios.csv').write_text('"8801";"PORTO ALEGRE"\n', encoding='utf-8')
            row = [''] * 30
            for index, value in {0:'00000001', 1:'0001', 2:'01', 3:'1', 4:'VINÍCOLA "TESTE"\nSEGUNDA LINHA', 5:'02', 10:'20200101', 11:'1112700', 18:'90000000', 19:'RS', 20:'8801'}.items():
                row[index] = value
            other = row.copy()
            other[0], other[11] = '11127001', '0000000'
            for name in ['estabelecimento0.csv', 'estabelecimento1.csv']:
                with (folder / name).open('w', encoding='latin-1', newline='') as f:
                    csv.writer(f, delimiter=';').writerows([other, row])
            self.assertEqual(list(csv_candidates(folder/'estabelecimento0.csv')), [other, row])
            self.assertEqual(list(csv_candidates(folder/'estabelecimento0.csv', cnpj_basics={b'11127001'})), [other])
            run(root)
            result = json.loads((root/'artifacts/cnpj/wine_establishments.json').read_text(encoding='utf-8'))
            self.assertEqual(len(result['records']), 1)
            self.assertEqual(len(result['duplicatas_identicas']), 1)
            self.assertEqual(result['records'][0]['nome_fantasia'], row[4])

    def test_coordenadas_nao_sao_inventadas(self):
        geometry = {'type':'Polygon', 'coordinates':[[[-52,-30],[-50,-30],[-50,-28],[-52,-28],[-52,-30]]]}
        record = {'cep':'90000000'}
        payload = {'cep':'90000000','state':'RS','city_ibge':'4314902','lat':'-29','lng':'-51','address':''}
        self.assertEqual(locate(record,payload,'4314902',geometry), ([-51.,-29.], 'cep_localidade'))
        self.assertEqual(locate(record,{**payload,'city_ibge':'4302105'},'4314902',geometry)[0], None)
        self.assertEqual(locate(record,{**payload,'lat':'nan'},'4314902',geometry)[0], None)
        self.assertEqual(locate(record,{**payload,'lng':'-53'},'4314902',geometry)[1], 'fora_da_malha_municipal')
        self.assertEqual(locate(record,None,'4314902',geometry)[0], None)

    def test_match_logradouro_exato_e_sem_ambiguidade(self):
        record = {'cep':'90000000','municipio':'PORTO ALEGRE','uf':'RS','tipo_logradouro':'R','logradouro':'São João'}
        key = ('90000000', 'PORTOALEGRE', 'RS')
        base = {'lat':-29.,'lon':-51.,'desvio_metros':3000.,'n_casos':100}
        street = {**base,'logradouro':'RUA SAO JOAO','desvio_metros':200.}
        roads = {(*key,street_key('Rua São João')):[street]}
        result = payload_for(record,'4314902',{key:base},roads)
        self.assertEqual(result['address'],'RUA SAO JOAO')
        roads[(*key,street_key('Rua São João'))].append(street)
        self.assertEqual(payload_for(record,'4314902',{key:base},roads)['address'],'')


if __name__ == '__main__':
    unittest.main()
