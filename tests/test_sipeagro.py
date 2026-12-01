from collections import defaultdict
import unittest

from vinhos_rs.ingestion.sipeagro import profile, match, normalize_cnpj, valid_cnpj, locality_compatible, WINE_LAW


def row(activity, category='VINHO', law=WINE_LAW, municipality='Bento Gonçalves'):
    return {'atividade':activity, 'categoria':category, 'legislacao':law,
        'codigo_registro':'RS0000001', 'razao_social':'VINÍCOLA DE TESTE',
        'municipio':municipality, 'classificacao':'FERMENTADO ALCÓOLICO'}


class SipeagroTest(unittest.TestCase):
    def test_um_cnpj_preserva_todas_as_atividades_sem_prioridade(self):
        result = profile([row('CANTINA'),row('CANTINA'),row('PRODUTOR OU ELABORADOR'),row('ENGARRAFADOR OU ENVASADOR')])
        self.assertEqual(set(result['atividades_vinho']),{'CANTINA','PRODUTOR OU ELABORADOR','ENGARRAFADOR OU ENVASADOR'})
        self.assertEqual(len(result['atividades_vinho']),3)
        self.assertIn('CANTINA',result['atividades'])

    def test_atividade_e_categoria_precisam_estar_na_mesma_linha(self):
        result = profile([row('PRODUTOR OU FABRICANTE','CERVEJA','BEBIDAS EM GERAL'), row('IMPORTADOR')])
        self.assertTrue(result['categoria_vinho'])
        self.assertFalse(result['produtor_vinho'])
        self.assertFalse(result['vinificacao'])
        self.assertEqual(result['atividades_vinho'], ['IMPORTADOR'])

    def test_produtor_cantina_e_importador_sao_preservados_sem_classificacao_unica(self):
        self.assertEqual(set(profile([row('PRODUTOR OU ELABORADOR'),row('IMPORTADOR')])['atividades_vinho']),{'PRODUTOR OU ELABORADOR','IMPORTADOR'})
        self.assertEqual(profile([row('CANTINA')])['atividades_vinho'],['CANTINA'])
        self.assertEqual(profile([row('POSTO DE VINIFICAÇÃO')])['atividades_vinho'],['POSTO DE VINIFICAÇÃO'])
        self.assertEqual(profile([row('PRODUTOR OU FABRICANTE','CERVEJA','BEBIDAS EM GERAL')])['atividades_vinho'],[])
        self.assertIsNone(profile([row('PRODUTOR OU ELABORADOR')])['situacao_registro'])

    def test_matriz_filial_nao_herdam_registro_pelo_cnpj_basico(self):
        profiles = {'11222333000181':profile([row('PRODUTOR OU ELABORADOR')])}
        basic = {'11222333':{'11222333000181'}}
        exact = match({'cnpj':'11.222.333/0001-81','municipio':'Bento Goncalves'},profiles,basic)
        self.assertTrue(exact['produtor_vinho'])
        related = match({'cnpj':'11222333000262','municipio':'Bento Gonçalves'},profiles,basic)
        self.assertEqual(related['tipo_correspondencia'],'cnpj_basico')
        self.assertFalse(related['categoria_vinho'])
        self.assertEqual(related['registros'],[])
        self.assertEqual(related['razoes_sociais'],[])
        missing = match({'cnpj':'22333444000181','municipio':'Bento Gonçalves'},profiles,basic)
        self.assertEqual(missing['tipo_correspondencia'],'nenhuma')

    def test_distritos_nao_sao_falsas_divergencias_municipais(self):
        districts = {'VALEDOSVINHEDOS':{'BENTOGONCALVES'},'TUIUTY':{'BENTOGONCALVES'},'SAOPEDRO':{'BENTOGONCALVES','OUTROMUNICIPIO'}}
        municipalities = {'BENTOGONCALVES','FARROUPILHA'}
        self.assertEqual(locality_compatible('Bento Goncalves','Vale dos Vinhedos',districts,municipalities),(True,True))
        self.assertEqual(locality_compatible('Bento Goncalves','Tuiuti',districts,municipalities),(True,True))
        self.assertEqual(locality_compatible('Bento Goncalves','Farroupilha',districts,municipalities),(False,False))

    def test_cnpj_preserva_zeros_e_nao_aceita_cpf(self):
        self.assertEqual(normalize_cnpj('00.000.001/0001-01'),'00000001000101')
        self.assertIsNone(normalize_cnpj('123.456.789-01'))
        self.assertIsNone(normalize_cnpj('***.***.***-**'))
        self.assertIsNone(normalize_cnpj(11222333000181))
        self.assertTrue(valid_cnpj('11222333000181'))
        self.assertFalse(valid_cnpj('11222333000182'))
        self.assertFalse(valid_cnpj('00000000000000'))
        self.assertFalse(valid_cnpj('123'))


if __name__ == '__main__':
    unittest.main()
