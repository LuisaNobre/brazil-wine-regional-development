"""Diagnóstico reproduzível dos CSVs de estabelecimentos da Receita Federal.

Executar na raiz: python -m vinhos_rs.ingestion.cnpj
Usa leitura sequencial; não carrega os arquivos nacionais na memória.
"""
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path
import csv
import json
import time
try:
    from .receita_files import establishment_files
except ImportError:
    from receita_files import establishment_files

COLUMNS = [
    'cnpj_basico', 'cnpj_ordem', 'cnpj_dv', 'matriz_filial', 'nome_fantasia',
    'situacao_cadastral', 'data_situacao', 'motivo_situacao', 'cidade_exterior',
    'pais', 'inicio_atividade', 'cnae_principal', 'cnaes_secundarios',
    'tipo_logradouro', 'logradouro', 'numero', 'complemento', 'bairro', 'cep',
    'uf', 'municipio_receita', 'ddd_1', 'telefone_1', 'ddd_2', 'telefone_2',
    'ddd_fax', 'fax', 'email', 'situacao_especial', 'data_situacao_especial',
]
SOURCE = 'https://www.gov.br/receitafederal/dados/cnpj-metadados.pdf'
WINE = {'1112700': 'Fabricação de vinho'}


def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding='utf-8')


def run(root=Path.cwd()):
    started = time.monotonic()
    folder = root / 'dados/receita_cnpj'
    output = root / 'artifacts/cnpj'
    paths = establishment_files(folder)
    if not paths:
        raise FileNotFoundError('Nenhum arquivo de estabelecimentos encontrado.')
    with (folder / 'municipios.csv').open(encoding='utf-8-sig', newline='') as f:
        pairs = list(csv.reader(f, delimiter=';', strict=True))
    if any(len(row) != 2 for row in pairs):
        raise ValueError('Tabela de municípios não tem duas colunas.')
    municipalities = dict(pairs)
    if len(municipalities) != len(pairs):
        raise ValueError('Códigos repetidos na tabela de municípios.')
    uf, status, matrix, quality = Counter(), Counter(), Counter(), Counter()
    municipal, primary, secondary, openings, wine = Counter(), Counter(), Counter(), Counter(), Counter()
    files = []
    today = date.today()
    for path in paths:
        count = rs = invalid = 0
        with path.open(encoding='latin-1', newline='') as f:
            for row in csv.reader(f, delimiter=';', strict=True):
                count += 1
                if len(row) != len(COLUMNS):
                    invalid += 1
                    continue
                uf[row[19]] += 1
                if row[19] != 'RS':
                    continue
                rs += 1
                situation = row[5]
                active = situation == '02'
                municipality = row[20]
                status[situation] += 1
                matrix[row[3]] += 1
                municipal[(municipality, situation)] += 1
                primary[(row[11], situation)] += 1
                secondary_codes = {v.strip() for v in row[12].split(',') if v.strip()}
                for cnae in secondary_codes:
                    secondary[(cnae, situation)] += 1
                for cnae in WINE:
                    role = 'principal' if row[11] == cnae else ('secundario_apenas' if cnae in secondary_codes else None)
                    if role:
                        wine[(municipality, cnae, role, situation)] += 1
                if municipality not in municipalities:
                    quality['municipio_sem_correspondencia'] += 1
                for index, size, label in [(0,8,'cnpj_basico'),(1,4,'cnpj_ordem'),(2,2,'cnpj_dv'),(11,7,'cnae_principal'),(18,8,'cep')]:
                    if not (len(row[index]) == size and row[index].isascii() and row[index].isdigit()):
                        quality[label + '_formato_invalido_ou_ausente'] += 1
                try:
                    raw = row[10]
                    if len(raw) != 8 or not raw.isdigit():
                        raise ValueError()
                    opening = datetime.strptime(raw, '%Y%m%d').date()
                    if opening > today:
                        quality['inicio_atividade_futuro'] += 1
                    openings[(str(opening.year), situation)] += 1
                except ValueError:
                    quality['inicio_atividade_invalido_ou_ausente'] += 1
                if not row[14].strip():
                    quality['logradouro_ausente'] += 1
                if not row[15].strip() or row[15].strip().upper() in {'S/N', 'SN', 'S/N.'}:
                    quality['numero_ausente_ou_sem_numero'] += 1
        files.append({'arquivo': path.name, 'bytes': path.stat().st_size, 'registros': count, 'registros_rs': rs, 'linhas_fora_layout': invalid})
        save(output / 'progress.json', {'concluidos': files, 'total_arquivos': len(paths)})
        print(f'{path.name}: {count:,} registros; RS: {rs:,}', flush=True)
    def table(counter, names):
        return [dict(zip(names, key if isinstance(key, tuple) else (key,)), registros=value) for key, value in sorted(counter.items())]
    summary = {'gerado_em_utc': datetime.now(timezone.utc).isoformat(), 'fonte_layout': SOURCE,
        'data_referencia_base': None, 'encoding_estabelecimentos': 'latin-1', 'encoding_municipios': 'utf-8-sig',
        'unidade_contagem': 'registros de estabelecimentos; duplicidade de CNPJ ainda não verificada',
        'arquivos': files, 'total_registros': sum(f['registros'] for f in files),
        'rs_registros': sum(status.values()), 'rs_ativos': status['02'],
        'situacao_rs': dict(status), 'matriz_filial_rs': dict(matrix), 'qualidade_rs': dict(quality),
        'municipios_rs_no_cadastro': len({key[0] for key in municipal}),
        'duracao_segundos': round(time.monotonic() - started, 2)}
    save(output / 'diagnostico.json', summary)
    save(output / 'ufs.json', table(uf, ['uf']))
    save(output / 'municipios.json', [dict(row, municipio=municipalities.get(row['municipio_receita'])) for row in table(municipal, ['municipio_receita','situacao'])])
    save(output / 'cnae_principal.json', table(primary, ['cnae','situacao']))
    save(output / 'cnae_secundario.json', table(secondary, ['cnae','situacao']))
    save(output / 'coortes_abertura.json', table(openings, ['ano_inicio','situacao_atual']))
    save(output / 'fabricacao_vinho.json', [dict(row, municipio=municipalities.get(row['municipio_receita']), atividade=WINE[row['cnae']]) for row in table(wine, ['municipio_receita','cnae','papel','situacao'])])
    save(root / 'docs/cnpj-layout.json', {'fonte': SOURCE, 'delimitador': ';', 'cabecalho': False, 'colunas': [{'posicao': i+1, 'nome': name} for i,name in enumerate(COLUMNS)]})
    print('Diagnóstico concluído. Resultados locais em artifacts/cnpj.', flush=True)


if __name__ == '__main__':
    run()
