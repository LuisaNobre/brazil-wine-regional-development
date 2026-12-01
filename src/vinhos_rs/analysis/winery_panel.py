"""Bases nacionais locais para futura integração com o PIB, sem análise econômica."""
from collections import Counter
from datetime import datetime, timezone
import csv
import hashlib
from html import escape
import json
from pathlib import Path
import shutil
import tempfile

import duckdb
from ..ingestion.sipeagro import consolidate, source_rows
from ..ingestion.receita_national import run as receita_scan, CNAES
from ..geography.territorial_match import Territory, reconcile, ALIASES

RECEITA_SCHEMA={
    'cnpj':'VARCHAR','cnpj_valido':'BOOLEAN','nome_fantasia_receita':'VARCHAR',
    'matriz_filial':'VARCHAR','situacao_cadastral_codigo':'VARCHAR','situacao_cadastral':'VARCHAR',
    'data_inicio_atividade':'DATE','data_inicio_atividade_original':'VARCHAR','data_inicio_atividade_invalida':'BOOLEAN',
    'data_situacao_cadastral':'DATE','data_situacao_original':'VARCHAR','data_situacao_invalida':'BOOLEAN',
    'cnae_principal':'VARCHAR','cnaes_secundarios':'VARCHAR[]',
    'fabricacao_vinho_principal':'BOOLEAN','fabricacao_vinho_secundario':'BOOLEAN',
    'cultivo_uva_principal':'BOOLEAN','cultivo_uva_secundario':'BOOLEAN',
    'uf_receita':'VARCHAR','codigo_municipio_receita':'VARCHAR','municipio_receita_original':'VARCHAR',
    'codigo_ibge_receita':'VARCHAR','territorio_receita_status':'VARCHAR','territorio_receita_candidatos':'VARCHAR[]',
    'cep_receita':'VARCHAR','endereco_receita':'VARCHAR','referencia_receita':'VARCHAR',
    'codigo_ibge':'VARCHAR','municipio_ibge':'VARCHAR','uf':'VARCHAR','codigo_ibge_presente_pib':'BOOLEAN',
}
SIP_SCHEMA={**RECEITA_SCHEMA,
    'id_estabelecimento':'VARCHAR','tipo_pessoa':'VARCHAR','unidade_identificacao':'VARCHAR',
    'registros_mapa':'VARCHAR[]','nomes_sipeagro':'VARCHAR[]','ufs_sipeagro':'VARCHAR[]',
    'municipios_sipeagro_originais':'VARCHAR[]','uf_sipeagro':'VARCHAR',
    'vinicola_definicao_principal':'BOOLEAN','cantina_vinho':'BOOLEAN','criterio_inclusao':'VARCHAR',
    'categoria_vinho':'BOOLEAN','atividades_vinho':'VARCHAR[]','atividades_sipeagro':'VARCHAR[]',
    'categorias_sipeagro':'VARCHAR[]','associacoes_sipeagro_json':'VARCHAR',
    'datas_concessao_registro':'DATE[]','primeira_data_concessao_registro':'DATE',
    'datas_concessao_producao_vinho':'DATE[]','primeira_data_concessao_producao_vinho':'DATE',
    'multiplas_datas_concessao':'BOOLEAN','multiplas_datas_producao_vinho':'BOOLEAN',
    'concessao_anterior_1950':'BOOLEAN','producao_vinho_anterior_1950':'BOOLEAN',
    'concessao_anterior_inicio_receita':'BOOLEAN','concessao_producao_anterior_inicio_receita':'BOOLEAN',
    'localidades_sipeagro_resolvidas_json':'VARCHAR','codigos_ibge_sipeagro':'VARCHAR[]',
    'multiplas_localidades_sipeagro':'BOOLEAN','territorio_status':'VARCHAR',
    'territorio_divergente':'BOOLEAN','territorio_ambiguo':'BOOLEAN',
    'receita_correspondencia':'VARCHAR','situacao_registro_mapa':'VARCHAR','referencia_sipeagro':'VARCHAR',
}


def digest(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def parse_receita_date(raw):
    if not raw or raw=='00000000':return None,bool(raw)
    try:return datetime.strptime(raw,'%Y%m%d').date().isoformat(),False
    except ValueError:return None,True


def receita_record(r,municipalities,territory,pib_codes):
    name=municipalities.get(r['municipio_receita'])
    match=territory.resolve(r['uf'],name)
    code=match['codigo_ibge'];opening,bad_opening=parse_receita_date(r['inicio_atividade'])
    status_date,bad_status=parse_receita_date(r['data_situacao'])
    secondary=r['cnaes_secundarios']
    return {
        'cnpj':r['cnpj'],'cnpj_valido':r['cnpj_valido'],'nome_fantasia_receita':r['nome_fantasia'],
        'matriz_filial':r['matriz_filial'],'situacao_cadastral_codigo':r['situacao_codigo'],
        'situacao_cadastral':r['situacao'],'data_inicio_atividade':opening,
        'data_inicio_atividade_original':r['inicio_atividade'],'data_inicio_atividade_invalida':bad_opening,
        'data_situacao_cadastral':status_date,'data_situacao_original':r['data_situacao'],
        'data_situacao_invalida':bad_status,'cnae_principal':r['cnae_principal'],
        'cnaes_secundarios':secondary,'fabricacao_vinho_principal':r['cnae_principal']=='1112700',
        'fabricacao_vinho_secundario':'1112700' in secondary,
        'cultivo_uva_principal':r['cnae_principal']=='0132600','cultivo_uva_secundario':'0132600' in secondary,
        'uf_receita':r['uf'],'codigo_municipio_receita':r['municipio_receita'],
        'municipio_receita_original':name,'codigo_ibge_receita':code,
        'territorio_receita_status':match['metodo'],'territorio_receita_candidatos':match['candidatos'],
        'cep_receita':r['cep'],'endereco_receita':', '.join(v for v in [r['tipo_logradouro'],r['logradouro'],r['numero'],r['complemento'],r['bairro']] if v),
        'referencia_receita':'2026-11','codigo_ibge':code,'municipio_ibge':territory.names.get(code),
        'uf':territory.ufs.get(code,r['uf']),'codigo_ibge_presente_pib':code in pib_codes if code else None,
    },match


def sip_record(p,receipt,receipt_match,territory,pib_codes):
    record={name:None for name in RECEITA_SCHEMA}
    if receipt:record.update(receipt)
    localities=[territory.resolve(uf,name) for uf,name in p['localidades']]
    code,status,divergent,ambiguous=reconcile(localities,receipt_match)
    grants=p['datas_concessao_registro'];production=p['datas_concessao_producao_vinho']
    first=grants[0] if grants else None;first_production=production[0] if production else None
    opening=record['data_inicio_atividade']
    principal=p['produtor_vinho'];cantina=p['cantina_vinho']
    record.update({
        'cnpj':p['cnpj'],'cnpj_valido':True if p['tipo_pessoa']=='PJ' else None,
        'id_estabelecimento':p['id_estabelecimento'],'tipo_pessoa':p['tipo_pessoa'],
        'unidade_identificacao':p['unidade_identificacao'],'registros_mapa':p['registros'],
        'nomes_sipeagro':p['razoes_sociais'],'ufs_sipeagro':p['ufs'],
        'municipios_sipeagro_originais':p['municipios'],'uf_sipeagro':p['ufs'][0] if len(p['ufs'])==1 else None,
        'vinicola_definicao_principal':principal,'cantina_vinho':cantina,
        'criterio_inclusao':'principal_e_cantina' if principal and cantina else 'principal' if principal else 'somente_cantina',
        'categoria_vinho':p['categoria_vinho'],'atividades_vinho':p['atividades_vinho'],
        'atividades_sipeagro':p['atividades'],'categorias_sipeagro':p['categorias'],
        'associacoes_sipeagro_json':json.dumps(p['linhas_originais'],ensure_ascii=False),
        'datas_concessao_registro':grants,'primeira_data_concessao_registro':first,
        'datas_concessao_producao_vinho':production,'primeira_data_concessao_producao_vinho':first_production,
        'multiplas_datas_concessao':len(grants)>1,'multiplas_datas_producao_vinho':len(production)>1,
        'concessao_anterior_1950':bool(first and first<'1950-01-01'),
        'producao_vinho_anterior_1950':bool(first_production and first_production<'1950-01-01'),
        'concessao_anterior_inicio_receita':first<opening if first and opening else None,
        'concessao_producao_anterior_inicio_receita':first_production<opening if first_production and opening else None,
        'localidades_sipeagro_resolvidas_json':json.dumps(localities,ensure_ascii=False),
        'codigos_ibge_sipeagro':sorted({r['codigo_ibge'] for r in localities if r['codigo_ibge']}),
        'multiplas_localidades_sipeagro':len(p['localidades'])>1,
        'territorio_status':status,'territorio_divergente':divergent,'territorio_ambiguo':ambiguous,
        'codigo_ibge':code,'municipio_ibge':territory.names.get(code),
        'uf':territory.ufs.get(code,p['ufs'][0] if len(p['ufs'])==1 else None),
        'codigo_ibge_presente_pib':code in pib_codes if code else None,
        'receita_correspondencia':'nao_aplicavel_pf' if p['tipo_pessoa']=='PF' else 'cnpj_completo' if receipt else 'nao_localizado',
        'situacao_registro_mapa':None,'referencia_sipeagro':'2026-11',
    })
    return record


def write_parquet(connection,rows,schema,path,key):
    if not rows:raise ValueError(f'Base vazia: {path.name}')
    input_path=path.with_suffix('.jsonl')
    with input_path.open('w',encoding='utf-8') as stream:
        for row in rows:stream.write(json.dumps(row,ensure_ascii=False)+'\n')
    table='saida_'+key
    connection.execute(f'CREATE OR REPLACE TABLE {table} AS SELECT * FROM read_json(?,format=\'newline_delimited\',columns=?)',[str(input_path),schema])
    count=connection.execute(f'SELECT count(*),count(DISTINCT {key}) FROM {table}').fetchone()
    if count!=(len(rows),len(rows)):raise ValueError(f'Unidade duplicada na saída {path.name}: {count}')
    connection.execute(f'COPY (SELECT * FROM {table} ORDER BY {key}) TO ? (FORMAT PARQUET,COMPRESSION ZSTD)',[str(path)])
    stored=connection.read_parquet(str(path));stored.create_view('verificacao')
    differences=connection.execute(f'SELECT count(*) FROM ((SELECT * FROM {table} EXCEPT ALL SELECT * FROM verificacao) UNION ALL (SELECT * FROM verificacao EXCEPT ALL SELECT * FROM {table}))').fetchone()[0]
    connection.execute('DROP VIEW verificacao')
    if differences:raise ValueError('Valores alterados na gravação Parquet.')
    return {'arquivo':path.name,'linhas':len(rows),'colunas':len(schema),'chave':key,
        'duplicatas':0,'parquet_reaberto_igual_a_entrada':True,'sha256':digest(path)}


SPECIAL_DESCRIPTIONS={
    'id_estabelecimento':'Chave PJ:<CNPJ de 14 dígitos> ou PF:<registro MAPA>; PF não equivale a CPF/pessoa única.',
    'cnpj':'CNPJ completo do estabelecimento; nulo para PF. Zeros à esquerda preservados.',
    'vinicola_definicao_principal':'Legislação de vinhos, categoria VINHO e atividade PRODUTOR OU ELABORADOR simultâneas na mesma linha.',
    'cantina_vinho':'Atividade CANTINA e categoria VINHO na mesma linha; indicadora independente.',
    'codigo_ibge':'Município de sete dígitos resolvido; nulo em divergência confirmada ou ambiguidade.',
    'codigo_ibge_presente_pib':'Código final existe em pib_municipios.parquet; não implica cobertura em todos os anos.',
    'primeira_data_concessao_producao_vinho':'Primeira concessão entre as linhas da definição principal, nunca mínimo das outras atividades.',
    'primeira_data_concessao_registro':'Menor concessão observada em todas as atividades/categorias do estabelecimento; não comprova início da produção.',
    'associacoes_sipeagro_json':'Associações originais de registro, localidade, atividade, legislação, categoria e data; sem CPF.',
    'situacao_registro_mapa':'Não disponibilizada na fonte; sempre nula, independente da situação na Receita.',
    'territorio_divergente':'Municípios/UFs das fontes incompatíveis; código final não atribuído automaticamente.',
    'territorio_ambiguo':'Múltiplos municípios ou distrito ambíguo; mantido para revisão.',
    'concessao_anterior_1950':'Alerta exploratório de data anterior a 1950; não invalida nem exclui registro.',
    'referencia_receita':'2026-11, referência declarada para os arquivos originais.',
    'data_inicio_atividade':'Data de início de atividade cadastrada na Receita; não comprova início efetivo da produção de vinho.',
    'data_situacao_cadastral':'Data da situação cadastral atual na Receita, distinta da concessão do registro MAPA.',
    'datas_concessao_registro':'Todas as datas distintas de concessão das linhas SIPEAGRO do estabelecimento, preservadas como lista.',
    'datas_concessao_producao_vinho':'Datas somente das linhas que atendem à definição principal simultaneamente.',
    'uf_sipeagro':'UF única declarada no SIPEAGRO; nula quando há mais de uma UF. Base do resumo por UF.',
    'codigo_municipio_receita':'Código municipal próprio da Receita, preservado em texto; não é código IBGE.',
    'codigo_ibge_receita':'Código IBGE resolvido pelo nome municipal da tabela Receita e UF do estabelecimento.',
    'codigos_ibge_sipeagro':'Lista de códigos IBGE resolvidos das localidades originais do SIPEAGRO, sem escolher entre municípios diferentes.',
    'territorio_receita_candidatos':'Candidatos na referência IBGE local; lista não equivale a atribuição confirmada.',
    'receita_correspondencia':'cnpj_completo, nao_localizado ou nao_aplicavel_pf. Nenhuma correspondência por CNPJ básico.',
    'criterio_inclusao':'principal, principal_e_cantina ou somente_cantina; delimita a população de cada análise futura.',
    'cnaes_secundarios':'Lista completa de CNAEs secundários distintos, como códigos textuais de sete dígitos.',
    'fabricacao_vinho_principal':'CNAE principal igual a 1112700; não depende da situação cadastral.',
    'fabricacao_vinho_secundario':'1112700 presente na lista de secundários, inclusive se também é principal.',
    'cultivo_uva_principal':'CNAE principal igual a 0132600.',
    'cultivo_uva_secundario':'0132600 presente na lista de secundários; zeros à esquerda preservados.',
}


def dictionary(schema,base):
    return {'base':base,'gerado_em_utc':datetime.now(timezone.utc).isoformat(),
        'escopo':'Dados cadastrais nominais/administrativos; sem indicadores econômicos derivados.',
        'variaveis':[{'nome':name,'tipo_parquet':kind,
            'descricao':SPECIAL_DESCRIPTIONS.get(name,name.replace('_',' ').capitalize()+'.'),
            'unidade':'data civil' if kind.startswith('DATE') else 'indicador booleano' if kind=='BOOLEAN' else 'identificador' if name.startswith(('codigo','cnpj','id_')) else 'categoria, texto ou lista',
            'fonte':'SIPEAGRO/MAPA e/ou Receita Federal, conforme sufixo e descrição',
            'ausencia':'NULL = não informado, não aplicável ou não resolvido; não convertido em zero.'} for name,kind in schema.items()],
        'notas':['PJ é identificada por CNPJ completo, PF por registro MAPA; não se trata de unidade empresarial idêntica.',
            'Receita sem filtro prévio de CNAE ou situação no cruzamento.',
            'A base SIPEAGRO inclui definição principal OU cantina; use vinicola_definicao_principal para o recorte principal.',
            'CNAEs principal e secundários não comprovam produção efetiva nem visitação.',
            'Datas de concessão e de início cadastral são distintas; não representam estoque histórico ativo.']}


def summary(rows,field):
    return dict(sorted(Counter(str(r.get(field)) if r.get(field) is not None else 'NAO_RESOLVIDO' for r in rows).items()))


def date_years(rows,field):
    return dict(sorted(Counter(r[field][:4] for r in rows if r.get(field)).items()))


def html_table(headers,rows):
    return '<div class="scroll"><table><tr>'+''.join('<th>'+escape(str(h))+'</th>' for h in headers)+'</tr>'+''.join('<tr>'+''.join('<td>'+escape(str(v))+'</td>' for v in row)+'</tr>' for row in rows)+'</table></div>'


def html_report(report):
    sip=report['sipeagro'];rec=report['receita_cnaes']
    body=['<!doctype html><html lang="pt-BR"><meta charset="utf-8"><title>Validação — bases nacionais de vinícolas</title><style>body{font:16px/1.6 system-ui;max-width:1350px;margin:2rem auto;padding:1rem;color:#25382f}h1,h2{color:#722b49}table{border-collapse:collapse;font-size:14px}th,td{padding:8px;border:1px solid #d7dcd5;text-align:left}th{background:#f0f2ed}.scroll{overflow:auto;max-height:700px}pre{white-space:pre-wrap}summary{cursor:pointer;font-weight:bold}</style><h1>Validação — bases nacionais SIPEAGRO/Receita</h1><p>Uso local, sem publicar identificadores no GitHub Pages. Definição principal: legislação de vinhos, categoria VINHO e PRODUTOR OU ELABORADOR na mesma linha. A saída também preserva Cantina como indicador e inclui os casos somente Cantina. CPF não é exportado; PF é identificada por código de registro MAPA.</p>']
    body.append('<h2>Resumo SIPEAGRO</h2><pre>'+escape(json.dumps(sip,ensure_ascii=False,indent=2))+'</pre>')
    body.append('<h2>Estabelecimentos SIPEAGRO por UF</h2>'+html_table(['UF declarada no SIPEAGRO','PJ','PF (registro MAPA)','Total','Definição principal','Cantina'],report['por_uf']))
    body.append('<h2>Receita: CNAEs 1112700 ou 0132600</h2><pre>'+escape(json.dumps(rec,ensure_ascii=False,indent=2))+'</pre>')
    for title,key in [('Investigação de múltiplas localidades','investigacao_multiplas_localidades'),('Concessões anteriores a 1950 — todo SIPEAGRO','concessoes_antigas'),('Territórios que exigem revisão na base principal','territorios_revisao'),('Datas anteriores à abertura cadastral','datas_anterior_abertura')]:
        body.append('<details><summary>'+title+'</summary><pre>'+escape(json.dumps(report[key],ensure_ascii=False,indent=2))+'</pre></details>')
    body.append('<h2>Anos de concessão — uma contagem por estabelecimento</h2>'+html_table(['Ano','Primeira concessão, qualquer atividade — base de vinícolas','Primeira concessão específica de produção de vinho'],[[year,sip['anos_primeira_concessao'].get(year,0),sip['anos_primeira_concessao_producao_vinho'].get(year,0)] for year in sorted(set(sip['anos_primeira_concessao'])|set(sip['anos_primeira_concessao_producao_vinho']))]))
    body.append('<h2>Fontes e validações técnicas</h2><pre>'+escape(json.dumps({k:report[k] for k in ['fontes','produtos','regras_territoriais','integridade','limites']},ensure_ascii=False,indent=2))+'</pre></html>')
    return ''.join(body)


def run(root):
    config=json.loads((root/'config/analysis.json').read_text(encoding='utf-8-sig'))
    output=root/config['outputs']['processed'];output.mkdir(parents=True,exist_ok=True)
    if not output.resolve().is_relative_to(root.resolve()):raise ValueError('Saída fora do projeto.')
    pib=output/'pib_municipios.parquet'
    if not pib.exists():raise FileNotFoundError('Execute primeiro process_pib_municipios.py.')
    # Protege os arquivos públicos e as fontes sem gravá-los nem solicitar rede.
    public={str(p):digest(p) for p in (root/'site').rglob('*') if p.is_file() and 'node_modules' not in p.parts}
    sip=consolidate(root,uf=None);consolidate(root,uf='RS')
    raw=source_rows(root);national=receita_scan(root,set(sip['perfis']))
    territory=Territory(root)
    with (root/'dados/receita_cnpj/municipios.csv').open(encoding='utf-8-sig',newline='') as stream:
        pairs=list(csv.reader(stream,delimiter=';'))
    municipalities=dict(pairs)
    if len(municipalities)!=len(pairs):raise ValueError('Códigos municipais Receita duplicados.')
    connection=duckdb.connect()
    try:
        pib_codes={r[0] for r in connection.execute('SELECT DISTINCT codigo_ibge FROM read_parquet(?)',[str(pib)]).fetchall()}
        receipt={};receipt_matches={}
        for r in national['records']:
            receipt[r['cnpj']],receipt_matches[r['cnpj']]=receita_record(r,municipalities,territory,pib_codes)
        main=[];multiple=[];ancient=[]
        for p in sip['estabelecimentos'].values():
            cnpj=p['cnpj'];joined=sip_record(p,receipt.get(cnpj),receipt_matches.get(cnpj),territory,pib_codes)
            selected=p['produtor_vinho'] or p['cantina_vinho']
            if selected:main.append(joined)
            details={k:joined[k] for k in ['id_estabelecimento','nomes_sipeagro','ufs_sipeagro','municipios_sipeagro_originais','registros_mapa','primeira_data_concessao_registro','primeira_data_concessao_producao_vinho','data_inicio_atividade','uf_receita','codigo_municipio_receita','municipio_receita_original','codigo_ibge_receita','codigos_ibge_sipeagro','codigo_ibge','territorio_status','localidades_sipeagro_resolvidas_json','vinicola_definicao_principal','cantina_vinho']}
            if len(p['localidades'])>1:multiple.append(details)
            if joined['concessao_anterior_1950']:ancient.append(details)
        thematic=[receipt[r['cnpj']] for r in national['records'] if r['cnae_principal'] in CNAES or CNAES.intersection(r['cnaes_secundarios'])]
        if len({r['id_estabelecimento'] for r in main})!=len(main):raise ValueError('Unidade SIPEAGRO duplicada.')
        if any(r['tipo_pessoa']=='PF' and r['cnpj'] is not None for r in main):raise ValueError('CPF/CNPJ indevido em PF.')
        por_uf=[]
        for uf in sorted(set(territory.ufs.values())|{r['uf_sipeagro'] or 'NAO_RESOLVIDA' for r in main}):
            subset=[r for r in main if (r['uf_sipeagro'] or 'NAO_RESOLVIDA')==uf]
            por_uf.append([uf,sum(r['tipo_pessoa']=='PJ' for r in subset),sum(r['tipo_pessoa']=='PF' for r in subset),len(subset),sum(r['vinicola_definicao_principal'] for r in subset),sum(r['cantina_vinho'] for r in subset)])
        report={'gerado_em_utc':datetime.now(timezone.utc).isoformat(),
            'fontes':{'sipeagro':sip['fonte'],'receita':national['fontes'],'referencia_receita':'2026-11',
                'registros_receita_examinados':sum(s['stats']['registros_lidos'] for s in national['fontes']),
                'pib':{'arquivo':pib.relative_to(root).as_posix(),'sha256':digest(pib),'codigos_distintos':len(pib_codes)}},
            'sipeagro':{'linhas_fonte':raw['contagens'],'estabelecimentos_todos_produtos':len(sip['estabelecimentos']),
                'base_principal_mais_cantinas':len(main),'definicao_principal':sum(r['vinicola_definicao_principal'] for r in main),
                'cantina':sum(r['cantina_vinho'] for r in main),'somente_cantina':sum(not r['vinicola_definicao_principal'] for r in main),
                'tipo_pessoa':summary(main,'tipo_pessoa'),'correspondencias_receita':summary(main,'receita_correspondencia'),
                'situacoes_receita':summary(main,'situacao_cadastral'),'territorio_status':summary(main,'territorio_status'),
                'datas_disponiveis':{k:sum(r.get(k) is not None for r in main) for k in ['primeira_data_concessao_registro','primeira_data_concessao_producao_vinho','data_inicio_atividade','data_situacao_cadastral']},
                'multiplas_datas_concessao':sum(r['multiplas_datas_concessao'] for r in main),
                'multiplas_datas_concessao_todo_sipeagro':sum(len(p['datas_concessao_registro'])>1 for p in sip['estabelecimentos'].values()),
                'anos_primeira_concessao':date_years(main,'primeira_data_concessao_registro'),
                'anos_primeira_concessao_producao_vinho':date_years(main,'primeira_data_concessao_producao_vinho'),
                'codigos_ibge_resolvidos':sum(r['codigo_ibge'] is not None for r in main),
                'codigos_presentes_pib':sum(r['codigo_ibge_presente_pib'] is True for r in main)},
            'receita_cnaes':{'estabelecimentos':len(thematic),'por_uf':summary(thematic,'uf_receita'),
                'situacoes':summary(thematic,'situacao_cadastral'),'matriz_filial':summary(thematic,'matriz_filial'),
                'fabricacao_vinho':sum(r['fabricacao_vinho_principal'] or r['fabricacao_vinho_secundario'] for r in thematic),
                'cultivo_uva':sum(r['cultivo_uva_principal'] or r['cultivo_uva_secundario'] for r in thematic),
                'ambos_cnaes':sum((r['fabricacao_vinho_principal'] or r['fabricacao_vinho_secundario']) and (r['cultivo_uva_principal'] or r['cultivo_uva_secundario']) for r in thematic),
                'flags_cnaes':{k:sum(r[k] for r in thematic) for k in ['fabricacao_vinho_principal','fabricacao_vinho_secundario','cultivo_uva_principal','cultivo_uva_secundario']},
                'datas_disponiveis':{k:sum(r.get(k) is not None for r in thematic) for k in ['data_inicio_atividade','data_situacao_cadastral']},
                'territorio_status':summary(thematic,'territorio_receita_status'),
                'codigos_ibge_resolvidos':sum(r['codigo_ibge'] is not None for r in thematic),
                'codigos_presentes_pib':sum(r['codigo_ibge_presente_pib'] is True for r in thematic),
                'cnpjs_invalidos_preservados':sum(not r['cnpj_valido'] for r in thematic),
                'duplicatas_identicas_removidas_universo_selecionado':national['duplicatas_identicas_removidas']},
            'por_uf':por_uf,'investigacao_multiplas_localidades':multiple,'concessoes_antigas':ancient,
            'territorios_revisao':[{k:r[k] for k in ['id_estabelecimento','nomes_sipeagro','municipios_sipeagro_originais','municipio_receita_original','codigos_ibge_sipeagro','codigo_ibge_receita','territorio_status']} for r in main if r['territorio_status']!='concordante'],
            'datas_anterior_abertura':[{k:r[k] for k in ['id_estabelecimento','primeira_data_concessao_registro','primeira_data_concessao_producao_vinho','data_inicio_atividade']} for r in main if r['concessao_anterior_inicio_receita']],
            'regras_territoriais':{'aliases_documentados':{uf+':'+name:target for (uf,name),target in ALIASES.items()},
                'regra_final':'Concordância ou única fonte resolvida; divergências confirmadas e ambiguidades ficam com código final nulo.',
                'uf_resumo':'UF declarada no SIPEAGRO, não UF substituída pela Receita.'},
            'limites':['Concessão é data administrativa observada, não início efetivo da produção.',
                'Início e situação da Receita são cadastro em novembro de 2026, não estoque histórico.',
                'Datas anteriores a 1950 são apenas alerta, sem exclusão automática.',
                'PF usa registro MAPA e não CPF; contagens não equivalem a pessoas físicas únicas.',
                'Nenhum dado de pessoa física ou identificador foi exportado para site/.']}
        with tempfile.TemporaryDirectory(prefix='vinicolas_') as temporary:
            temporary=Path(temporary)
            products=[write_parquet(connection,main,SIP_SCHEMA,temporary/'vinicolas_sipeagro_cnpj.parquet','id_estabelecimento'),
                write_parquet(connection,thematic,RECEITA_SCHEMA,temporary/'estabelecimentos_cnaes_vinho_uva.parquet','cnpj')]
            report['produtos']=products
            report['integridade']={'dez_partes':len(national['fontes'])==10,'parquets_conferidos':True,
                'sipeagro_original_preservado':digest(root/sip['fonte']['arquivo'])==sip['fonte']['sha256'],
                'site_publico_inalterado':all(digest(Path(path))==sha for path,sha in public.items()),
                'fontes_receita_tamanho_mtime_inalterados':all((root/'dados/receita_cnpj'/s['arquivo']).stat().st_size==s['signature']['bytes'] and (root/'dados/receita_cnpj'/s['arquivo']).stat().st_mtime_ns==s['signature']['mtime_ns'] for s in national['fontes'])}
            if not all(report['integridade'].values()):raise ValueError('Verificação de integridade falhou.')
            for name,schema in [('vinicolas_sipeagro_cnpj',SIP_SCHEMA),('estabelecimentos_cnaes_vinho_uva',RECEITA_SCHEMA)]:
                (temporary/(name+'_dicionario.json')).write_text(json.dumps(dictionary(schema,name),ensure_ascii=False,indent=2),encoding='utf-8')
            (temporary/'vinicolas_validacao.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
            (temporary/'vinicolas_validacao.html').write_text(html_report(report),encoding='utf-8')
            for path in temporary.iterdir():
                if path.suffix=='.jsonl':continue
                target=output/(path.name+'.partial');shutil.copy2(path,target);target.replace(output/path.name)
        refresh_legacy(root,sip,national)
        print(json.dumps({'sipeagro':report['sipeagro'],'receita_cnaes':report['receita_cnaes'],'por_uf':por_uf},ensure_ascii=False,indent=2),flush=True)
        return report
    finally:connection.close()


def refresh_legacy(root,sip,national):
    """Atualiza caches cadastrais equivalentes, sem tocar nas exportações públicas."""
    wine=[r for r in national['records'] if r['uf']!='EX' and (r['cnae_principal']=='1112700' or '1112700' in r['cnaes_secundarios'])]
    with (root/'dados/receita_cnpj/municipios.csv').open(encoding='utf-8-sig',newline='') as stream:names=dict(csv.reader(stream,delimiter=';'))
    for r in wine:r['municipio']=names.get(r['municipio_receita']);r['papel_vinho']='principal' if r['cnae_principal']=='1112700' else 'secundario'
    cache={'gerado_em_utc':datetime.now(timezone.utc).isoformat(),'data_referencia_base':'2026-11',
        'cnae':'1112700','fontes':national['fontes'],'duplicatas_identicas':[], 'records':wine}
    (root/'artifacts/cnpj/wine_establishments.json').write_text(json.dumps(cache,ensure_ascii=False),encoding='utf-8')
    # Auditorias antigas do mesmo escopo são substituídas por versões atuais.
    from ..ingestion.sipeagro import run as old_crosswalk
    if not (root/'artifacts/geography/distritos_ibge_rs.json').exists():
        raise FileNotFoundError('Referência local de distritos RS ausente; não será feito download.')
    old_crosswalk(root)
    selected={c for c,p in consolidate(root,uf='RS')['perfis'].items() if p['categoria_vinho']}
    found={r['cnpj']:r for r in national['records'] if r['cnpj'] in selected}
    active={c for c,r in found.items() if r['situacao_codigo']=='02' and r['uf']=='RS'}
    haswine=lambda r:r['cnae_principal']=='1112700' or '1112700' in r['cnaes_secundarios']
    broad={'gerado_em_utc':datetime.now(timezone.utc).isoformat(),'resumo':{
        'sipeagro_pj_rs_categoria_vinho':len(selected),'localizados_receita':len(found),
        'nao_localizados_receita':len(selected-found.keys()),'duplicatas_identicas':0,
        'situacoes_receita':dict(Counter(r['situacao_codigo'] for r in found.values())),
        'ativos_rs':len(active),'ativos_rs_com_cnae_vinho':sum(haswine(found[c]) for c in active),
        'ativos_rs_sem_cnae_vinho':sum(not haswine(found[c]) for c in active),
        'ufs_receita':dict(Counter(r['uf'] for r in found.values()))},'por_cnpj':found,'cnpjs_nao_localizados':sorted(selected-found.keys())}
    (root/'artifacts/sipeagro/receita_categoria_vinho.json').write_text(json.dumps(broad,ensure_ascii=False),encoding='utf-8')
    # Agregados gerais antigos não são rotulados como atuais: ficam arquivados.
    archive=root/'artifacts/legados_anteriores_consolidacao';archive.mkdir(exist_ok=True)
    stale=['diagnostico.json','progress.json','ufs.json','municipios.json','cnae_principal.json','cnae_secundario.json','coortes_abertura.json','fabricacao_vinho.json']
    index_path=root/'artifacts/atualizacao_fontes.json'
    previous_index=json.loads(index_path.read_text(encoding='utf-8')) if index_path.exists() else {}
    archived=sorted(set(previous_index.get('agregados_gerais_antigos_arquivados',[]))|
        {p.relative_to(root).as_posix() for p in archive.iterdir() if p.is_file()})
    for name in stale:
        path=root/'artifacts/cnpj'/name
        if path.exists():
            target=archive/('cnpj_'+name)
            if target.exists():target=archive/('cnpj_'+digest(path)[:12]+'_'+name)
            path.replace(target);archived.append(target.relative_to(root).as_posix())
    for name in ['cruzamento-mapa.csv','rs-inspecao.json']:
        path=root/'artifacts/sipeagro'/name
        if path.exists():
            target=archive/('sipeagro_'+name)
            if target.exists():target=archive/('sipeagro_'+digest(path)[:12]+'_'+name)
            path.replace(target);archived.append(target.relative_to(root).as_posix())
    index={'referencia_atual':'2026-11','resultados_atuais':['artifacts/cnpj/nacional_levantamento.json','artifacts/sipeagro/consolidado-brasil.json','artifacts/sipeagro/consolidado.json'],
        'agregados_gerais_antigos_arquivados':sorted(set(archived)),
        'caches_historicos_nao_usados_pelo_pipeline_nacional':['artifacts/cnpj/wine_parts','artifacts/sipeagro/receita_lookup'],
        'exportacoes_site':'Preservadas, não representam automaticamente estas bases atualizadas.',
        'relatorios_antigos':['docs/cnpj-diagnostico.md','docs/sipeagro-cruzamento.md'],
        'relatorio_atual':'artifacts/processed/vinicolas_validacao.html'}
    (root/'artifacts/atualizacao_fontes.json').write_text(json.dumps(index,ensure_ascii=False,indent=2),encoding='utf-8')
    # Documentação histórica continua disponível, explicitamente marcada.
    for doc in ['cnpj-diagnostico.md','sipeagro-cruzamento.md']:
        path=root/'docs'/doc
        notice='> RELATÓRIO HISTÓRICO: os números abaixo se referem às fontes anteriores. A consolidação atual está em `artifacts/processed/vinicolas_validacao.html`; o dashboard não foi atualizado nesta etapa.\n\n'
        if path.exists():
            text=path.read_text(encoding='utf-8-sig')
            if not text.startswith('> RELATÓRIO HISTÓRICO:'):path.write_text(notice+text,encoding='utf-8')
