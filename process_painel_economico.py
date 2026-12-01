"""Agrega cadastros atuais por município e preserva o painel histórico do PIB.

Execute: python process_painel_economico.py
As características cadastrais são estáticas, referentes a 2026, não a cada ano do PIB.
Não calcula crescimento econômico e não modifica o dashboard.
"""
import argparse
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'src'))
from vinhos_rs.analysis.economic_panel import run

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--expected-pib-rows',type=int,default=122466,
        help='Total de linhas esperado; ajuste explicitamente ao usar futuras publicações do PIB.')
    args=parser.parse_args()
    run(ROOT,args.expected_pib_rows)
