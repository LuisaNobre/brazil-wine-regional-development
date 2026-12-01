"""Agrega vínculos ativos da RAIS por município, sem exportar microdados."""
from collections import Counter
import csv
import json
from pathlib import Path


def aggregate(path, valid_codes):
    total, wine = Counter(), Counter()
    counts = Counter()
    with path.open(encoding='latin-1', newline='') as stream:
        reader = csv.reader(stream, delimiter=',', strict=True)
        header = next(reader)
        municipality = header.index('Município - Código')
        active = header.index('Ind Vínculo Ativo 31/12 - Código')
        cnae = header.index('CNAE 2.0 Subclasse - Codigo')
        for row in reader:
            counts['linhas_lidas'] += 1
            if len(row) != len(header):
                raise ValueError('Linha RAIS fora do leiaute; agregação interrompida.')
            code = row[municipality].strip()
            if code not in valid_codes:
                counts['municipio_nao_relacionado'] += 1
                continue
            counts['linhas_territorio'] += 1
            if row[active].strip() == '1':
                total[valid_codes[code]] += 1
                if row[cnae].strip() == '1112700':
                    wine[valid_codes[code]] += 1
    return {'emprego_total':dict(total), 'emprego_vinho':dict(wine), 'qualidade':dict(counts)}


def run(root=Path.cwd()):
    import sys
    sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
    from vinhos_rs.geography.brazil import references
    paths = list((root/'dados/RAIS').rglob('*.csv'))
    if len(paths) != 1:
        raise ValueError('Esperado um arquivo RAIS; selecione explicitamente a referência antes de combinar arquivos.')
    path = paths[0]
    municipalities,_,_=references(root)
    municipalities=[m for m in municipalities if m['uf'] in {'RS','SC','PR'}]
    codes = {str(m['id'])[:6]:str(m['id']) for m in municipalities}
    if len(codes) != len(municipalities):
        raise ValueError('Prefixos IBGE ambíguos.')
    target = root/'artifacts/municipios/rais.json'
    signature = {'arquivo':path.relative_to(root).as_posix(), 'bytes':path.stat().st_size, 'mtime_ns':path.stat().st_mtime_ns, 'schema':2, 'ufs':['PR','RS','SC']}
    if target.exists() and json.loads(target.read_text(encoding='utf-8')).get('fonte') == signature:
        print('Agregação RAIS reutilizada.',flush=True)
        return
    result = aggregate(path,codes)
    result.update(fonte=signature, ano_referencia=None,
        nota='Vínculos ativos em 31/12 por município do estabelecimento. Contagem de registros de vínculos, não pessoas únicas. O diretório 2025 não confirma o ano de referência; nenhum ano foi atribuído. Microdados anonimizados não foram deduplicados por igualdade de atributos.')
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(f"RAIS: {sum(result['emprego_total'].values()):,} vínculos ativos no Sul; {sum(result['emprego_vinho'].values()):,} no CNAE de vinho.",flush=True)


if __name__ == '__main__':
    run()
