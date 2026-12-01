"""Exportação SIPEAGRO independente do cadastro da Receita Federal."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

if not __package__:
    sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from vinhos_rs.ingestion.sipeagro import consolidate, normalize
from vinhos_rs.geography.wine_map import cached_json
from vinhos_rs.geography.brazil import references

DISTRICTS = 'https://servicodados.ibge.gov.br/api/v1/localidades/estados/43/distritos'
MUNICIPALITIES = 'https://servicodados.ibge.gov.br/api/v1/localidades/estados/43/municipios'


def locality_index(root):
    geo = root/'artifacts/geography'
    municipalities = cached_json(geo/'municipios_ibge.json', MUNICIPALITIES)
    districts = cached_json(geo/'distritos_ibge_rs.json', DISTRICTS)
    cities = {normalize(m['nome']):str(m['id']) for m in municipalities}
    district_codes = defaultdict(set)
    for d in districts:
        district_codes[normalize(d['nome'])].add(str(d['municipio']['id']))
    return cities,district_codes,{str(m['id']):m['nome'] for m in municipalities}


def resolve_locality(name, cities, districts):
    key=normalize(name)
    if key in cities:
        return cities[key],'municipio'
    if key == 'TUIUTI':
        key='TUIUTY'
    choices = districts.get(key,set())
    if len(choices)==1:
        return next(iter(choices)),'distrito'
    return None,'distrito_ambiguo' if choices else 'nao_relacionada'


def run(root=Path.cwd()):
    source=consolidate(root,uf=None)
    municipalities,_,_=references(root)
    district_rows=cached_json(root/'artifacts/geography/distritos_ibge_br.json','https://servicodados.ibge.gov.br/api/v1/localidades/distritos')
    cities_by_uf=defaultdict(dict)
    districts_by_uf=defaultdict(lambda:defaultdict(set))
    names={m['id']:m['nome'] for m in municipalities}
    code_uf={m['id']:m['uf'] for m in municipalities}
    for m in municipalities:cities_by_uf[m['uf']][normalize(m['nome'])]=m['id']
    for d in district_rows:
        code=str(d['municipio']['id'])
        if code in code_uf:districts_by_uf[code_uf[code]][normalize(d['nome'])].add(code)
    records=[]
    for cnpj,p in source['perfis'].items():
        uf=p['ufs'][0] if len(p['ufs'])==1 else None
        locations=[resolve_locality(name,cities_by_uf[uf],districts_by_uf[uf]) for name in p['municipios']]
        codes={code for code,_ in locations if code}
        code=next(iter(codes)) if len(codes)==1 and all(value for value,_ in locations) else None
        records.append({'cnpj':cnpj,'uf':uf,'ufs':p['ufs'],'nome':'; '.join(p['razoes_sociais']) or f'Estabelecimento {cnpj}',
            'localidades_originais':p['municipios'], 'codigo_ibge':code,
            'municipio':names.get(code) if code else '; '.join(p['municipios']),
            'localizacao_status':locations[0][1] if code and len(locations)==1 else 'revisar',
            'categorias':p['categorias'],'atividades':p['atividades'],
            'atividades_por_categoria':p['atividades_por_categoria'],
            'registros':p['registros'],'situacao_registro':None,'validade_registro':None})
    result={'metadata':{'fonte_principal':'SIPEAGRO / MAPA','fonte':source['fonte'],
        'gerado_em_utc':datetime.now(timezone.utc).isoformat(),'total':len(records),
        'categoria_vinho':sum('VINHO' in r['categorias'] for r in records),
        'sem_municipio_relacionado':sum(not r['codigo_ibge'] for r in records),
        'atividades':dict(Counter(a for r in records for a in r['atividades'])),
        'nota':'Pessoas jurídicas do Brasil na planilha SIPEAGRO, independentemente de CNAE ou situação na Receita. Não há situação ou validade de registro nesta planilha. Localidades são relacionadas dentro da UF; ambiguidades permanecem sem município.'},'municipios':[{'codigo_ibge':m['id'],'nome':m['nome'],'uf':m['uf']} for m in municipalities],'records':records}
    out=root/'site/public/data/sipeagro.json';out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(result,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
    print(f'SIPEAGRO independente: {len(records)} CNPJs; {result["metadata"]["categoria_vinho"]} com VINHO; {result["metadata"]["sem_municipio_relacionado"]} sem município relacionado.',flush=True)


if __name__=='__main__':
    run()
