"""Extração municipal restrita do MI Social; execute --help. Originais imutáveis."""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RAW = ROOT / 'dados/CadastroUnicoMDS/MI_Social'
OUT = ROOT / 'artifacts/processed/mds_social_municipal.parquet'
API = 'https://aplicacoes.mds.gov.br/sagi/servicos/misocial'
SOURCE = 'https://raw.githubusercontent.com/StrategicProjects/misocial/main/'
FIELDS = {
    'cadunico_familias_total': 'cadun_qtd_familias_cadastradas_i',
    'cadunico_pessoas_total': 'cadun_qtd_pessoas_cadastradas_i',
    'cadunico_familias_pobreza': 'cadun_qtd_familias_cadastradas_pobreza_pbf_i',
    'cadunico_pessoas_pobreza': 'cadun_qtd_pessoas_cadastradas_pobreza_pbf_i',
    'cadunico_familias_baixa_renda': 'cadun_qtd_familias_cadastradas_baixa_renda_i',
    'cadunico_pessoas_baixa_renda': 'cadun_qtd_pessoas_cadastradas_baixa_renda_i',
    'bolsa_familia_familias': 'qtd_familias_beneficiarias_bolsa_familia_i',
    'bolsa_familia_pessoas': 'qtd_pessoas_beneficiarias_bolsa_familia_i',
    'cadunico_familias_extrema_pobreza': None,
    'cadunico_pessoas_extrema_pobreza': None,
    'ivcad': None, 'nc': None, 'dpi': None, 'dca': None,
    'tqa': None, 'dr': None, 'ch': None,
}


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + '.tmp')
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')
    temp.replace(path)


class Client:
    def __init__(self, refresh=False, max_age=30, timeout=30):
        self.refresh, self.max_age, self.timeout = refresh, max_age, timeout

    def request(self, params, method='POST'):
        params = {'q': '*:*', 'wt': 'json', **params}
        payload = urllib.parse.urlencode(params, doseq=True).encode()
        key = hashlib.sha256(method.encode() + payload).hexdigest()
        index = RAW / 'cache' / (key + '.json')
        cached = json.loads(index.read_text(encoding='utf-8')) if index.exists() else None
        if cached and not self.refresh:
            age = (dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(cached['checked_at'])).total_seconds()/86400
            if age < self.max_age:
                body = (RAW / cached['body']).read_bytes()
                if hashlib.sha256(body).hexdigest() != cached['sha256']:
                    raise RuntimeError('Cache corrompido: ' + str(index))
                return json.loads(body)
        url = API if method == 'POST' else API + '?' + payload.decode()
        headers = {'User-Agent': 'vinhos-rs-social/1.0', 'Accept': 'application/json'}
        for attempt in range(3):
            meta = {'requested_at': now(), 'url': API, 'method': method, 'params': params}
            try:
                req = urllib.request.Request(url, data=payload if method == 'POST' else None, headers=headers)
                with urllib.request.urlopen(req, timeout=self.timeout) as response:
                    body = response.read()
                    meta.update(status=response.status, final_url=response.url, headers=dict(response.headers))
            except urllib.error.HTTPError as exc:
                body = exc.read()
                meta.update(status=exc.code, final_url=exc.url, error=str(exc))
            except (OSError, TimeoutError) as exc:
                body = b''
                meta.update(status=None, error=str(exc))
            digest = hashlib.sha256(body).hexdigest()
            body_path = RAW / 'originais' / (digest + '.body')
            body_path.parent.mkdir(parents=True, exist_ok=True)
            if not body_path.exists():
                body_path.write_bytes(body)
            meta.update(body=body_path.relative_to(RAW).as_posix(), sha256=digest)
            stamp = dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
            write_json(RAW / 'requisicoes' / (stamp + '-' + key[:12] + '.json'), meta)
            valid = meta.get('status') == 200 and meta.get('final_url', '').startswith(API)
            try:
                result = json.loads(body) if valid else None
            except (ValueError, UnicodeError):
                result = None
            if isinstance(result, dict) and result.get('responseHeader', {}).get('status') == 0:
                meta['checked_at'] = now()
                write_json(index, meta)
                return result
            if meta.get('status') in (429, 500, 502, 503, 504, None) and attempt < 2:
                time.sleep(2 ** attempt)
                continue
            raise RuntimeError(f"MI Social indisponivel/invalida: HTTP {meta.get('status')}; destino {meta.get('final_url')}; evidencia {stamp}-{key[:12]}.json")


def periods(client, field, nonzero=False):
    fq = field + ':[* TO *]'
    if nonzero:
        fq += ' AND -' + field + ':0'
    result = client.request({'fq': fq, 'rows': 0, 'facet': 'true', 'facet.field': 'anomes_s',
                             'facet.limit': -1, 'facet.mincount': 1, 'facet.sort': 'index'})
    values = result['facet_counts']['facet_fields']['anomes_s']
    if isinstance(values, dict):
        return {str(k): int(v) for k, v in values.items()}
    return {str(values[i]): int(values[i+1]) for i in range(0, len(values), 2)}


def page_documents(client, year, fields):
    cursor, expected, count, seen = '*', None, 0, set()
    while True:
        result = client.request({'fq': f'anomes_s:[{year}01 TO {year}12]', 'rows': 10000,
                                 'fl': ','.join(['id', 'codigo_ibge', 'municipio', 'sigla_uf', 'anomes_s', *fields]),
                                 'sort': 'id asc', 'cursorMark': cursor})
        response = result['response']
        if expected is None:
            expected = response['numFound']
        if response['numFound'] != expected:
            raise RuntimeError('Fonte mudou durante a paginacao; repita com --refresh.')
        for doc in response['docs']:
            if doc['id'] in seen:
                raise RuntimeError('Documento repetido na paginacao.')
            seen.add(doc['id'])
            count += 1
            yield doc
        following = result.get('nextCursorMark')
        if following == cursor or not response['docs']:
            break
        if not following:
            raise RuntimeError('API nao forneceu cursor; coleta incompleta.')
        cursor = following
    if count != expected:
        raise RuntimeError(f'Coleta incompleta: {count}/{expected}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--refresh', action='store_true', help='Revalidar todas as consultas, preservando versoes anteriores.')
    parser.add_argument('--max-age-days', type=float, default=30, help='Validade do cache de respostas; padrao 30 dias.')
    parser.add_argument('--test-only', action='store_true', help='Executar apenas consulta pequena.')
    parser.add_argument('--field-map', type=Path, help='JSON de identificadores confirmados para os 17 conceitos permitidos; nao inventar aliases.')
    args = parser.parse_args()
    fields = dict(FIELDS)
    if args.field_map:
        additions = json.loads(args.field_map.read_text(encoding='utf-8'))
        if set(additions) - set(fields):
            parser.error('Mapa contem indicadores nao autorizados.')
        fields.update(additions)
    selected = {k: v for k, v in fields.items() if v}
    if len(set(selected.values())) != len(selected) or any(not re.fullmatch(r'[a-zA-Z0-9_]+', f) for f in selected.values()):
        parser.error('Identificadores invalidos ou repetidos.')
    client = Client(args.refresh, args.max_age_days)
    status = {'inicio': now(), 'endpoint': API, 'indicadores_mapeados': selected,
              'identificadores_pendentes': [k for k, v in fields.items() if not v]}
    try:
        small = {'fq': ['codigo_ibge:261160', 'anomes_s:202508'], 'rows': 1,
                 'fl': 'id,codigo_ibge,anomes_s,cadun_qtd_pessoas_cadastradas_i,cadun_qtd_familias_cadastradas_i'}
        try:
            client.request(small)
        except RuntimeError:
            # Diagnostico independente: GET pode revelar pagina de manutencao.
            client.request(small, method='GET')
        if args.test_only:
            status.update(status='teste_concluido', observacoes_baixadas=None)
            return 0
        present, nonzero = {}, {}
        for concept, field in selected.items():
            present[field] = periods(client, field)
            nonzero[field] = periods(client, field, nonzero=True)
        write_json(RAW / 'metadados/cobertura_api.json', {'presenca': present, 'nao_zero': nonzero, 'extraido_em': now()})
        years = sorted({int(p[:4]) for values in present.values() for p in values if re.fullmatch(r'\d{6}', p)})
        mapping = json.loads((ROOT / 'artifacts/geography/municipios_ibge_br.json').read_text(encoding='utf-8'))
        codes = {str(m['id'])[:6]: str(m['id']) for m in mapping}
        if len(codes) != len(mapping):
            raise RuntimeError('Conversao IBGE ambigua.')
        import duckdb
        db = duckdb.connect()
        db.execute('CREATE TABLE dados(codigo_ibge_original VARCHAR, codigo_ibge VARCHAR, municipio VARCHAR, uf VARCHAR, competencia VARCHAR, indicador VARCHAR, variavel_original VARCHAR, valor DOUBLE, status_publicacao VARCHAR, extraido_em VARCHAR)')
        reverse = {v: k for k, v in selected.items()}
        batch = []
        for year in years:
            print('Extraindo Brasil:', year, flush=True)
            for doc in page_documents(client, year, list(reverse)):
                month = str(doc['anomes_s'])
                if not re.fullmatch(r'\d{4}(0[1-9]|1[0-2])', month):
                    raise RuntimeError('Competencia invalida.')
                original = str(doc['codigo_ibge'])
                code = original if len(original) == 7 and original in codes.values() else codes.get(original)
                for field, concept in reverse.items():
                    value = doc.get(field)
                    if value is None:
                        continue  # Ausencia nao e zero; nao criar observacoes artificiais.
                    if isinstance(value, (list, dict, bool)):
                        raise RuntimeError('Valor nao escalar: ' + field)
                    value = float(value)
                    import math
                    if not math.isfinite(value) or value < 0:
                        raise RuntimeError('Valor numerico invalido: ' + field)
                    # Conservar zeros originais, sinalizando meses nacionais sem qualquer valor nao zero.
                    publication = 'sem_valor_nacional_nao_zero' if month not in nonzero[field] else 'informado'
                    if month > dt.datetime.now(dt.timezone.utc).strftime('%Y%m'):
                        publication = 'competencia_futura_nao_validada'
                    batch.append((original, code, doc.get('municipio'), doc.get('sigla_uf'), month, concept, field, value, publication, now()))
                if len(batch) >= 10000:
                    db.executemany('INSERT INTO dados VALUES (?,?,?,?,?,?,?,?,?,?)', batch)
                    batch.clear()
            if batch:
                db.executemany('INSERT INTO dados VALUES (?,?,?,?,?,?,?,?,?,?)', batch)
                batch.clear()
        duplicates = db.execute('SELECT count(*) FROM (SELECT codigo_ibge_original,competencia,indicador FROM dados GROUP BY ALL HAVING count(*)>1)').fetchone()[0]
        if duplicates:
            raise RuntimeError('Duplicatas municipio-competencia-indicador: ' + str(duplicates))
        count = db.execute('SELECT count(*) FROM dados').fetchone()[0]
        if not count:
            raise RuntimeError('Nenhuma observacao retornada; Parquet anterior preservado.')
        OUT.parent.mkdir(parents=True, exist_ok=True)
        temp = OUT.with_suffix('.tmp.parquet')
        db.execute('COPY (SELECT * FROM dados ORDER BY codigo_ibge_original,competencia,indicador) TO ? (FORMAT PARQUET, COMPRESSION ZSTD)', [str(temp)])
        temp.replace(OUT)
        status.update(status='concluido', observacoes_baixadas=count,
                      cobertura=db.execute('SELECT indicador,min(competencia),max(competencia),count(*) FROM dados GROUP BY indicador ORDER BY indicador').fetchall(),
                      municipios_sem_conversao=db.execute('SELECT count(DISTINCT codigo_ibge_original) FROM dados WHERE codigo_ibge IS NULL').fetchone()[0])
        print(json.dumps(status, ensure_ascii=False, indent=2))
        return 0
    except Exception as exc:
        status.update(status='falha', erro=str(exc), observacoes_baixadas=0)
        print(str(exc), file=sys.stderr)
        return 1
    finally:
        status['fim'] = now()
        write_json(RAW / 'metadados/ultima_execucao.json', status)


if __name__ == '__main__':
    sys.exit(main())
