"""Consolida SIPEAGRO nacional/RS com concessão e identificadores PJ/PF.

Uma linha da planilha pode ser uma combinação de atividade e categoria,
não um estabelecimento adicional. PF usa registro MAPA, sem CPF; cruzamento
por CNPJ é exclusivo de PJ. O cache canônico não solicita dados externos.
"""
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import unicodedata
import gzip
from urllib.request import Request, urlopen

FIELDS_LEGACY = ['Região', 'UF', 'Município', 'Pessoa física ou jurídica', 'CPF / CNPJ',
          'Razão Social', 'Código de registro', 'Atividade', 'Legislação',
          'Classificação', 'Categoria', 'Qtd. de estabelecimentos']
FIELDS=FIELDS_LEGACY[:-1]+['Data  concessão do registro',FIELDS_LEGACY[-1]]
WINE_LAW = 'VINHOS E DERIVADOS DA UVA E DO VINHO'
DISTRICTS_URL = 'https://servicodados.ibge.gov.br/api/v1/localidades/estados/43/distritos'


def normalize(value):
    return re.sub(r'[^A-Z0-9]', '', unicodedata.normalize('NFKD', str(value or '')).encode('ascii', 'ignore').decode().upper())


def normalize_cnpj(value):
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not re.fullmatch(r'[0-9. /-]+', text):
        return None
    result = re.sub(r'\D', '', text)
    return result if len(result) == 14 else None


def valid_cnpj(value):
    if not value or len(value) != 14 or not value.isdigit() or len(set(value)) == 1:
        return False
    for size, weights in [(12, [5,4,3,2,9,8,7,6,5,4,3,2]), (13, [6,5,4,3,2,9,8,7,6,5,4,3,2])]:
        rest = sum(int(digit)*weight for digit, weight in zip(value[:size], weights)) % 11
        if int(value[size]) != (0 if rest < 2 else 11-rest):
            return False
    return True


def profile(rows):
    wine = [r for r in rows if r['categoria'] == 'VINHO' and r['legislacao'] == WINE_LAW]
    wine_activities = sorted({r['atividade'] for r in wine})
    production=[r for r in wine if r['atividade']=='PRODUTOR OU ELABORADOR']
    def dates(selected):return sorted({r['data_concessao_registro'] for r in selected if r.get('data_concessao_registro')})
    production_dates=dates(production)
    return {'categoria_vinho': bool(wine), 'produtor_vinho': bool(production),
        'cantina_vinho':any(r['categoria']=='VINHO' and r['atividade']=='CANTINA' for r in rows),
        'datas_concessao_registro':dates(rows),'datas_concessao_producao_vinho':production_dates,
        'primeira_data_concessao_producao_vinho':production_dates[0] if production_dates else None,
        'vinificacao': bool(set(wine_activities) & {'PRODUTOR OU ELABORADOR', 'CANTINA', 'POSTO DE VINIFICAÇÃO'}),
        'atividades_vinho': wine_activities, 'atividades': sorted({r['atividade'] for r in rows}),
        'atividades_por_categoria': {category: sorted({r['atividade'] for r in rows if r['categoria']==category}) for category in sorted({r['categoria'] for r in rows})},
        'categorias': sorted({r['categoria'] for r in rows}),
        'registros': sorted({r['codigo_registro'] for r in rows}),
        'razoes_sociais': sorted({r['razao_social'] for r in rows if r['razao_social']}),
        'municipios': sorted({r['municipio'] for r in rows if r['municipio']}),
        'ufs': sorted({r['uf'] for r in rows if r.get('uf')}),
        'localidades':sorted({(r.get('uf'),r['municipio']) for r in rows}),
        'quantidade_linhas': len(rows), 'situacao_registro': None, 'validade_registro': None}


def locality_compatible(receita_name, sipeagro_name, districts, municipalities):
    receita = normalize(receita_name)
    sip = normalize(sipeagro_name)
    if receita == sip:
        return True, False
    # Variante ortográfica observada na planilha; equivalência documentada e restrita ao município.
    if (receita, sip) == ('BENTOGONCALVES', 'TUIUTI'):
        sip = 'TUIUTY'
    if sip not in municipalities and receita in districts.get(sip, set()):
        return True, True
    return False, False


def match(record, profiles, by_basic, districts=None, municipalities=None):
    cnpj = normalize_cnpj(record['cnpj'])
    if cnpj in profiles:
        p = profiles[cnpj]
        localities = [locality_compatible(record.get('municipio'), m, districts or {}, municipalities or set()) for m in p['municipios']]
        return {**p, 'tipo_correspondencia': 'cnpj_completo', 'cnpjs_relacionados': [],
            'correspondencia_descricao': 'CNPJ completo coincidente',
            'municipio_divergente': not all(compatible for compatible, _ in localities),
            'distrito_compativel': any(district for _, district in localities)}
    related = sorted(by_basic.get(cnpj[:8], [])) if cnpj else []
    return {'tipo_correspondencia': 'cnpj_basico' if related else 'nenhuma',
        'correspondencia_descricao': 'Somente outro CNPJ da mesma empresa' if related else 'Sem correspondência no recorte RS desta planilha',
        'categoria_vinho': False, 'produtor_vinho': False, 'vinificacao': False,
        'cnpjs_relacionados': related, 'atividades_vinho': [], 'atividades': [],
        'categorias': [], 'registros': [], 'razoes_sociais': [], 'municipios': [],
        'quantidade_linhas': 0, 'situacao_registro': None, 'validade_registro': None,
        'municipio_divergente': False, 'distrito_compativel': False}


def source_rows(root=Path.cwd()):
    """Cache nacional das associações originais, sem CPF e sem downloads."""
    from openpyxl import load_workbook
    paths=sorted((root/'dados/SIPEAGRO').glob('*.xlsx'))
    if len(paths)!=1:raise ValueError('Esperada exatamente uma planilha SIPEAGRO.')
    path=paths[0]
    with path.open('rb') as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest()
    output=root/'artifacts/sipeagro';output.mkdir(parents=True,exist_ok=True)
    cache=output/'linhas-registros.json'
    if cache.exists():
        old=json.loads(cache.read_text(encoding='utf-8'))
        if old.get('schema')==1 and old['fonte']['sha256']==digest:return old
    workbook=load_workbook(path,read_only=True,data_only=True)
    rows=[];counts=Counter();seen=set()
    try:
        sheet=workbook.active;iterator=sheet.iter_rows(values_only=True)
        headers=list(next(iterator))
        if headers not in [FIELDS,FIELDS_LEGACY]:raise ValueError('Leiaute SIPEAGRO desconhecido.')
        for number,values in enumerate(iterator,2):
            if not any(v is not None for v in values):continue
            counts['linhas_nacionais']+=1
            raw=dict(zip(headers,values));signature=tuple(values)
            if signature in seen:
                counts['duplicatas_exatas_removidas']+=1;continue
            seen.add(signature)
            kind=raw['Pessoa física ou jurídica'];cnpj=normalize_cnpj(raw['CPF / CNPJ']) if kind=='PJ' else None
            if kind not in {'PJ','PF'}:raise ValueError(f'Tipo de pessoa desconhecido na linha {number}.')
            if kind=='PJ' and not valid_cnpj(cnpj):raise ValueError(f'CNPJ inválido na linha {number}.')
            register=str(raw['Código de registro'] or '').strip()
            if not register:raise ValueError(f'Registro MAPA ausente na linha {number}.')
            grant=raw.get('Data  concessão do registro')
            if grant is not None and not isinstance(grant,datetime):raise ValueError(f'Data de concessão inválida na linha {number}.')
            counts['linhas_'+kind.lower()]+=1
            rows.append({'linha_xlsx':number,'tipo_pessoa':kind,'cnpj':cnpj,
                'codigo_registro':register,'regiao':raw['Região'],'uf':raw['UF'],
                'municipio':raw['Município'],'razao_social':raw['Razão Social'],
                'atividade':raw['Atividade'],'legislacao':raw['Legislação'],
                'classificacao':raw['Classificação'],'categoria':raw['Categoria'],
                'data_concessao_registro':grant.date().isoformat() if grant else None,
                'quantidade_estabelecimentos':raw['Qtd. de estabelecimentos']})
        source={'arquivo':path.relative_to(root).as_posix(),'sha256':digest,'bytes':path.stat().st_size,
            'planilha':sheet.title,'colunas':headers,'referencia_declarada':'2026-11',
            'metadado_criacao_xlsx':str(workbook.properties.created),
            'metadado_modificacao_xlsx':str(workbook.properties.modified),
            'url_painel':'https://mapa-indicadores.agricultura.gov.br/publico/extensions/sipeagro_vinhos_e_bebidas/sipeagro_vinhos_e_bebidas.html'}
    finally:workbook.close()
    data={'schema':1,'fonte':source,'contagens':dict(counts),'rows':rows}
    cache.write_text(json.dumps(data,ensure_ascii=False),encoding='utf-8')
    return data


def consolidate(root=Path.cwd(), uf='RS'):
    raw=source_rows(root)
    cache=root/'artifacts/sipeagro'/('consolidado.json' if uf=='RS' else 'consolidado-brasil.json')
    if cache.exists():
        old=json.loads(cache.read_text(encoding='utf-8'))
        if old.get('schema')==5 and old['fonte']['sha256']==raw['fonte']['sha256']:return old
    index=defaultdict(list);counts=Counter()
    for row in raw['rows']:
        if uf and row['uf']!=uf:continue
        counts['linhas_recorte']+=1;counts['linhas_'+row['tipo_pessoa'].lower()]+=1
        key='PJ:'+row['cnpj'] if row['tipo_pessoa']=='PJ' else 'PF:'+row['codigo_registro']
        index[key].append(row)
    entities={};profiles={}
    for key,rows in sorted(index.items()):
        first=rows[0];p=profile(rows)
        p.update(id_estabelecimento=key,tipo_pessoa=first['tipo_pessoa'],cnpj=first['cnpj'],
            unidade_identificacao='cnpj_completo' if first['tipo_pessoa']=='PJ' else 'codigo_registro_mapa',
            linhas_originais=rows)
        entities[key]=p
        if first['tipo_pessoa']=='PJ':profiles[first['cnpj']]=p
    data={'schema':5,'fonte':raw['fonte'],'contagens':{**raw['contagens'],**dict(counts)},
        'perfis':profiles,'estabelecimentos':entities}
    cache.write_text(json.dumps(data,ensure_ascii=False),encoding='utf-8')
    return data


def run(root=Path.cwd()):
    data = consolidate(root)
    output = root / 'artifacts/sipeagro'
    profiles = data['perfis']
    district_path = root / 'artifacts/geography/distritos_ibge_rs.json'
    if not district_path.exists():
        with urlopen(Request(DISTRICTS_URL, headers={'User-Agent':'VinhosRS/0.1'}), timeout=30) as response:
            raw = response.read()
        if raw.startswith(b'\x1f\x8b'):
            raw = gzip.decompress(raw)
        json.loads(raw)
        district_path.parent.mkdir(parents=True, exist_ok=True)
        district_path.write_bytes(raw)
    district_rows = json.loads(district_path.read_text(encoding='utf-8'))
    districts = defaultdict(set)
    municipalities = set()
    for district in district_rows:
        parent = normalize(district['municipio']['nome'])
        districts[normalize(district['nome'])].add(parent)
        municipalities.add(parent)
    by_basic = defaultdict(set)
    for cnpj in profiles:
        by_basic[cnpj[:8]].add(cnpj)
    source = json.loads((root / 'artifacts/cnpj/wine_establishments.json').read_text(encoding='utf-8'))
    records = [r for r in source['records'] if r['uf']=='RS']
    active = {r['cnpj']: r for r in records if r['situacao_codigo'] == '02'}
    if len(active) != sum(r['situacao_codigo'] == '02' for r in records):
        raise ValueError('CNPJ ativo repetido na base de entrada.')
    crosswalk = {cnpj: match(record, profiles, by_basic, districts, municipalities) for cnpj, record in active.items()}
    wine = {cnpj for cnpj, p in profiles.items() if p['categoria_vinho']}
    receita_index = {r['cnpj']: r for r in records}
    summary = {**data['contagens'], 'cnpjs_pj_rs': len(profiles),
        'cnpjs_categoria_vinho_rs': len(wine),
        'cnpjs_produtor_vinho_rs': sum(p['produtor_vinho'] for p in profiles.values()),
        'base_mapa': len(active),
        'atividades_mapa': dict(Counter(a for p in crosswalk.values() for a in set(p['atividades']))),
        'atividades_vinho_mapa': dict(Counter(a for p in crosswalk.values() for a in set(p['atividades_vinho']))),
        'cantina_e_produtor_vinho_mapa': sum({'CANTINA','PRODUTOR OU ELABORADOR'} <= set(p['atividades_vinho']) for p in crosswalk.values()),
        'correspondencias_cnpj_completo': sum(p['tipo_correspondencia']=='cnpj_completo' for p in crosswalk.values()),
        'categoria_vinho_mapa': sum(p['categoria_vinho'] for p in crosswalk.values()),
        'producao_vinificacao_mapa': sum(p['vinificacao'] for p in crosswalk.values()),
        'municipios_divergentes_mapa': sum(p['municipio_divergente'] for p in crosswalk.values()),
        'distritos_compativeis_mapa': sum(p['distrito_compativel'] for p in crosswalk.values()),
        'fonte_distritos': DISTRICTS_URL,
        'vinho_sipeagro_por_recorte_receita': dict(Counter(receita_index[c]['situacao'] if c in receita_index else 'Fora do recorte CNAE extraído' for c in wine)),
        'fonte': data['fonte'],
        'nota': 'Presença na planilha não comprova situação ou validade atual do registro SIPEAGRO. Ausência não comprova que o estabelecimento não seja vinícola. Categoria VINHO exigida na mesma linha da atividade e legislação de vinhos.'}
    result = {'gerado_em_utc': datetime.now(timezone.utc).isoformat(), 'resumo': summary, 'por_cnpj': crosswalk}
    (output / 'cruzamento.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)


if __name__ == '__main__':
    run()
