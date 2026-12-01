"""Geocodifica CEPs únicos e exporta o mapa estático, com precisão explícita."""
from collections import Counter
from datetime import datetime, timezone
import gzip
import json
import math
from pathlib import Path
import re
import unicodedata
from urllib.request import Request, urlopen

GEOGRAPHY = 'https://servicodados.ibge.gov.br/api/v1/localidades/municipios'
BOUNDARIES = 'https://servicodados.ibge.gov.br/api/v3/malhas/paises/BR?formato=application/vnd.geo%2Bjson&qualidade=minima&intrarregiao=municipio'
CEP_URL = 'https://cep.awesomeapi.com.br/json/'


def normal(value):
    return re.sub(r'[^A-Z0-9]', '', unicodedata.normalize('NFKD', value or '').encode('ascii', 'ignore').decode().upper())


def download_json(url):
    request = Request(url, headers={'User-Agent': 'VinhosRS-Research/0.1 (territorial research dashboard)', 'Accept': 'application/json'})
    with urlopen(request, timeout=15) as response:
        raw = response.read()
    if raw.startswith(b'\x1f\x8b'):
        raw = gzip.decompress(raw)
    return json.loads(raw)


def cached_json(path, url):
    if path.exists():
        return json.loads(path.read_text(encoding='utf-8'))
    value = download_json(url)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')
    return value


def in_ring(x, y, ring):
    inside = False
    x1, y1 = ring[-1][:2]
    for vertex in ring:
        x2, y2 = vertex[:2]
        if (y1 > y) != (y2 > y) and x < (x2-x1) * (y-y1) / (y2-y1) + x1:
            inside = not inside
        x1, y1 = x2, y2
    return inside


def in_geometry(lon, lat, geometry):
    polygons = [geometry['coordinates']] if geometry['type'] == 'Polygon' else geometry['coordinates']
    return any(in_ring(lon, lat, polygon[0]) and not any(in_ring(lon, lat, hole) for hole in polygon[1:]) for polygon in polygons)


def locate(record, payload, municipality, geometry):
    if not payload or payload.get('error'):
        return None, 'cep_nao_localizado'
    if payload.get('cep') != record['cep']:
        return None, 'cep_divergente'
    if payload.get('state') != record.get('uf','RS') or str(payload.get('city_ibge')) != municipality:
        return None, 'municipio_cep_divergente'
    try:
        lat, lon = float(payload['lat']), float(payload['lng'])
    except (KeyError, ValueError, TypeError):
        return None, 'coordenadas_ausentes'
    if not (math.isfinite(lat) and math.isfinite(lon) and -34 < lat < 6 and -74 < lon < -28):
        return None, 'coordenadas_invalidas'
    if not geometry or not in_geometry(lon, lat, geometry):
        return None, 'fora_da_malha_municipal'
    precision = 'cep_logradouro' if payload.get('address', '').strip() else 'cep_localidade'
    return [lon, lat], precision


def run(root=Path.cwd()):
    if not __package__:
        import sys
        sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
    from vinhos_rs.geography.brazil import references as brazil_references
    geo = root / 'artifacts/geography'
    source = json.loads((root / 'artifacts/cnpj/wine_establishments.json').read_text(encoding='utf-8'))
    records = [r for r in source['records'] if r['situacao_codigo'] == '02']
    municipalities, boundaries, states = brazil_references(root)
    by_name = {(m['uf'],normal(m['nome'])): str(m['id']) for m in municipalities}
    if len(by_name) != len(municipalities):
        raise ValueError('Nomes municipais ambíguos após normalização.')
    # Grafia antiga na Receita; correspondência restrita a MG.
    by_name[('MG','BRASOPOLIS')]=by_name[('MG','BRAZOPOLIS')]
    geometries = {str(f['properties']['codarea']): f['geometry'] for f in boundaries['features']}
    cache = geo / 'cep_cache'
    cache.mkdir(parents=True, exist_ok=True)
    ceps = sorted({r['cep'] for r in records if re.fullmatch(r'[0-9]{8}', r['cep'])})
    try:
        from .cnefe import references, payload_for
    except ImportError:
        from cnefe import references, payload_for
    by_cep, by_street = references(geo / 'ipea', ceps)
    cnaes = cached_json(geo / 'cnaes.json', 'https://servicodados.ibge.gov.br/api/v2/cnae/subclasses')
    cnae_names = {str(c['id']): c['descricao'] for c in cnaes}
    cnae_sections = {str(c['id']): c['classe']['grupo']['divisao']['secao']['descricao'] for c in cnaes}
    supplement_path = root / 'config/cep-complementar.json'
    supplement = json.loads(supplement_path.read_text(encoding='utf-8'))['ceps'] if supplement_path.exists() else {}
    features, reasons = [], Counter()
    ibge_names = {str(m['id']): m['nome'] for m in municipalities}
    for index, record in enumerate(records):
        display_name = record['nome_fantasia']
        name_source = 'Nome fantasia / Receita Federal' if display_name else 'Identificador cadastral / Receita Federal'
        code = by_name.get((record['uf'],normal(record['municipio'])))
        path = cache / f"{record['cep']}.json"
        response = supplement.get(record['cep']) or (json.loads(path.read_text(encoding='utf-8')) if path.exists() else {})
        payload = payload_for(record, code, by_cep, by_street)
        point, precision = locate(record, payload, code, geometries.get(code))
        if not point:
            alternative = response.get('payload')
            alt_point, alt_precision = locate(record, alternative, code, geometries.get(code))
            if alt_point:
                point, precision, payload = alt_point, alt_precision, dict(alternative, fonte='AwesomeAPI / CEP (cache local)')
        reasons[precision] += 1
        address = ', '.join(v for v in [' '.join([record['tipo_logradouro'], record['logradouro']]).strip(), record['numero'], record['complemento'], record['bairro']] if v)
        properties = {
            'id': index, 'cnpj': record['cnpj'], 'nome': display_name or f"Estabelecimento {record['cnpj']}",
            'nome_informado': bool(display_name), 'nome_fonte': name_source,
            'municipio': ibge_names.get(code, record['municipio']),
            'municipio_receita': record['municipio_receita'], 'codigo_ibge': code,
            'uf': record['uf'], 'cep': record['cep'], 'endereco': address,
            'situacao': 'Ativa', 'situacao_codigo': '02', 'data_situacao': record['data_situacao'],
            'inicio_atividade': record['inicio_atividade'], 'matriz_filial': record['matriz_filial'],
            'papel_vinho': record['papel_vinho'], 'cnae_principal': record['cnae_principal'],
            'cnae_principal_descricao': cnae_names.get(record['cnae_principal']),
            'setor_principal': cnae_sections.get(record['cnae_principal']),
            'cultivo_uva_cadastrado': record['cnae_principal'] == '0132600' or '0132600' in record['cnaes_secundarios'],
            'precisao': precision, 'fonte_coordenada': payload.get('fonte') if point else None,
            'dispersao_metros': payload.get('dispersao_metros') if point else None,
            'enderecos_referencia': payload.get('enderecos_referencia') if point else None,
            'endereco_cep': payload.get('address') if payload else None,
        }
        features.append({'type': 'Feature', 'id': index, 'geometry': {'type': 'Point', 'coordinates': point} if point else None, 'properties': properties})
    locations = Counter(tuple(f['geometry']['coordinates']) for f in features if f['geometry'])
    for feature in features:
        feature['properties']['registros_na_coordenada'] = locations[tuple(feature['geometry']['coordinates'])] if feature['geometry'] else 0
    mapped = sum(f['geometry'] is not None for f in features)
    meta = {
        'gerado_em_utc': datetime.now(timezone.utc).isoformat(), 'data_referencia_base': None, 'fonte_principal': 'Receita Federal',
        'total': len(features), 'mapeados': mapped, 'sem_coordenadas': len(features)-mapped, 'cobertura':'Brasil',
        'ceps_unicos': len(ceps), 'coordenadas_distintas': len(locations), 'precisao': dict(reasons),
        'cnae': '1112700', 'situacao': '02', 'duplicatas_identicas_recorte_todas_situacoes': len(source['duplicatas_identicas']),
        'principal': sum(r['papel_vinho']=='principal' for r in records),
        'secundario': sum(r['papel_vinho']=='secundario' for r in records),
        'setores_principais': dict(Counter(cnae_sections.get(r['cnae_principal'], 'Não identificado') for r in records)),
        'cultivo_uva_declarado': sum(r['cnae_principal']=='0132600' or '0132600' in r['cnaes_secundarios'] for r in records),
        'situacoes_todo_recorte': dict(Counter(r['situacao'] for r in source['records'])),
        'fontes': {'cadastro': 'https://www.gov.br/receitafederal/dados/cnpj-metadados.pdf', 'cnae': 'https://servicodados.ibge.gov.br/api/v2/cnae/subclasses/1112700', 'coordenadas': 'https://github.com/ipea/padronizacao_cnefe/releases/tag/v0.4.1', 'complemento_cep': 'https://docs.awesomeapi.com.br/api-cep', 'malha': BOUNDARIES, 'municipios': GEOGRAPHY},
        'nota': 'Pontos aproximados por CEP; não representam a posição verificada da fábrica. Sem deslocamento artificial de coordenadas sobrepostas. Registros não localizados permanecem na lista.'
    }
    target = root / 'site/public/data'
    target.mkdir(parents=True, exist_ok=True)
    for name, value in [('fabricantes.geojson', {'type': 'FeatureCollection', 'features': features}), ('mapa-metadata.json', meta), ('municipios-br.geojson', boundaries), ('estados.json', [{'uf':s['sigla'],'nome':s['nome']} for s in sorted(states,key=lambda s:s['nome'])])]:
        (target / name).write_text(json.dumps(value, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    (geo / 'wine_map_quality.json').write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(meta, ensure_ascii=False, indent=2), flush=True)


if __name__ == '__main__':
    run()
