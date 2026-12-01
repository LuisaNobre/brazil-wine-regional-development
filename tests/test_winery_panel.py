import csv
import json
from pathlib import Path
import tempfile
import unittest
import duckdb

from vinhos_rs.ingestion.receita_files import establishment_files
from vinhos_rs.ingestion.wine_establishments import csv_candidates
from vinhos_rs.ingestion.sipeagro import profile,WINE_LAW,source_rows,consolidate,FIELDS
from vinhos_rs.geography.territorial_match import reconcile
from vinhos_rs.analysis.winery_panel import write_parquet,SIP_SCHEMA,RECEITA_SCHEMA,parse_receita_date,sip_record

class WineryPanelTest(unittest.TestCase):
    def test_new_layout_preserves_pf_and_concession(self):
        from openpyxl import Workbook
        from datetime import datetime
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);folder=root/'dados/SIPEAGRO';folder.mkdir(parents=True)
            book=Workbook();sheet=book.active;sheet.append(FIELDS)
            for kind,document,register in [('PJ','11222333000181','RS1'),('PF','***.***.***-**','RS2')]:
                sheet.append(['Sul','RS','Bento Gonçalves',kind,document,'Teste',register,'PRODUTOR OU ELABORADOR',WINE_LAW,'FERMENTADO ALCOOLICO','VINHO',datetime(2020,1,1),1])
            book.save(folder/'fonte.xlsx');book.close()
            result=consolidate(root,uf=None)
            self.assertEqual(len(result['estabelecimentos']),2)
            self.assertEqual(result['estabelecimentos']['PF:RS2']['cnpj'],None)
            self.assertEqual(result['estabelecimentos']['PF:RS2']['primeira_data_concessao_producao_vinho'],'2020-01-01')
            self.assertNotIn('***',json.dumps(source_rows(root)))

    def test_ten_parts_case_plural_and_missing(self):
        with tempfile.TemporaryDirectory() as directory:
            folder=Path(directory)
            for n in range(10):(folder/f'Estabelecimentos{n}.csv').touch()
            self.assertEqual(len(establishment_files(folder,True)),10)
            (folder/'Estabelecimentos0.csv').unlink()
            with self.assertRaises(ValueError):establishment_files(folder,True)

    def test_union_of_targets_and_two_cnaes_with_exact_final_parse(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'part.csv';rows=[]
            for basic,primary,secondary in [('00000001','0000000',''),('00000002','1112700',''),('00000003','0000000','0132600'),('00000004','0000000','')]:
                row=['']*30;row[0]=basic;row[1]='0001';row[2]='01';row[11]=primary;row[12]=secondary;rows.append(row)
            with path.open('w',encoding='latin-1',newline='') as stream:csv.writer(stream,delimiter=';').writerows(rows)
            stats={};selected=list(csv_candidates(path,{b'00000001'},[b'1112700',b'0132600'],stats))
            self.assertEqual([r[0] for r in selected],['00000001','00000002','00000003'])
            self.assertEqual(stats['registros_lidos'],4)

    def test_first_production_date_is_not_first_other_activity(self):
        def row(activity,date,category='VINHO',law=WINE_LAW):
            return {'atividade':activity,'data_concessao_registro':date,'categoria':category,'legislacao':law,
                'codigo_registro':'RS1','razao_social':'Teste','municipio':'Teste','uf':'RS'}
        result=profile([row('IMPORTADOR','1926-05-31'),row('PRODUTOR OU ELABORADOR','2020-01-01'),row('PRODUTOR OU ELABORADOR','2021-01-01'),row('PRODUTOR OU ELABORADOR','1900-01-01','CERVEJA','BEBIDAS EM GERAL')])
        self.assertEqual(result['primeira_data_concessao_producao_vinho'],'2020-01-01')
        self.assertEqual(len(result['datas_concessao_producao_vinho']),2)
        self.assertTrue(result['produtor_vinho'])

    def test_territorial_conflicts_remain_unassigned(self):
        def match(code,uf='RS',method='municipio_nome_uf'):return {'codigo_ibge':code,'uf':uf,'metodo':method}
        self.assertEqual(reconcile([match('4302105')],match('4302105'))[0],'4302105')
        code,status,divergent,_=reconcile([match('4302105')],match('4314902'))
        self.assertIsNone(code);self.assertTrue(divergent)
        self.assertTrue(reconcile([match('4302105'),match('4314902')],None)[3])
        self.assertIsNone(reconcile([match(None,method='ambiguo')],match('4314902'))[0])

    def test_pf_parquet_null_cnpj_and_date_arrays(self):
        with tempfile.TemporaryDirectory() as directory:
            connection=duckdb.connect()
            row={k:None for k in SIP_SCHEMA};row.update(id_estabelecimento='PF:RS1',tipo_pessoa='PF',cnpj=None,
                registros_mapa=['RS1'],datas_concessao_registro=['1926-05-31','2020-01-01'],vinicola_definicao_principal=True,
                cantina_vinho=False,primeira_data_concessao_producao_vinho='2020-01-01')
            result=write_parquet(connection,[row],SIP_SCHEMA,Path(directory)/'p.parquet','id_estabelecimento')
            self.assertEqual(result['linhas'],1)
            actual=connection.execute('SELECT cnpj,tipo_pessoa,len(datas_concessao_registro) FROM read_parquet(?)',[str(Path(directory)/'p.parquet')]).fetchone()
            self.assertEqual(actual,(None,'PF',2));connection.close()
        self.assertEqual(parse_receita_date('00000000'),(None,True))
        self.assertEqual(parse_receita_date('20200230'),(None,True))

    def test_unmatched_pj_is_kept_with_sipeagro_territory(self):
        from types import SimpleNamespace
        rows=[{'atividade':'PRODUTOR OU ELABORADOR','categoria':'VINHO','legislacao':WINE_LAW,
            'data_concessao_registro':'2020-01-01','codigo_registro':'RS1','razao_social':'Teste',
            'municipio':'Bento Gonçalves','uf':'RS'}]
        p=profile(rows);p.update(cnpj='11222333000181',id_estabelecimento='PJ:11222333000181',
            tipo_pessoa='PJ',unidade_identificacao='cnpj_completo',linhas_originais=rows)
        territory=SimpleNamespace(names={'4302105':'Bento Gonçalves'},ufs={'4302105':'RS'},
            resolve=lambda uf,name:{'codigo_ibge':'4302105','uf':uf,'metodo':'municipio_nome_uf','candidatos':['4302105']})
        row=sip_record(p,None,None,territory,{'4302105'})
        self.assertEqual(row['receita_correspondencia'],'nao_localizado')
        self.assertEqual(row['codigo_ibge'],'4302105')
        self.assertIsNone(row['situacao_cadastral_codigo'])

if __name__=='__main__':unittest.main()
