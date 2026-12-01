import csv
from pathlib import Path
import tempfile
import unittest
from vinhos_rs.ingestion.rais_municipal import aggregate
from vinhos_rs.export.municipal_page import number

class MunicipalDataTest(unittest.TestCase):
    def test_vinculos_identicos_nao_sao_deduplicados_como_cnpjs(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'rais.csv'
            with path.open('w',encoding='latin-1',newline='') as stream:
                writer=csv.writer(stream)
                writer.writerow(['Município - Código','Ind Vínculo Ativo 31/12 - Código','CNAE 2.0 Subclasse - Codigo'])
                writer.writerows([['431490','1','1112700'],['431490','1','1112700'],['431490','0','1112700'],['420540','1','1112700']])
            result=aggregate(path,{'431490':'4314902'})
            self.assertEqual(result['emprego_total']['4314902'],2)
            self.assertEqual(result['emprego_vinho']['4314902'],2)
    def test_valores_brasileiros_e_ausencias(self):
        self.assertEqual(number('39,59%',True),39.59)
        self.assertEqual(number('1.234,50',True),1234.5)
        self.assertEqual(number('0.8'),.8)
        self.assertIsNone(number(''))

if __name__=='__main__':unittest.main()
