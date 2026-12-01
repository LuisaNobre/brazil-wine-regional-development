"""Consolida SIPEAGRO/Receita nacionais usando somente os arquivos locais.

Execute: python process_vinicolas.py
Saídas em outputs.processed de config/analysis.json. Não modifica site/.
"""
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'src'))
from vinhos_rs.analysis.winery_panel import run

if __name__=='__main__':run(ROOT)
