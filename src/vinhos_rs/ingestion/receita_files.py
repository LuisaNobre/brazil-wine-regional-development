"""Descoberta explícita das dez partes, independente de caixa/plural do nome."""
from pathlib import Path
import re

def establishment_files(folder, require_complete=False):
    parts={}
    for path in Path(folder).glob('*.csv'):
        match=re.fullmatch(r'esta?belecimentos?(\d)\.csv',path.name,re.IGNORECASE)
        # Também aceita a grafia histórica usada no projeto.
        if not match:match=re.fullmatch(r'estalecimento(\d)\.csv',path.name,re.IGNORECASE)
        if not match:continue
        part=int(match[1])
        if part in parts:raise ValueError(f'Duas cópias da parte {part}: {parts[part].name}, {path.name}')
        parts[part]=path
    if require_complete and set(parts)!=set(range(10)):
        raise ValueError(f'Esperadas partes 0–9; ausentes: {sorted(set(range(10))-parts.keys())}')
    return [parts[i] for i in sorted(parts)]
