"""Baixa os campos do Bolsa Família da consulta fornecida, sem alterar outras bases."""
import argparse
import csv
import datetime as dt
import hashlib
import io
import json
from pathlib import Path
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parent
BASE = 'https://dadosabertos.mds.gov.br/misocial/'
FIELDS = ['codigo_ibge', 'anomes_s', 'qtd_familias_beneficiarias_bolsa_familia_s',
          'valor_repassado_bolsa_familia_s', 'pbf_vlr_medio_benef_f']


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ano', type=int, default=2026)
    parser.add_argument('--refresh', action='store_true', help='Revalidar cache mesmo com menos de um dia.')
    args = parser.parse_args()
    raw = ROOT / 'dados/CadastroUnicoMDS/BolsaFamilia'
    raw.mkdir(parents=True, exist_ok=True)
    meta_path = raw / f'bolsa_familia_{args.ano}_metadados.json'
    params = [('fq', f'anomes_s:{args.ano}*'), ('fl', ','.join(FIELDS)),
              ('fq', 'valor_repassado_bolsa_familia_s:*'), ('q', '*:*'),
              ('rows', '100000'), ('sort', 'anomes_s desc, codigo_ibge asc'), ('wt', 'csv')]
    url = BASE + '?' + urllib.parse.urlencode(params)
    now = dt.datetime.now(dt.timezone.utc)
    cached = json.loads(meta_path.read_text(encoding='utf-8')) if meta_path.exists() else None
    fresh = cached and (now-dt.datetime.fromisoformat(cached['data_download_utc'])).total_seconds() < 86400
    if fresh and not args.refresh and (raw / cached['arquivo_original']).exists():
        meta = cached
        body = (raw / meta['arquivo_original']).read_bytes()
        if hashlib.sha256(body).hexdigest() != meta['sha256']:
            raise ValueError('Hash do original diverge do registro da coleta.')
        print('Original em cache, sem repetir download.')
    else:
        # Consulta pequena deve passar antes de baixar o lote nacional.
        small_url = BASE + '?' + urllib.parse.urlencode([(k, '2' if k == 'rows' else v) for k, v in params])
        with urllib.request.urlopen(small_url, timeout=45) as response:
            sample = list(csv.DictReader(io.StringIO(response.read().decode('utf-8-sig'))))
        if not sample or set(sample[0]) != set(FIELDS):
            raise ValueError('Consulta pequena sem dados ou estrutura inesperada.')
        count_url = BASE + '?' + urllib.parse.urlencode([(k, '0' if k == 'rows' else 'json' if k == 'wt' else v) for k, v in params])
        with urllib.request.urlopen(count_url, timeout=45) as response:
            count = json.load(response)['response']['numFound']
        if count > 100000:
            raise ValueError('Consulta excede o lote de 100000; requer paginacao.')
        with urllib.request.urlopen(url, timeout=120) as response:
            body = response.read()
            headers = dict(response.headers)
        digest = hashlib.sha256(body).hexdigest()
        filename = f'bolsa_familia_{args.ano}_{digest[:16]}.csv'
        path = raw / filename
        if not path.exists():
            path.write_bytes(body)
        meta = {'url': url, 'parametros': params, 'data_download_utc': now.isoformat(),
                'ano_solicitado': args.ano, 'arquivo_original': filename, 'sha256': digest,
                'http_headers': headers, 'numero_esperado': count,
                'limite': 'Filtro exige valor repassado informado; ausencia nao e zero. Campo de pessoas nao solicitado.'}
    rows = list(csv.DictReader(io.StringIO(body.decode('utf-8-sig'))))
    if not rows or set(rows[0]) != set(FIELDS) or len(rows) != meta['numero_esperado']:
        raise ValueError('CSV incompleto ou estrutura inesperada; base processada preservada.')
    keys = [(r['codigo_ibge'], r['anomes_s']) for r in rows]
    if len(set(keys)) != len(keys):
        raise ValueError('Duplicatas municipio-competencia.')
    counts = {}
    for row in rows:
        code, month = row['codigo_ibge'], row['anomes_s']
        if not (code.isdigit() and len(code) in (6, 7) and len(month) == 6 and month[:4] == str(args.ano) and 1 <= int(month[4:]) <= 12):
            raise ValueError('Identificacao territorial ou temporal invalida.')
        counts[month] = counts.get(month, 0) + 1
    import duckdb
    mapping = json.loads((ROOT / 'artifacts/geography/municipios_ibge_br.json').read_text(encoding='utf-8'))
    codes = [(str(r['id'])[:6], str(r['id'])) for r in mapping]
    if len({r[0] for r in codes}) != len(codes):
        raise ValueError('Conversao municipal ambigua.')
    output = ROOT / f'artifacts/processed/bolsa_familia_municipal_{args.ano}.parquet'
    output.parent.mkdir(parents=True, exist_ok=True)
    with duckdb.connect() as db:
        db.execute('CREATE TABLE municipios(codigo_original VARCHAR,codigo_ibge VARCHAR)')
        db.executemany('INSERT INTO municipios VALUES (?,?)', codes)
        db.execute('CREATE TABLE original AS SELECT * FROM read_csv(?, all_varchar=true)', [str(raw / meta['arquivo_original'])])
        # Os valores retornados usam ponto decimal; CAST rigoroso impede perda silenciosa.
        db.execute('''CREATE TABLE resultado AS SELECT o.codigo_ibge codigo_ibge_original,
            m.codigo_ibge, o.anomes_s competencia,
            CAST(NULLIF(o.qtd_familias_beneficiarias_bolsa_familia_s,'') AS BIGINT) familias_beneficiarias,
            CAST(NULLIF(o.valor_repassado_bolsa_familia_s,'') AS DECIMAL(24,2)) valor_repassado_reais,
            CAST(NULLIF(o.pbf_vlr_medio_benef_f,'') AS DECIMAL(18,2)) beneficio_medio_reais
            FROM original o LEFT JOIN municipios m ON o.codigo_ibge=m.codigo_original''')
        unmatched = db.execute('SELECT count(*) FROM resultado WHERE codigo_ibge IS NULL').fetchone()[0]
        if unmatched:
            raise ValueError(f'{unmatched} codigos sem correspondencia IBGE; verificar antes de exportar.')
        temp = output.with_suffix('.tmp.parquet')
        db.execute('COPY (SELECT * FROM resultado ORDER BY codigo_ibge,competencia) TO ? (FORMAT PARQUET)', [str(temp)])
        temp.replace(output)
        nulls = db.execute('SELECT count(*) FILTER(WHERE familias_beneficiarias IS NULL), count(*) FILTER(WHERE valor_repassado_reais IS NULL),count(*) FILTER(WHERE beneficio_medio_reais IS NULL) FROM resultado').fetchone()
    meta.update(observacoes=len(rows), municipios=len({r[0] for r in keys}), competencias=dict(sorted(counts.items())),
                ausentes=dict(zip(['familias','repasse','beneficio_medio'], nulls)), duplicatas=0,
                processado=output.relative_to(ROOT).as_posix())
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({k:meta[k] for k in ['observacoes','municipios','competencias','ausentes','duplicatas','processado']}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    run()
