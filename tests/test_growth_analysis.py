"""Validação de fórmulas, médias municipais, ausências, sinais e extremos."""
import math
import unittest
import duckdb

from vinhos_rs.analysis.growth_analysis import check_source,build,statistics,verify_results,records


def fixture(extra=False):
    c=duckdb.connect()
    c.execute('''CREATE TABLE painel(codigo_ibge VARCHAR,nome_municipio VARCHAR,sigla_uf VARCHAR,ano INTEGER,
      n_produtores_vinho_sipeagro INTEGER,tem_produtores_vinho_sipeagro BOOLEAN,grupo_vitivinicola VARCHAR,
      ano_referencia_caracterizacao INTEGER,caracterizacao_historica_observada BOOLEAN,
      pib DOUBLE,pib_per_capita DOUBLE,vab_agropecuaria DOUBLE,vab_industria DOUBLE,
      vab_servicos_exceto_administracao_publica DOUBLE,vab_administracao_publica DOUBLE,vab_total DOUBLE)''')
    cities=[('4302105','RS',2,'vinho_e_uva',100,200),('3106200','MG',0,'nenhuma_identificada',1000,1200),
            ('3550308','SP',1,'somente_vinho',10000,11000),('3304557','RJ',0,'nenhuma_identificada',400,500)]
    if extra:cities += [('2404507','RN',0,'nenhuma_identificada',100,110),('2929206','BA',0,'nenhuma_identificada',100,110),('5204250','GO',0,'nenhuma_identificada',100,10100)]
    for index,(code,uf,producers,group,start,end) in enumerate(cities):
        for year in [2002,2010,2019,2021,2023]:
            gdp=start if year==2002 else end if year==2010 else end*1.2
            agro=0 if index==0 and year==2002 else 0 if index==1 and year in [2010,2021] else 10
            industry=-10 if index==2 and year==2002 else 20
            total=0 if index==0 and year==2002 else -100 if index==2 and year==2019 else 100
            sectors=[agro,industry,40,30,total] if year<=2021 else [None]*5
            c.execute('INSERT INTO painel VALUES ('+','.join(['?']*16)+')',
                [code,'Municipio '+code,uf,year,producers,producers>0,group,2026,False,gdp,gdp/10,*sectors])
    check_source(c);build(c);statistics(c,10);verify_results(c)
    return c


class GrowthAnalysisTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.c=fixture(True)
    @classmethod
    def tearDownClass(cls):cls.c.close()

    def test_accumulated_and_cagr_use_year_difference(self):
        row=records(self.c,"SELECT * FROM taxas_municipais WHERE codigo_ibge='4302105' AND indicador='pib' AND ano_inicial=2002 AND ano_final=2010")[0]
        self.assertAlmostEqual(row['crescimento_acumulado_pct'],100)
        self.assertAlmostEqual(row['cagr_pct_ano'],100*(2**(1/8)-1))

    def test_zero_initial_is_missing_rate_but_zero_final_is_valid(self):
        zero=self.c.execute("SELECT crescimento_acumulado_pct,cagr_pct_ano,status_crescimento FROM taxas_municipais WHERE codigo_ibge='4302105' AND indicador='vab_agropecuaria' AND ano_inicial=2002 AND ano_final=2010").fetchone()
        self.assertEqual(zero,(None,None,'denominador_zero'))
        final=self.c.execute("SELECT crescimento_acumulado_pct,cagr_pct_ano FROM taxas_municipais WHERE codigo_ibge='3106200' AND indicador='vab_agropecuaria' AND ano_inicial=2002 AND ano_final=2010").fetchone()
        self.assertEqual(final,(-100.,-100.))

    def test_negative_values_not_deleted_or_used_in_real_cagr(self):
        row=self.c.execute("SELECT crescimento_acumulado_pct,cagr_pct_ano,status_cagr FROM taxas_municipais WHERE codigo_ibge='3550308' AND indicador='vab_industria' AND ano_inicial=2002 AND ano_final=2010").fetchone()
        self.assertEqual(row,(-300.,None,'base_negativa'))
        share=self.c.execute("SELECT participacao_pct FROM participacoes_municipais WHERE codigo_ibge='3550308' AND indicador='vab_industria' AND ano=2019").fetchone()[0]
        self.assertEqual(share,-20.)

    def test_index_is_unweighted_mean_of_individual_indices(self):
        row=records(self.c,"SELECT * FROM indices_agregados WHERE geografia='BR' AND comparacao='A' AND grupo='com_vinho' AND indicador='pib' AND ano_inicial=2002 AND ano_final=2010 AND ano=2010")[0]
        self.assertAlmostEqual(row['media'],155.)
        self.assertAlmostEqual(row['mediana'],155.)
        self.assertEqual(row['n_validos'],2)
        summary=records(self.c,"SELECT * FROM resumo_taxas_completo WHERE geografia='BR' AND comparacao='A' AND grupo='com_vinho' AND indicador='pib' AND ano_inicial=2002 AND ano_final=2010 AND tipo_taxa='crescimento_acumulado'")[0]
        self.assertAlmostEqual(summary['media'],55.)
        self.assertAlmostEqual(summary['desvio_padrao'],math.sqrt(4050))
        self.assertAlmostEqual(summary['p25'],32.5)
        self.assertAlmostEqual(summary['p75'],77.5)
        self.assertTrue(summary['poucas_observacoes'])

    def test_empty_groups_not_converted_to_zero_statistics(self):
        row=records(self.c,"SELECT * FROM resumo_taxas_completo WHERE geografia='MG' AND comparacao='C' AND grupo='mais_de_dez' LIMIT 1")[0]
        self.assertEqual(row['n_validos'],0)
        self.assertIsNone(row['media']);self.assertIsNone(row['mediana'])

    def test_outlier_stays_in_mean_and_differences_are_percentage_points(self):
        row=records(self.c,"SELECT * FROM resumo_taxas_completo WHERE geografia='BR' AND comparacao='A' AND grupo='sem_vinho' AND indicador='pib' AND ano_inicial=2002 AND ano_final=2010 AND tipo_taxa='crescimento_acumulado'")[0]
        self.assertAlmostEqual(row['media'],2013.)
        self.assertEqual(row['n_extremos'],1)
        difference=records(self.c,"SELECT * FROM diferencas_com_sem WHERE geografia='BR' AND indicador='pib' AND ano_inicial=2002 AND ano_final=2010 AND tipo_taxa='crescimento_acumulado'")[0]
        self.assertAlmostEqual(difference['diferenca_medias_pp'],55.-2013.)

    def test_missing_intermediate_index_is_missing_and_not_imputed(self):
        row=records(self.c,"SELECT * FROM indices_agregados WHERE geografia='BR' AND comparacao='A' AND grupo='com_vinho' AND indicador='pib' AND ano_inicial=2002 AND ano_final=2010 AND ano=2003")[0]
        self.assertIsNone(row['media']);self.assertEqual(row['n_validos'],0)
        self.assertTrue(row['amostra_varia_no_tempo'])
        share=self.c.execute("SELECT participacao_pct FROM participacoes_municipais WHERE codigo_ibge='4302105' AND indicador='vab_industria' AND ano=2002").fetchone()[0]
        self.assertIsNone(share)


if __name__=='__main__':unittest.main()
