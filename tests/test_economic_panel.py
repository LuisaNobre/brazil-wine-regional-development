"""Casos substantivos de sobreposição, classificação e separação temporal."""
import unittest
import duckdb

from vinhos_rs.analysis.economic_panel import verify_inputs,build,validate,records


def fixture(extra_municipality=False):
    connection=duckdb.connect()
    connection.execute('''CREATE TABLE pib (
      codigo_ibge VARCHAR,ano INTEGER,nome_municipio VARCHAR,sigla_uf VARCHAR,nome_uf VARCHAR,
      codigo_uf INTEGER,codigo_grande_regiao INTEGER,nome_grande_regiao VARCHAR,
      pib DECIMAL(24,3),vab_industria DECIMAL(24,3))''')
    for code,uf,state in [('4302105','RS',43),('3106200','MG',31),('3550308','SP',35),('3304557','RJ',33)]:
        for year in [2002,2003]:
            connection.execute('INSERT INTO pib VALUES (?,?,?,?,?,?,?,?,?,?)',
                [code,year,'Nome '+code,uf,uf,state,3,'Regiao',1234.567,None])
    connection.execute('''CREATE TABLE sipeagro (
      id_estabelecimento VARCHAR,cnpj VARCHAR,tipo_pessoa VARCHAR,codigo_ibge VARCHAR,municipio_ibge VARCHAR,
      vinicola_definicao_principal BOOLEAN,cantina_vinho BOOLEAN,situacao_cadastral_codigo VARCHAR,
      territorio_divergente BOOLEAN,territorio_ambiguo BOOLEAN,
      primeira_data_concessao_producao_vinho DATE,referencia_sipeagro VARCHAR)''')
    connection.execute('''INSERT INTO sipeagro VALUES
      ('PJ:11222333000181','11222333000181','PJ','4302105','A',true,true,'02',false,false,'2021-01-01','2026-11'),
      ('PF:MG1',NULL,'PF','3106200','B',true,false,NULL,false,false,'2001-01-01','2026-11'),
      ('PF:MG2',NULL,'PF','3106200','B',true,false,NULL,false,false,'2022-01-01','2026-11'),
      ('PJ:55222333000181','55222333000181','PJ','4302105','A',true,false,NULL,false,false,'2020-01-01','2026-11'),
      ('PF:RJ1',NULL,'PF','3304557','D',false,true,NULL,false,false,'1926-05-31','2026-11'),
      ('PJ:66222333000181','66222333000181','PJ',NULL,'X',true,false,'02',true,false,'1990-01-01','2026-11')''')
    connection.execute('''CREATE TABLE cnpj (
      cnpj VARCHAR,codigo_ibge VARCHAR,municipio_ibge VARCHAR,uf_receita VARCHAR,
      fabricacao_vinho_principal BOOLEAN,fabricacao_vinho_secundario BOOLEAN,
      cultivo_uva_principal BOOLEAN,cultivo_uva_secundario BOOLEAN,
      situacao_cadastral_codigo VARCHAR,data_inicio_atividade DATE,referencia_receita VARCHAR)''')
    connection.execute('''INSERT INTO cnpj VALUES
      ('11222333000181','4302105','A','RS',true,true,true,true,'02','2018-01-01','2026-11'),
      ('22222333000181','3106200','B','MG',false,false,true,false,'08','1900-01-01','2026-11'),
      ('33222333000181','3550308','C','SP',false,false,false,true,'02','2010-01-01','2026-11'),
      ('44222333000181','3304557','D','RJ',true,false,false,false,'08','1950-01-01','2026-11'),
      ('77222333000181',NULL,NULL,'EX',true,false,false,false,'02','2010-01-01','2026-11')''')
    if extra_municipality:
        connection.execute("INSERT INTO cnpj VALUES ('88222333000181','4305108','Fora do PIB','RS',true,false,false,false,'02','2020-01-01','2026-11')")
    return connection


class EconomicPanelTest(unittest.TestCase):
    def build(self,extra=False):
        c=fixture(extra);references=verify_inputs(c,8)
        metadata,binaries,groups=build(c,references)
        checks=validate(c,metadata,binaries,groups)
        self.addCleanup(c.close)
        return c,checks

    def test_overlap_does_not_multiply_entities_and_status_unknown_is_separate(self):
        c,_=self.build()
        row=records(c,"SELECT * FROM caracterizacao WHERE codigo_ibge='4302105'")[0]
        self.assertEqual(row['n_fabricacao_vinho_cnae_principal'],1)
        self.assertEqual(row['n_fabricacao_vinho_cnae_secundario'],1)
        self.assertEqual(row['n_fabricacao_vinho_cnae_secundario_apenas'],0)
        self.assertEqual(row['n_fabricacao_vinho_cnpj'],1)
        self.assertEqual(row['n_cultivo_uva_cnpj'],1)
        self.assertEqual(row['n_estabelecimentos_identificados_distintos'],2)
        self.assertEqual(row['n_estabelecimentos_presentes_ambas_fontes'],1)
        self.assertEqual(row['n_produtores_vinho_pj_sem_situacao'],1)
        self.assertEqual(row['n_produtores_vinho_pj_nao_ativos'],0)

    def test_four_exclusive_groups_and_inactive_grape_not_used(self):
        c,_=self.build()
        groups=dict(c.execute('SELECT codigo_ibge,grupo_vitivinicola FROM caracterizacao').fetchall())
        self.assertEqual(groups,{'4302105':'vinho_e_uva','3106200':'somente_vinho','3550308':'somente_uva','3304557':'nenhuma_identificada'})
        row=records(c,"SELECT * FROM caracterizacao WHERE codigo_ibge='3106200'")[0]
        self.assertEqual(row['n_produtores_vinho_registros_pf'],2)
        self.assertEqual(row['n_cultivo_uva_cnpj_ativos'],0)
        self.assertEqual(row['n_cultivo_uva_cnpj_demais_situacoes'],1)
        alt=c.execute("SELECT grupo_cnae_fabricacao_vinho_todas_situacoes FROM caracterizacao WHERE codigo_ibge='3304557'").fetchone()[0]
        self.assertEqual(alt,'somente_vinho')

    def test_dates_are_distinct_and_cantina_does_not_supply_production_date(self):
        c,_=self.build()
        row=records(c,"SELECT * FROM caracterizacao WHERE codigo_ibge='3304557'")[0]
        self.assertIsNone(row['ano_primeira_concessao_producao_vinho'])
        self.assertEqual(row['ano_inicio_cadastral_fabricacao_vinho_mais_antigo'],1950)
        self.assertIsNone(row['ano_inicio_cadastral_fabricacao_vinho_ativos_mais_antigo'])
        a=c.execute("SELECT DISTINCT ano_primeira_concessao_producao_vinho,ano_referencia_caracterizacao,caracterizacao_historica_observada FROM painel WHERE codigo_ibge='4302105'").fetchall()
        self.assertEqual(a,[(2020,2026,False)])
        self.assertEqual(c.execute('SELECT count(*) FROM painel WHERE vab_industria IS NULL').fetchone()[0],8)

    def test_valid_municipality_outside_pib_kept_without_fabricating_panel_rows(self):
        c,checks=self.build(True)
        self.assertEqual(checks['municipios_caracterizacao'],5)
        self.assertEqual(checks['linhas_painel_saida'],8)
        self.assertFalse(c.execute("SELECT municipio_presente_pib FROM caracterizacao WHERE codigo_ibge='4305108'").fetchone()[0])

    def test_input_duplicates_fail_instead_of_silently_joining(self):
        c=fixture();self.addCleanup(c.close)
        c.execute('INSERT INTO pib SELECT * FROM pib LIMIT 1')
        with self.assertRaisesRegex(ValueError,'duplicada'):verify_inputs(c,9)


if __name__=='__main__':unittest.main()
