import importlib.util
from pathlib import Path
import unittest

spec=importlib.util.spec_from_file_location('social',Path(__file__).resolve().parents[1]/'src/vinhos_rs/export/social_section.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)


class StateMeans(unittest.TestCase):
    def test_peso_igual_zero_valido_ausencia_excluida_capital_removida(self):
        geography=[{'id':int(code),'regiao-imediata':{'regiao-intermediaria':{'UF':{'sigla':'RS'}}}} for code in ['4314902','4308201','4302105','4305108']]
        records={'4314902':{'IVCAD':.6},'4308201':{'IVCAD':0},'4302105':{'IVCAD':None},'4305108':{'IVCAD':.3}}
        result=module.state_means(records,geography,['IVCAD'])['RS']
        self.assertAlmostEqual(result['completo']['indices']['IVCAD'],.3)
        self.assertEqual(result['completo']['cobertura']['IVCAD'],{'validos':3,'total':4})
        self.assertAlmostEqual(result['sem_capital']['indices']['IVCAD'],.15)
        self.assertEqual(result['sem_capital']['cobertura']['IVCAD'],{'validos':2,'total':3})
        self.assertIsNone(module.state_means({},geography,['IVCAD'])['RS']['completo']['indices']['IVCAD'])


if __name__=='__main__':unittest.main()
