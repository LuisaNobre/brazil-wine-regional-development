"""Consolida o PIB municipal do IBGE, sem calcular indicadores derivados.

Uso: python process_pib_municipios.py
Entradas: XLSX selecionados pelo manifesto de download do IBGE.
Saída: pasta outputs.processed de config/analysis.json (artifacts/processed).
Dependências já declaradas no projeto: openpyxl e duckdb.
"""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import csv
import hashlib
import json
from pathlib import Path
import re
import shutil
import tempfile
import time
import unicodedata

import duckdb
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parent
MANIFEST = Path('dados/IBGE/PIB_Municipios/manifesto.json')
HISTORICAL_ROWS = 122466

# A ordem corresponde ao leiaute oficial. Os nomes permanecem estáveis entre versões.
NAMES = [
    'ano', 'codigo_grande_regiao', 'nome_grande_regiao', 'codigo_uf', 'sigla_uf',
    'nome_uf', 'codigo_ibge', 'nome_municipio', 'regiao_metropolitana',
    'codigo_mesorregiao', 'nome_mesorregiao', 'codigo_microrregiao', 'nome_microrregiao',
    'codigo_regiao_geografica_imediata', 'nome_regiao_geografica_imediata',
    'municipio_regiao_geografica_imediata', 'codigo_regiao_geografica_intermediaria',
    'nome_regiao_geografica_intermediaria', 'municipio_regiao_geografica_intermediaria',
    'codigo_concentracao_urbana', 'nome_concentracao_urbana', 'tipo_concentracao_urbana',
    'codigo_arranjo_populacional', 'nome_arranjo_populacional', 'hierarquia_urbana',
    'hierarquia_urbana_principais_categorias', 'codigo_regiao_rural', 'nome_regiao_rural',
    'regiao_rural_classificacao_nucleo', 'amazonia_legal', 'semiarido',
    'cidade_regiao_sao_paulo', 'vab_agropecuaria', 'vab_industria',
    'vab_servicos_exceto_administracao_publica', 'vab_administracao_publica',
    'vab_total', 'impostos_liquidos_subsidios_produtos', 'pib', 'pib_per_capita',
    'atividade_maior_vab', 'atividade_segundo_maior_vab', 'atividade_terceiro_maior_vab',
]
ORIGINAL_NAMES = [
    'Ano', 'Código da Grande Região', 'Nome da Grande Região',
    'Código da Unidade da Federação', 'Sigla da Unidade da Federação',
    'Nome da Unidade da Federação', 'Código do Município', 'Nome do Município',
    'Região Metropolitana', 'Código da Mesorregião', 'Nome da Mesorregião',
    'Código da Microrregião', 'Nome da Microrregião',
    'Código da Região Geográfica Imediata', 'Nome da Região Geográfica Imediata',
    'Município da Região Geográfica Imediata',
    'Código da Região Geográfica Intermediária', 'Nome da Região Geográfica Intermediária',
    'Município da Região Geográfica Intermediária', 'Código Concentração Urbana',
    'Nome Concentração Urbana', 'Tipo Concentração Urbana', 'Código Arranjo Populacional',
    'Nome Arranjo Populacional', 'Hierarquia Urbana',
    'Hierarquia Urbana (principais categorias)', 'Código da Região Rural',
    'Nome da Região Rural', 'Região rural (segundo classificação do núcleo)',
    'Amazônia Legal', 'Semiárido', 'Cidade-Região de São Paulo',
    'Valor adicionado bruto da Agropecuária, a preços correntes (R$ 1.000)',
    'Valor adicionado bruto da Indústria, a preços correntes (R$ 1.000)',
    'Valor adicionado bruto dos Serviços, a preços correntes - exceto Administração, defesa, educação e saúde públicas e seguridade social (R$ 1.000)',
    'Valor adicionado bruto da Administração, defesa, educação e saúde públicas e seguridade social, a preços correntes (R$ 1.000)',
    'Valor adicionado bruto total, a preços correntes (R$ 1.000)',
    'Impostos, líquidos de subsídios, sobre produtos, a preços correntes (R$ 1.000)',
    'Produto Interno Bruto, a preços correntes (R$ 1.000)',
    'Produto Interno Bruto per capita, a preços correntes (R$ 1,00)',
    'Atividade com maior valor adicionado bruto',
    'Atividade com segundo maior valor adicionado bruto',
    'Atividade com terceiro maior valor adicionado bruto',
]
INTEGER_NAMES = {NAMES[i] for i in [0,1,3,9,11,13,16,19,22,26]}
ECONOMIC_NAMES = set(NAMES[32:40])
THOUSAND_NAMES = set(NAMES[32:39])


def now():
    return datetime.now(timezone.utc).isoformat()


def project_path(value):
    path = Path(value)
    if path.is_absolute() or not (ROOT/path).resolve().is_relative_to(ROOT):
        raise ValueError(f'Caminho deve ser relativo e interno ao projeto: {value}')
    return ROOT/path


def relative(path):
    return path.relative_to(ROOT).as_posix()


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def normalize(value):
    text=unicodedata.normalize('NFKD',str(value)).encode('ascii','ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+','_',text).strip('_')


def sql_type(name):
    if name in INTEGER_NAMES:return 'INTEGER'
    if name=='pib_per_capita':return 'DECIMAL(24,2)'
    if name in THOUSAND_NAMES:return 'DECIMAL(24,3)'
    return 'VARCHAR'


def convert(value,name):
    if value is None or isinstance(value,str) and not value.strip():return None
    if name in INTEGER_NAMES or name=='codigo_ibge' or name in ECONOMIC_NAMES:
        try:number=Decimal(str(value))
        except InvalidOperation as error:raise ValueError(f'Valor numérico inválido em {name}: {value!r}') from error
        if not number.is_finite():raise ValueError(f'Número não finito em {name}')
        if name in INTEGER_NAMES or name=='codigo_ibge':
            if number!=number.to_integral_value():raise ValueError(f'Identificador fracionário em {name}')
            if name=='codigo_ibge':
                code=f'{int(number):07d}'
                if not re.fullmatch(r'[0-9]{7}',code):raise ValueError('Código municipal fora de sete dígitos.')
                return code
            return int(number)
        if name in THOUSAND_NAMES:number*=1000
        places=2 if name=='pib_per_capita' else 3
        if number!=number.quantize(Decimal(1).scaleb(-places)):
            raise ValueError(f'Precisão superior ao tipo de saída em {name}: {number}')
        return number
    if not isinstance(value,str):raise ValueError(f'Tipo territorial inesperado em {name}: {type(value).__name__}')
    return value


def sources():
    manifest_path=project_path(MANIFEST)
    manifest=json.loads(manifest_path.read_text(encoding='utf-8'))
    selected=manifest.get('urls_selecionadas')
    if not selected:raise ValueError('Manifesto sem seleção de publicações. Execute o download primeiro.')
    result=[]
    for url in selected:
        record=manifest['arquivos'][url]
        for extracted in record['extraidos']:
            if Path(extracted['caminho']).suffix.lower()!='.xlsx':continue
            path=project_path(extracted['caminho'])
            actual=digest(path)
            if actual!=extracted['sha256']:raise ValueError(f'XLSX diverge do manifesto: {relative(path)}')
            result.append({'path':path,'sha256':actual,'url':url,
                'periodo_referencia':record['periodo_referencia'],
                'data_download_utc':record['data_download_utc']})
    if not result:raise ValueError('Nenhum XLSX na seleção atual do manifesto.')
    return sorted(result,key=lambda r:r['periodo_referencia']['inicio'])


def schema_mapping(headers):
    aliases={normalize(original):name for original,name in zip(ORIGINAL_NAMES,NAMES)}
    mapping=[]
    for original in headers:
        key=normalize(original)
        if key not in aliases:
            raise ValueError(f'Coluna nova ou alterada no IBGE: {original!r}. Revise o contrato antes de processar.')
        mapping.append(aliases[key])
    if len(mapping)!=len(set(mapping)):raise ValueError('Nomes padronizados duplicados.')
    if not set(NAMES[:40])<=set(mapping):raise ValueError('Fonte sem todas as 40 variáveis comuns esperadas.')
    return mapping


def stage(inputs,csv_path):
    available=defaultdict(set);schema_years=defaultdict(set);nulls=Counter()
    sector_names=NAMES[32:38]+NAMES[40:43]
    sector_present=Counter()
    originals=defaultdict(set);counts=[];source_checks=[];n=0
    with csv_path.open('w',encoding='utf-8',newline='') as stream:
        writer=csv.writer(stream);writer.writerow(NAMES)
        for source in inputs:
            workbook=load_workbook(source['path'],read_only=True,data_only=True)
            try:
                sheet=workbook.worksheets[0]
                rows=sheet.iter_rows(values_only=True)
                headers=list(next(rows));mapping=schema_mapping(headers)
                for original,name in zip(headers,mapping):originals[name].add(original)
                count=0;years=set()
                for row in rows:
                    if all(v is None or isinstance(v,str) and not v.strip() for v in row):continue
                    if len(row)!=len(mapping):raise ValueError('Linha fora do leiaute XLSX.')
                    values={name:convert(value,name) for name,value in zip(mapping,row)}
                    year=values['ano']
                    if year is None or values['codigo_ibge'] is None:raise ValueError('Chave município/ano ausente.')
                    period=source['periodo_referencia']
                    if not period['inicio']<=year<=period['fim']:raise ValueError('Ano fora do período declarado da fonte.')
                    years.add(year)
                    for name in NAMES:
                        if name in mapping:schema_years[name].add(year)
                        if values.get(name) is None:nulls[name]+=1
                        else:available[name].add(year)
                    if year in {2022,2023}:
                        for name in sector_names:
                            if values.get(name) is not None:sector_present[name]+=1
                    writer.writerow([values.get(name) for name in NAMES])
                    # Controles pontuais publicados no relatório de validação.
                    if len(source_checks)<5 or year==2010 and len(source_checks)<10:
                        source_checks.append({'codigo_ibge':values['codigo_ibge'],'ano':year,
                            'pib_original_mil_reais':str(row[mapping.index('pib')]),
                            'pib_reais':str(values['pib']),
                            'pib_per_capita_original':str(row[mapping.index('pib_per_capita')]),
                            'pib_per_capita_saida':str(values['pib_per_capita'])})
                    count+=1;n+=1
                counts.append({'caminho':relative(source['path']),'sha256':source['sha256'],
                    'url_original':source['url'],'data_download_utc':source['data_download_utc'],
                    'aba':sheet.title,'linhas':count,'colunas':len(headers),'anos':sorted(years)})
                print(f'Lido: {source["path"].name}: {count:,} registros; {len(headers)} colunas.',flush=True)
            finally:workbook.close()
    return {'linhas_lidas':n,'fontes':counts,'originais':originals,'anos_disponiveis':available,
            'anos_no_esquema':schema_years,'ausencias_esperadas':dict(nulls),
            'setoriais_2022_2023_nao_nulos_entrada':dict(sector_present),
            'amostras_conversao':source_checks}


def validate(connection,expected,metadata):
    count=connection.execute('SELECT count(*) FROM pib').fetchone()[0]
    if count!=metadata['linhas_lidas']:raise ValueError('Contagem consolidada diverge das entradas.')
    duplicates=connection.execute('SELECT count(*) FROM (SELECT codigo_ibge,ano FROM pib GROUP BY codigo_ibge,ano HAVING count(*)>1)').fetchone()[0]
    if duplicates:raise ValueError(f'Chaves município/ano duplicadas: {duplicates}; nenhuma linha foi descartada.')
    invalid=connection.execute("SELECT count(*) FROM pib WHERE ano IS NULL OR codigo_ibge IS NULL OR NOT regexp_full_match(codigo_ibge,'[0-9]{7}')").fetchone()[0]
    if invalid:raise ValueError('Chaves ausentes ou códigos inválidos no consolidado.')
    historical=connection.execute('SELECT count(*) FROM pib WHERE ano BETWEEN 2002 AND 2023').fetchone()[0]
    if historical!=HISTORICAL_ROWS:raise ValueError(f'Esperadas {HISTORICAL_ROWS} observações de 2002–2023; encontradas {historical}.')
    if expected is not None and count!=expected:raise ValueError(f'Esperadas {expected} linhas totais; encontradas {count}.')
    years=[row[0] for row in connection.execute('SELECT DISTINCT ano FROM pib ORDER BY ano').fetchall()]
    if years!=list(range(2002,years[-1]+1)):raise ValueError('Período consolidado tem lacunas de anos.')
    if years[-1]==2023 and count!=HISTORICAL_ROWS:raise ValueError('Total difere das 122.466 linhas esperadas.')
    actual_nulls=dict(zip(NAMES,connection.execute('SELECT '+','.join(f'count(*) FILTER (WHERE "{name}" IS NULL)' for name in NAMES)+' FROM pib').fetchone()))
    if any(actual_nulls[name]!=metadata['ausencias_esperadas'].get(name,0) for name in NAMES):raise ValueError('Valores ausentes não foram preservados.')
    names=NAMES[32:38]+NAMES[40:43]
    non_null=connection.execute('SELECT '+','.join(f'count("{name}")' for name in names)+' FROM pib WHERE ano IN (2022,2023)').fetchone()
    if any(value!=metadata['setoriais_2022_2023_nao_nulos_entrada'].get(name,0) for name,value in zip(names,non_null)):
        raise ValueError('Preenchimento dos indicadores setoriais/atividades de 2022–2023 diverge da fonte.')
    return {'observacoes':count,'colunas':len(NAMES),'periodo':[years[0],years[-1]],
        'observacoes_2002_2023':historical,'esperado_2002_2023':HISTORICAL_ROWS,
        'chaves_duplicadas':duplicates,'chaves_invalidas_ou_ausentes':invalid,
        'ausencias_preservadas':True,'ausencias_por_coluna':actual_nulls,
        'indicadores_setoriais_e_atividades_2022_2023_ausentes':not any(non_null),
        'preenchimento_setorial_2022_2023_igual_a_fonte':True}


def dictionary(metadata):
    variables=[]
    for original,name in zip(ORIGINAL_NAMES,NAMES):
        if name in THOUSAND_NAMES:source_unit,unit,factor='R$ mil','R$',1000
        elif name=='pib_per_capita':source_unit,unit,factor='R$ por habitante','R$ por habitante',1
        else:source_unit=unit='ano' if name=='ano' else 'identificador' if name.startswith('codigo_') else 'categoria ou nome';factor=1
        description=re.sub(r'\s*\(R\$[^)]*\)','',original)
        if name=='codigo_ibge':description+='; identificador textual municipal de sete dígitos.'
        if name in ECONOMIC_NAMES:description+='; valores nominais, a preços correntes.'
        if name in {'municipio_regiao_geografica_imediata','municipio_regiao_geografica_intermediaria'}:
            description+='; classifica a condição Polo/do Entorno, não é um código municipal.'
        variables.append({'nome_original':original,'nomes_originais_nos_xlsx':sorted(metadata['originais'][name]),
            'nome_padronizado':name,'descricao':description,'tipo_parquet':sql_type(name),
            'unidade_original':source_unit,'unidade_saida':unit,'fator_conversao':factor,
            'precos':'correntes' if name in ECONOMIC_NAMES else None,
            'anos_presentes_no_esquema_original':sorted(metadata['anos_no_esquema'][name]),
            'anos_com_valores_disponiveis':sorted(metadata['anos_disponiveis'][name]),
            'observacao_ausencias':'Ausências preservadas como NULL; colunas inexistentes na fonte antiga recebem NULL.'})
    return {'gerado_em_utc':now(),'chave_primaria':['codigo_ibge','ano'],
        'ordenacao':['codigo_ibge','ano'],'variaveis':variables,
        'notas':['Sem deflacionamento, taxas de crescimento ou indicadores derivados.',
            'Não combinar novamente os formatos TXT/ODS: são versões dos mesmos dados.',
            'PIB per capita de 2022–2023 utiliza referências do Censo 2022; consultar notas originais.',
            'Anos disponíveis são apurados a partir das células não vazias; existência da coluna não implica preenchimento.']}


def replace(source,destination):
    for attempt in range(6):
        try:source.replace(destination);return
        except PermissionError:
            if attempt==5:raise
            time.sleep(.25*(attempt+1))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--expected-rows',type=int,default=None,
        help='Validação opcional do total após atualizações; 2002–2023 sempre exige 122466 linhas.')
    args=parser.parse_args()
    config=json.loads(project_path('config/analysis.json').read_text(encoding='utf-8-sig'))
    output=project_path(config['outputs']['processed']);output.mkdir(parents=True,exist_ok=True)
    inputs=sources()
    # Temporários de leitura fora da pasta sincronizada evitam bloqueios do Dropbox.
    with tempfile.TemporaryDirectory(prefix='pib_processamento_') as temporary:
        temporary=Path(temporary)
        metadata=stage(inputs,temporary/'entrada.csv')
        connection=duckdb.connect()
        try:
            connection.execute("CREATE TABLE pib AS SELECT * FROM read_csv(?,header=true,columns=?,nullstr='',auto_detect=false)",
                [str(temporary/'entrada.csv'),{name:sql_type(name) for name in NAMES}])
            validations=validate(connection,args.expected_rows,metadata)
            parquet=temporary/'pib_municipios.parquet'
            # O caminho é passado como parâmetro; não é interpolado em SQL.
            connection.execute("COPY (SELECT * FROM pib ORDER BY codigo_ibge,ano) TO ? (FORMAT PARQUET, COMPRESSION ZSTD)",[str(parquet)])
            check=connection.read_parquet(str(parquet));check.create('parquet_verificado')
            differences=connection.execute('SELECT count(*) FROM ((SELECT * FROM pib EXCEPT ALL SELECT * FROM parquet_verificado) UNION ALL (SELECT * FROM parquet_verificado EXCEPT ALL SELECT * FROM pib))').fetchone()[0]
            if differences:raise ValueError('Parquet não preservou os valores consolidados.')
            ordering=connection.execute('SELECT count(*) FROM (SELECT codigo_ibge,ano,lag(codigo_ibge) OVER (ORDER BY file_row_number) AS anterior_codigo,lag(ano) OVER (ORDER BY file_row_number) AS anterior_ano FROM read_parquet(?,file_row_number=true)) WHERE codigo_ibge<anterior_codigo OR (codigo_ibge=anterior_codigo AND ano<anterior_ano)',[str(parquet)]).fetchone()[0]
            if ordering:raise ValueError('Parquet não está ordenado por município/ano.')
            if any(digest(s['path'])!=s['sha256'] for s in inputs):raise ValueError('Um XLSX mudou durante a execução.')
            validations.update(parquet_reaberto_e_valores_conferidos=True,
                ordenacao_verificada=True,originais_preservados=True,
                conversao_mil_reais_para_reais=1000,pib_per_capita_unidade_preservada=True,
                precos='correntes',sha256_parquet=digest(parquet))
            report={'gerado_em_utc':now(),'destino':relative(output/'pib_municipios.parquet'),
                'fontes':metadata['fontes'],'validacoes':validations,
                'exemplos_validacao_unidades':metadata['amostras_conversao']}
            (temporary/'pib_municipios_dicionario.json').write_text(json.dumps(dictionary(metadata),ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
            (temporary/'pib_municipios_validacao.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
            for name in ['pib_municipios_dicionario.json','pib_municipios_validacao.json','pib_municipios.parquet']:
                partial=output/(name+'.partial')
                shutil.copy2(temporary/name,partial)
                replace(partial,output/name)
        finally:connection.close()
    print(f'Concluído: {validations["observacoes"]:,} observações; {len(NAMES)} colunas; '
        f'{validations["periodo"][0]}–{validations["periodo"][1]}.',flush=True)
    print(f'Parquet: {relative(output/"pib_municipios.parquet")}\n'
        'Chave única, ordenação, valores ausentes, unidades e integridade dos originais validados.',flush=True)


if __name__=='__main__':main()
