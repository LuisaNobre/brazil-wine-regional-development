"""Referências nacionais, com chaves compostas por UF e localidade."""
from pathlib import Path
from .wine_map import cached_json

BASE = 'https://servicodados.ibge.gov.br/api/v1/localidades'

def references(root=Path.cwd()):
    folder = root/'artifacts/geography'
    municipalities = cached_json(folder/'municipios_ibge_br.json', BASE+'/municipios')
    states = cached_json(folder/'estados_ibge.json', BASE+'/estados')
    boundaries = cached_json(folder/'municipios_br.geojson', 'https://servicodados.ibge.gov.br/api/v3/malhas/paises/BR?formato=application/vnd.geo%2Bjson&qualidade=minima&intrarregiao=municipio')
    rs = cached_json(folder/'municipios_rs.geojson', 'https://servicodados.ibge.gov.br/api/v3/malhas/estados/43?formato=application/vnd.geo%2Bjson&qualidade=intermediaria&intrarregiao=municipio')
    boundaries = {**boundaries,'features':[f for f in boundaries['features'] if not str(f['properties']['codarea']).startswith('43')]+rs['features']}
    def state_of(m):
        region = m.get('microrregiao')
        return region['mesorregiao']['UF']['sigla'] if region else m['regiao-imediata']['regiao-intermediaria']['UF']['sigla']
    cities = [{'id':str(m['id']), 'nome':m['nome'], 'uf':state_of(m)} for m in municipalities]
    return cities, boundaries, states
