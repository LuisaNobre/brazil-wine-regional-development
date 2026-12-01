"""Extrai o recorte de vinho, preserva endereços e verifica CNPJ repetido.

O pré-filtro binário examina registros CSV completos (incluindo campos com
quebras de linha). A seleção definitiva usa csv.reader e CNAEs exatos.
"""
import csv
from datetime import datetime, timezone
import io
import json
from pathlib import Path
try:
    from .receita_files import establishment_files
except ImportError:
    from receita_files import establishment_files

WINE_CNAE = '1112700'
STATUS = {'01': 'Nula', '02': 'Ativa', '03': 'Suspensa', '04': 'Inapta', '08': 'Baixada'}


def csv_candidates(path, cnpj_basics=None, cnae_codes=None, stats=None, hasher=None):
    pending = bytearray()
    odd = False
    with path.open('rb') as source:
        for line in source:
            if hasher is not None:hasher.update(line)
            if pending:
                pending.extend(line)
                odd ^= bool(line.count(b'"') % 2)
                if odd:
                    continue
                record = bytes(pending)
                pending.clear()
            else:
                odd = bool(line.count(b'"') % 2)
                if odd:
                    pending.extend(line)
                    continue
                record = line
            if stats is not None:stats['registros_lidos']=stats.get('registros_lidos',0)+1
            basic_match=cnpj_basics is not None and record[:16].split(b';', 1)[0].strip().strip(b'"') in cnpj_basics
            codes=cnae_codes if cnae_codes is not None else ([b'1112700'] if cnpj_basics is None else [])
            candidate=basic_match or any(code in record for code in codes)
            if candidate:
                yield from csv.reader(io.StringIO(record.decode('latin-1'), newline=''), delimiter=';', strict=True)
    if pending:
        raise ValueError(f'Registro CSV não terminado: {path}')


def run(root=Path.cwd()):
    folder = root / 'dados/receita_cnpj'
    output = root / 'artifacts/cnpj'
    output.mkdir(parents=True, exist_ok=True)
    with (folder / 'municipios.csv').open(encoding='utf-8-sig', newline='') as f:
        municipalities = dict(csv.reader(f, delimiter=';'))
    seen, duplicates, conflicts, sources = {}, [], [], []
    paths = establishment_files(folder)
    for path in paths:
        cache = output / 'wine_parts' / (path.stem + '.json')
        signature = {'bytes': path.stat().st_size, 'mtime_ns': path.stat().st_mtime_ns, 'schema': 3}
        part = json.loads(cache.read_text(encoding='utf-8')) if cache.exists() else {}
        if part.get('signature') != signature:
            records = []
            for row in csv_candidates(path):
                if len(row) != 30:
                    raise ValueError(f'Candidato fora do leiaute: {path.name}')
                if row[19] == 'EX':
                    continue
                secondary = {v.strip() for v in row[12].split(',') if v.strip()}
                if row[11] != WINE_CNAE and WINE_CNAE not in secondary:
                    continue
                records.append({
                    'cnpj': ''.join(row[:3]), 'nome_fantasia': row[4],
                    'matriz_filial': 'Matriz' if row[3] == '1' else 'Filial',
                    'situacao_codigo': row[5], 'situacao': STATUS.get(row[5], 'Desconhecida'),
                    'data_situacao': row[6], 'inicio_atividade': row[10],
                    'cnae_principal': row[11], 'cnaes_secundarios': sorted(secondary),
                    'papel_vinho': 'principal' if row[11] == WINE_CNAE else 'secundario',
                    'tipo_logradouro': row[13], 'logradouro': row[14], 'numero': row[15],
                    'complemento': row[16], 'bairro': row[17], 'cep': row[18],
                    'uf': row[19], 'municipio_receita': row[20], 'municipio': municipalities.get(row[20]),
                })
            part = {'signature': signature, 'records': records}
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(json.dumps(part, ensure_ascii=False), encoding='utf-8')
        for record in part['records']:
            key = record['cnpj']
            if key in seen:
                duplicates.append({'cnpj': key, 'arquivo': path.name})
                if seen[key] != record:
                    conflicts.append(key)
            else:
                seen[key] = record
        sources.append({'arquivo': path.name, **signature, 'registros_vinho': len(part['records'])})
        print(f'{path.name}: {len(part["records"])} registros de vinho no Brasil', flush=True)
    if conflicts:
        raise ValueError(f'CNPJs repetidos com dados conflitantes: {len(set(conflicts))}; revisar antes de mapear.')
    result = {'gerado_em_utc': datetime.now(timezone.utc).isoformat(), 'data_referencia_base': None,
        'cnae': WINE_CNAE, 'fontes': sources, 'duplicatas_identicas': duplicates,
        'records': sorted(seen.values(), key=lambda r: r['cnpj'])}
    (output / 'wine_establishments.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    active = [r for r in result['records'] if r['situacao_codigo'] == '02']
    print(f'Concluído: {len(seen)} CNPJs únicos; {len(active)} ativos; {len(set(r["cep"] for r in active))} CEPs ativos; {len(duplicates)} duplicatas.', flush=True)


if __name__ == '__main__':
    run()
