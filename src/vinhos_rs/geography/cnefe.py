"""Referência local de CEPs do CNEFE 2022 padronizado pelo IPEA (v0.4.1)."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import unicodedata
from urllib.request import Request, urlopen

RELEASE = 'https://github.com/ipea/padronizacao_cnefe/releases/download/v0.4.1/'
FILES = ['municipio_cep.parquet', 'municipio_logradouro_cep.parquet']


def normalize(value):
    return re.sub(r'[^A-Z0-9]', '', unicodedata.normalize('NFKD', value or '').encode('ascii', 'ignore').decode().upper())


def street_key(value):
    words = unicodedata.normalize('NFKD', value or '').encode('ascii', 'ignore').decode().upper().split()
    if words:
        first = words[0].rstrip('.')
        words[0] = {'R':'RUA', 'AV':'AVENIDA', 'EST':'ESTRADA', 'ROD':'RODOVIA', 'TRAV':'TRAVESSA', 'TV':'TRAVESSA', 'LIN':'LINHA'}.get(first, first)
    return normalize(' '.join(words))


def prepare(folder):
    folder.mkdir(parents=True, exist_ok=True)
    sources = []
    for filename in FILES:
        path = folder / filename
        url = RELEASE + filename
        if not path.exists():
            partial = folder / (filename + '.partial')
            with urlopen(Request(url, headers={'User-Agent':'VinhosRS/0.1'}), timeout=60) as response, partial.open('wb') as target:
                shutil.copyfileobj(response, target)
            partial.replace(path)
        with path.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        sources.append({'arquivo': filename, 'url': url, 'bytes': path.stat().st_size, 'sha256': digest})
    (folder / 'sources.json').write_text(json.dumps({'versao':'v0.4.1', 'origem':'CNEFE 2022 / IBGE, padronização IPEA', 'arquivos':sources}, ensure_ascii=False, indent=2), encoding='utf-8')


def references(folder, ceps):
    import duckdb
    prepare(folder)
    connection = duckdb.connect()
    connection.execute('CREATE TABLE wanted(cep VARCHAR)')
    connection.executemany('INSERT INTO wanted VALUES (?)', [(v,) for v in ceps])
    by_cep, by_street = {}, {}
    for filename in FILES:
        table = connection.execute("SELECT p.* FROM read_parquet(?) p JOIN wanted w ON replace(p.cep, '-', '') = w.cep", [str(folder / filename)])
        names = [col[0] for col in table.description]
        for values in table.fetchall():
            row = dict(zip(names, values))
            key = (row['cep'].replace('-', ''), normalize(row['municipio']), row['estado'])
            if 'logradouro' in row:
                key = (*key, street_key(row['logradouro']))
                by_street.setdefault(key, []).append(row)
            else:
                if key in by_cep:
                    raise ValueError(f'CEP municipal ambíguo no CNEFE: {key}')
                by_cep[key] = row
    connection.close()
    return by_cep, by_street


def payload_for(record, municipality, by_cep, by_street):
    key = (record['cep'], normalize(record['municipio']), record['uf'])
    street = street_key(' '.join([record['tipo_logradouro'], record['logradouro']]))
    candidates = by_street.get((*key, street), [])
    # Nunca escolhe arbitrariamente entre logradouros ambíguos.
    row = candidates[0] if len(candidates) == 1 else by_cep.get(key)
    if not row:
        return None
    return {'cep':record['cep'], 'state':record['uf'], 'city_ibge':municipality,
        'lat':row['lat'], 'lng':row['lon'],
        'address':row.get('logradouro', ''),
        'dispersao_metros':row['desvio_metros'], 'enderecos_referencia':row['n_casos'],
        'fonte':'IPEA v0.4.1 / CNEFE 2022 (IBGE)'}
