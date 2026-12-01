"""Análise retrospectiva nominal por município, sem modificar o dashboard.

Execute: python -X utf8 analise_crescimento_economico.py
Requer duckdb e matplotlib (dependências de pesquisa declaradas no projeto).
"""
import argparse
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parent
# Dependências locais desta análise são opcionais; instalações normais também funcionam.
DEPS=ROOT/'artifacts/analise_crescimento_economico/deps'
if DEPS.exists():sys.path.insert(0,str(DEPS))
sys.path.insert(0,str(ROOT/'src'))
from vinhos_rs.analysis.growth_analysis import run

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--min-grupo',type=int,default=10,help='Sinalizar estimativas com N válido inferior a este limiar; não excluir.')
    parser.add_argument('--processos-graficos',type=int,default=3,help='Processos independentes de renderização; use 1 para execução sequencial.')
    args=parser.parse_args()
    run(ROOT,args.min_grupo,args.processos_graficos)
