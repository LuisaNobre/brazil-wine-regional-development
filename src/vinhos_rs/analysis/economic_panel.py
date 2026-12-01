"""Caracterização cadastral municipal atual e integração ao PIB histórico."""
from datetime import datetime, timezone
import hashlib
from html import escape
import json
from pathlib import Path
import re
import shutil
import tempfile
import time

import duckdb

GROUPS={
    'vinho_e_uva':'Municípios com vinícolas e produtores de uva',
    'somente_vinho':'Municípios com vinícolas e sem produtores de uva identificados',
    'somente_uva':'Municípios com produtores de uva e sem vinícolas identificadas',
    'nenhuma_identificada':'Municípios sem nenhuma dessas atividades identificada',
}
INPUTS={
    'pib':'pib_municipios.parquet',
    'sipeagro':'vinicolas_sipeagro_cnpj.parquet',
    'cnpj':'estabelecimentos_cnaes_vinho_uva.parquet',
}

SIP_COUNTS={
    'n_estabelecimentos_sipeagro':('TRUE','Unidades SIPEAGRO incluídas na base: produtores ou Cantina.'),
    'n_produtores_vinho_sipeagro':('vinicola_definicao_principal','Produtores pela definição principal SIPEAGRO, PJ e registros PF, em qualquer situação da Receita.'),
    'n_produtores_vinho_pj_ativos':("vinicola_definicao_principal AND tipo_pessoa='PJ' AND situacao_cadastral_codigo='02'",'Produtores principais PJ com situação ativa na Receita.'),
    'n_produtores_vinho_pj_nao_ativos':("vinicola_definicao_principal AND tipo_pessoa='PJ' AND situacao_cadastral_codigo IS NOT NULL AND situacao_cadastral_codigo<>'02'",'Produtores principais PJ com situação conhecida diferente de ativa.'),
    'n_produtores_vinho_pj_sem_situacao':("vinicola_definicao_principal AND tipo_pessoa='PJ' AND situacao_cadastral_codigo IS NULL",'Produtores PJ sem situação conhecida; não são classificados automaticamente como não ativos.'),
    'n_produtores_vinho_registros_pf':("vinicola_definicao_principal AND tipo_pessoa='PF'",'Registros MAPA PF de produção de vinho; não equivale a pessoas físicas únicas.'),
    'n_cantinas_sipeagro':('cantina_vinho','Cantinas na categoria VINHO; pode haver sobreposição com produtores principais.'),
}
RF_ACTIVITIES={
    'fabricacao_vinho_cnae_principal':('fabricacao_vinho_principal','CNAE principal 1112700'),
    'fabricacao_vinho_cnae_secundario':('fabricacao_vinho_secundario','CNAE secundário 1112700, inclusive se também é principal'),
    'cultivo_uva_cnae_principal':('cultivo_uva_principal','CNAE principal 0132600'),
    'cultivo_uva_cnae_secundario':('cultivo_uva_secundario','CNAE secundário 0132600, inclusive se também é principal'),
    'fabricacao_vinho_cnpj':('(fabricacao_vinho_principal OR fabricacao_vinho_secundario)','CNAE 1112700 principal OU secundário, contando cada CNPJ uma vez'),
    'cultivo_uva_cnpj':('(cultivo_uva_principal OR cultivo_uva_secundario)','CNAE 0132600 principal OU secundário, contando cada CNPJ uma vez'),
}
STATUS={
    '':('TRUE','todas as situações'),
    '_ativos':("situacao_cadastral_codigo='02'",'situação ativa'),
    '_demais_situacoes':("situacao_cadastral_codigo IS NOT NULL AND situacao_cadastral_codigo<>'02'",'demais situações conhecidas'),
    '_sem_situacao':('situacao_cadastral_codigo IS NULL','situação desconhecida'),
}
IDENTITY=['codigo_ibge','nome_municipio','sigla_uf','nome_uf','codigo_uf','codigo_grande_regiao','nome_grande_regiao']
DATE_DESCRIPTIONS={
    'data_primeira_concessao_producao_vinho':'Menor concessão específica de produção de vinho entre produtores SIPEAGRO territorialmente identificados.',
    'ano_primeira_concessao_producao_vinho':'Ano da menor concessão específica de produção de vinho; não usa datas de importação ou somente Cantina.',
    'data_inicio_cadastral_fabricacao_vinho_mais_antiga':'Menor início cadastral entre CNPJs com 1112700 principal ou secundário, incluindo situações não ativas.',
    'ano_inicio_cadastral_fabricacao_vinho_mais_antigo':'Ano do início cadastral mais antigo dos CNPJs com 1112700, em qualquer situação.',
    'data_inicio_cadastral_fabricacao_vinho_ativos_mais_antiga':'Menor início cadastral entre CNPJs ativos com 1112700 principal ou secundário.',
    'ano_inicio_cadastral_fabricacao_vinho_ativos_mais_antigo':'Ano do início cadastral mais antigo entre os CNPJs ativos com 1112700.',
}


def digest(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def records(connection,sql,parameters=None):
    cursor=connection.execute(sql,parameters or [])
    names=[d[0] for d in cursor.description]
    return [dict(zip(names,row)) for row in cursor.fetchall()]


def same_rows(connection,left,right,columns=None):
    columns=','.join('"'+name+'"' for name in columns) if columns else '*'
    sql=f'SELECT count(*) FROM ((SELECT {columns} FROM {left} EXCEPT ALL SELECT {columns} FROM {right}) UNION ALL (SELECT {columns} FROM {right} EXCEPT ALL SELECT {columns} FROM {left}))'
    return connection.execute(sql).fetchone()[0]==0


def verify_inputs(connection,expected_rows=122466):
    for name,key in [('pib','codigo_ibge,ano'),('sipeagro','id_estabelecimento'),('cnpj','cnpj')]:
        duplicate=connection.execute(f'SELECT count(*) FROM (SELECT {key} FROM {name} GROUP BY {key} HAVING count(*)>1)').fetchone()[0]
        if duplicate:raise ValueError(f'Chave duplicada na entrada {name}: {key}')
    count=connection.execute('SELECT count(*) FROM pib').fetchone()[0]
    if expected_rows is not None and count!=expected_rows:raise ValueError(f'PIB: esperadas {expected_rows} linhas, encontradas {count}.')
    invalid=connection.execute("SELECT count(*) FROM pib WHERE codigo_ibge IS NULL OR NOT regexp_full_match(codigo_ibge,'[0-9]{7}') OR ano IS NULL").fetchone()[0]
    if invalid:raise ValueError('Código IBGE ou ano inválido no painel PIB.')
    if connection.execute("SELECT count(*) FROM sipeagro WHERE id_estabelecimento IS NULL OR tipo_pessoa NOT IN ('PJ','PF') OR tipo_pessoa IS NULL").fetchone()[0]:
        raise ValueError('Identificação PJ/PF inconsistente no SIPEAGRO.')
    if connection.execute("SELECT count(*) FROM cnpj WHERE cnpj IS NULL OR NOT regexp_full_match(cnpj,'[0-9]{14}')").fetchone()[0]:
        raise ValueError('CNPJ incompleto na entrada Receita.')
    references={}
    for table,column in [('sipeagro','referencia_sipeagro'),('cnpj','referencia_receita')]:
        values=connection.execute(f'SELECT DISTINCT {column} FROM {table}').fetchall()
        if len(values)!=1 or not values[0][0] or not re.fullmatch(r'\d{4}-\d{2}',values[0][0]):
            raise ValueError(f'Referência cadastral ausente ou misturada em {table}.')
        references[table]=values[0][0]
    if references['sipeagro'][:4]!=references['cnpj'][:4]:raise ValueError('As extrações cadastrais têm anos de referência distintos.')
    return references


def group_expression(wine,grape):
    return f"CASE WHEN {wine} AND {grape} THEN 'vinho_e_uva' WHEN {wine} THEN 'somente_vinho' WHEN {grape} THEN 'somente_uva' ELSE 'nenhuma_identificada' END"


def build(connection,references):
    # Uma linha por estabelecimento válido, sem UNNEST de atividades/CNAEs.
    valid="codigo_ibge IS NOT NULL AND regexp_full_match(codigo_ibge,'[0-9]{7}')"
    connection.execute(f'CREATE OR REPLACE TEMP VIEW sip_valido AS SELECT * FROM sipeagro WHERE {valid} AND NOT coalesce(territorio_divergente,false) AND NOT coalesce(territorio_ambiguo,false)')
    connection.execute(f"CREATE OR REPLACE TEMP VIEW rf_valido AS SELECT * FROM cnpj WHERE {valid} AND coalesce(uf_receita,'')<>'EX'")
    connection.execute('''CREATE OR REPLACE TEMP TABLE municipios_pib AS
        SELECT codigo_ibge,nome_municipio,sigla_uf,nome_uf,codigo_uf,codigo_grande_regiao,nome_grande_regiao
        FROM pib QUALIFY row_number() OVER (PARTITION BY codigo_ibge ORDER BY ano DESC)=1''')
    connection.execute('''CREATE OR REPLACE TEMP TABLE unidades_uf AS
        SELECT DISTINCT sigla_uf,nome_uf,codigo_uf,codigo_grande_regiao,nome_grande_regiao FROM municipios_pib''')
    # Municípios válidos fora do PIB ficam na caracterização, sem inventar linhas históricas.
    connection.execute('''CREATE OR REPLACE TEMP TABLE municipios AS
        SELECT codigo_ibge,nome_municipio,sigla_uf,nome_uf,codigo_uf,codigo_grande_regiao,nome_grande_regiao,municipio_presente_pib
        FROM (
          SELECT *,true AS municipio_presente_pib,0 AS prioridade FROM municipios_pib
          UNION ALL
          SELECT s.codigo_ibge,s.municipio_ibge,u.sigla_uf,u.nome_uf,u.codigo_uf,u.codigo_grande_regiao,u.nome_grande_regiao,false,1
          FROM sip_valido s JOIN unidades_uf u ON substr(s.codigo_ibge,1,2)=lpad(u.codigo_uf::VARCHAR,2,'0')
          UNION ALL
          SELECT r.codigo_ibge,r.municipio_ibge,u.sigla_uf,u.nome_uf,u.codigo_uf,u.codigo_grande_regiao,u.nome_grande_regiao,false,2
          FROM rf_valido r JOIN unidades_uf u ON substr(r.codigo_ibge,1,2)=lpad(u.codigo_uf::VARCHAR,2,'0')
        ) QUALIFY row_number() OVER (PARTITION BY codigo_ibge ORDER BY prioridade)=1''')
    columns={}
    sip_select=[]
    for name,(condition,description) in SIP_COUNTS.items():
        sip_select.append(f'count(DISTINCT id_estabelecimento) FILTER (WHERE {condition}) AS {name}')
        columns[name]={'descricao':description,'fonte':'SIPEAGRO/MAPA enriquecido com Receita','unidade':'estabelecimentos PJ ou registros MAPA PF'}
    sip_select.append('min(primeira_data_concessao_producao_vinho) FILTER (WHERE vinicola_definicao_principal) AS data_primeira_concessao_producao_vinho')
    connection.execute('CREATE OR REPLACE TEMP TABLE agregado_sip AS SELECT codigo_ibge,'+','.join(sip_select)+' FROM sip_valido GROUP BY codigo_ibge')
    rf_select=[]
    for activity,(condition,description) in RF_ACTIVITIES.items():
        for suffix,(status,status_description) in STATUS.items():
            name='n_'+activity+suffix
            rf_select.append(f'count(DISTINCT cnpj) FILTER (WHERE ({condition}) AND ({status})) AS {name}')
            columns[name]={'descricao':description+'; '+status_description+'.','fonte':'Receita Federal','unidade':'CNPJs completos distintos'}
    for activity,condition in [('fabricacao_vinho','fabricacao_vinho_secundario AND NOT fabricacao_vinho_principal'),('cultivo_uva','cultivo_uva_secundario AND NOT cultivo_uva_principal')]:
        name='n_'+activity+'_cnae_secundario_apenas'
        rf_select.append(f'count(DISTINCT cnpj) FILTER (WHERE {condition}) AS {name}')
        columns[name]={'descricao':'CNAE secundário sem o mesmo CNAE principal; permite partição sem sobreposição. Todas as situações.','fonte':'Receita Federal','unidade':'CNPJs completos distintos'}
    rf_select.extend([
        'count(DISTINCT cnpj) AS n_estabelecimentos_cnpj_distintos',
        "count(DISTINCT cnpj) FILTER (WHERE situacao_cadastral_codigo='02') AS n_estabelecimentos_cnpj_distintos_ativos",
        'min(data_inicio_atividade) FILTER (WHERE fabricacao_vinho_principal OR fabricacao_vinho_secundario) AS data_inicio_cadastral_fabricacao_vinho_mais_antiga',
        "min(data_inicio_atividade) FILTER (WHERE (fabricacao_vinho_principal OR fabricacao_vinho_secundario) AND situacao_cadastral_codigo='02') AS data_inicio_cadastral_fabricacao_vinho_ativos_mais_antiga",
    ])
    for name in ['n_estabelecimentos_cnpj_distintos','n_estabelecimentos_cnpj_distintos_ativos']:
        columns[name]={'descricao':'União dos CNAEs de vinho e uva, contando cada CNPJ uma vez'+(' entre ativos.' if name.endswith('_ativos') else ' em todas as situações.'),'fonte':'Receita Federal','unidade':'CNPJs completos distintos'}
    connection.execute('CREATE OR REPLACE TEMP TABLE agregado_rf AS SELECT codigo_ibge,'+','.join(rf_select)+' FROM rf_valido GROUP BY codigo_ibge')
    connection.execute('''CREATE OR REPLACE TEMP TABLE agregado_uniao AS
        SELECT codigo_ibge,count(*) AS n_estabelecimentos_identificados_distintos,
               count(*) FILTER (WHERE fontes=2) AS n_estabelecimentos_presentes_ambas_fontes
        FROM (
          SELECT codigo_ibge,id,count(DISTINCT fonte) AS fontes FROM (
            SELECT codigo_ibge,id_estabelecimento AS id,'sipeagro' AS fonte FROM sip_valido
            UNION ALL SELECT codigo_ibge,'PJ:'||cnpj,'receita' FROM rf_valido
          ) GROUP BY codigo_ibge,id
        ) GROUP BY codigo_ibge''')
    for name,description in [
        ('n_estabelecimentos_identificados_distintos','União SIPEAGRO e Receita por PJ:CNPJ ou PF:registro MAPA, sem somar o mesmo estabelecimento duas vezes.'),
        ('n_estabelecimentos_presentes_ambas_fontes','PJ identificadas nas duas bases processadas e atribuídas ao mesmo município.')]:
        columns[name]={'descricao':description,'fonte':'SIPEAGRO/MAPA e Receita Federal','unidade':'identificadores distintos; CNPJ/PJ ou registro/PF'}
    select=[]
    for name in columns:
        table='s' if name in SIP_COUNTS else 'u' if name.startswith('n_estabelecimentos_identificados') or name.startswith('n_estabelecimentos_presentes') else 'r'
        select.append(f'coalesce({table}.{name},0)::BIGINT AS {name}')
    dates=['s.data_primeira_concessao_producao_vinho',
        'r.data_inicio_cadastral_fabricacao_vinho_mais_antiga','r.data_inicio_cadastral_fabricacao_vinho_ativos_mais_antiga']
    connection.execute('CREATE OR REPLACE TEMP TABLE caracterizacao_contagens AS SELECT m.*,'+','.join(select+dates)+
        ' FROM municipios m LEFT JOIN agregado_sip s USING(codigo_ibge) LEFT JOIN agregado_rf r USING(codigo_ibge) LEFT JOIN agregado_uniao u USING(codigo_ibge)')
    binaries={
        'tem_produtores_vinho_sipeagro':'n_produtores_vinho_sipeagro',
        'tem_cantinas_sipeagro':'n_cantinas_sipeagro',
    }
    for activity in RF_ACTIVITIES:
        binaries['tem_'+activity]='n_'+activity
        binaries['tem_'+activity+'_ativos']='n_'+activity+'_ativos'
    derived=[f'({count}>0) AS {name}' for name,count in binaries.items()]
    for name,count in binaries.items():
        columns[name]={'descricao':f'Presença identificada: {count}>0.','fonte':columns[count]['fonte'],'unidade':'booleano'}
    for date,year in [
        ('data_primeira_concessao_producao_vinho','ano_primeira_concessao_producao_vinho'),
        ('data_inicio_cadastral_fabricacao_vinho_mais_antiga','ano_inicio_cadastral_fabricacao_vinho_mais_antigo'),
        ('data_inicio_cadastral_fabricacao_vinho_ativos_mais_antiga','ano_inicio_cadastral_fabricacao_vinho_ativos_mais_antigo')]:
        derived.append(f'year({date})::INTEGER AS {year}')
    for name,description in DATE_DESCRIPTIONS.items():
        columns[name]={'descricao':description,'fonte':'SIPEAGRO/MAPA' if 'concessao' in name else 'Receita Federal','unidade':'ano civil' if name.startswith('ano_') else 'data civil'}
    wine='n_produtores_vinho_sipeagro>0';grape='n_cultivo_uva_cnpj_ativos>0'
    group_specs={
        'grupo_vitivinicola':(wine,grape,'Produção principal SIPEAGRO (PJ/PF, todas as situações da Receita) e cultivo de uva ativo no CNPJ.'),
        'grupo_cnae_fabricacao_vinho_ativos':('n_fabricacao_vinho_cnpj_ativos>0',grape,'CNAE de vinho principal OU secundário ativo e cultivo de uva ativo.'),
        'grupo_cnae_fabricacao_vinho_todas_situacoes':('n_fabricacao_vinho_cnpj>0',grape,'CNAE de vinho principal OU secundário em todas as situações e cultivo de uva ativo.'),
        'grupo_cnae_fabricacao_vinho_principal_ativos':('n_fabricacao_vinho_cnae_principal_ativos>0',grape,'Somente CNAE principal de vinho ativo e cultivo de uva principal OU secundário ativo.'),
    }
    for name,(w,g,description) in group_specs.items():
        derived.append(group_expression(w,g)+' AS '+name)
        columns[name]={'descricao':description,'fonte':'SIPEAGRO/MAPA e/ou Receita Federal','unidade':'grupo municipal mutuamente exclusivo','categorias':GROUPS}
    derived.extend([
        f"'{references['sipeagro']}'::VARCHAR AS referencia_sipeagro",
        f"'{references['cnpj']}'::VARCHAR AS referencia_cnpj",
        f"{int(references['sipeagro'][:4])}::INTEGER AS ano_referencia_caracterizacao",
        'false AS caracterizacao_historica_observada',
    ])
    columns.update({
        'referencia_sipeagro':{'descricao':'Mês da extração SIPEAGRO utilizada; não é ano de observação do PIB.','fonte':'Metadados SIPEAGRO','unidade':'AAAA-MM'},
        'referencia_cnpj':{'descricao':'Mês da extração Receita utilizada; não é ano de observação do PIB.','fonte':'Metadados Receita','unidade':'AAAA-MM'},
        'ano_referencia_caracterizacao':{'descricao':'Ano do retrato cadastral municipal; repetido de forma estática no painel histórico.','fonte':'Metadados cadastrais','unidade':'ano civil'},
        'caracterizacao_historica_observada':{'descricao':'Sempre falso: as características cadastrais não foram observadas em cada ano do PIB.','fonte':'Convenção metodológica','unidade':'booleano'},
    })
    connection.execute('CREATE OR REPLACE TEMP TABLE caracterizacao AS SELECT *,'+','.join(derived)+' FROM caracterizacao_contagens')
    extras=[d[0] for d in connection.execute('DESCRIBE caracterizacao').fetchall() if d[0] not in IDENTITY]
    connection.execute('CREATE OR REPLACE TEMP TABLE painel AS SELECT p.*,'+','.join('c.'+name for name in extras)+' FROM pib p LEFT JOIN caracterizacao c USING(codigo_ibge)')
    return columns,binaries,group_specs


def validate(connection,columns,binaries,groups):
    n_pib=connection.execute('SELECT count(*) FROM pib').fetchone()[0]
    n_panel=connection.execute('SELECT count(*) FROM painel').fetchone()[0]
    if n_pib!=n_panel:raise ValueError('A integração multiplicou ou eliminou observações do PIB.')
    duplicates=connection.execute('SELECT count(*) FROM (SELECT codigo_ibge,ano FROM painel GROUP BY ALL HAVING count(*)>1)').fetchone()[0]
    if duplicates:raise ValueError('Duplicata município/ano no painel.')
    if connection.execute('SELECT count(*)-count(DISTINCT codigo_ibge) FROM caracterizacao').fetchone()[0]:raise ValueError('Municípios duplicados na caracterização.')
    pib_columns=[d[0] for d in connection.execute('DESCRIBE pib').fetchall()]
    if not same_rows(connection,'pib','painel',pib_columns):raise ValueError('Valores originais do PIB alterados.')
    in_types=connection.execute('DESCRIBE pib').fetchall()
    out_types=connection.execute('DESCRIBE SELECT '+','.join(pib_columns)+' FROM painel').fetchall()
    if [(x[0],x[1]) for x in in_types]!=[(x[0],x[1]) for x in out_types]:raise ValueError('Tipos das variáveis do PIB alterados.')
    if connection.execute('SELECT count(*) FROM painel WHERE ano_referencia_caracterizacao IS NULL OR caracterizacao_historica_observada IS DISTINCT FROM false').fetchone()[0]:raise ValueError('Referência da caracterização ausente ou rotulada como histórica.')
    for name in columns:
        if name.startswith('n_'):
            if connection.execute(f'SELECT count(*) FROM caracterizacao WHERE {name} IS NULL OR {name}<0').fetchone()[0]:raise ValueError(f'Contagem inválida: {name}')
    for name,count in binaries.items():
        if connection.execute(f'SELECT count(*) FROM caracterizacao WHERE {name} IS DISTINCT FROM ({count}>0)').fetchone()[0]:raise ValueError('Indicador binário inconsistente.')
    for name in groups:
        counts=connection.execute(f'SELECT {name},count(*) FROM caracterizacao GROUP BY {name}').fetchall()
        if any(key not in GROUPS for key,_ in counts) or sum(v for _,v in counts)!=connection.execute('SELECT count(*) FROM caracterizacao').fetchone()[0]:raise ValueError('Classificação não exaustiva.')
    expected_sip=connection.execute('SELECT count(*) FROM sip_valido').fetchone()[0]
    expected_rf=connection.execute('SELECT count(*) FROM rf_valido').fetchone()[0]
    if connection.execute('SELECT sum(n_estabelecimentos_sipeagro) FROM caracterizacao').fetchone()[0]!=expected_sip:raise ValueError('Estabelecimentos SIPEAGRO perdidos na agregação.')
    if connection.execute('SELECT sum(n_estabelecimentos_cnpj_distintos) FROM caracterizacao').fetchone()[0]!=expected_rf:raise ValueError('Estabelecimentos Receita perdidos na agregação.')
    if connection.execute('''SELECT count(*) FROM caracterizacao WHERE
      n_produtores_vinho_sipeagro<>n_produtores_vinho_pj_ativos+n_produtores_vinho_pj_nao_ativos+n_produtores_vinho_pj_sem_situacao+n_produtores_vinho_registros_pf''').fetchone()[0]:raise ValueError('Partição PJ/PF/situação inconsistente.')
    for activity in RF_ACTIVITIES:
        if connection.execute(f'SELECT count(*) FROM caracterizacao WHERE n_{activity}<>n_{activity}_ativos+n_{activity}_demais_situacoes+n_{activity}_sem_situacao').fetchone()[0]:raise ValueError('Partição de situação cadastral inconsistente.')
    for activity in ['fabricacao_vinho','cultivo_uva']:
        if connection.execute(f'SELECT count(*) FROM caracterizacao WHERE n_{activity}_cnpj<>n_{activity}_cnae_principal+n_{activity}_cnae_secundario_apenas').fetchone()[0]:raise ValueError('União principal/secundário com dupla contagem.')
    if connection.execute('SELECT count(*) FROM caracterizacao WHERE n_produtores_vinho_sipeagro=0 AND (data_primeira_concessao_producao_vinho IS NOT NULL OR ano_primeira_concessao_producao_vinho IS NOT NULL)').fetchone()[0]:raise ValueError('Concessão de outra atividade entrou na produção de vinho.')
    for count,date,year in [
        ('n_fabricacao_vinho_cnpj','data_inicio_cadastral_fabricacao_vinho_mais_antiga','ano_inicio_cadastral_fabricacao_vinho_mais_antigo'),
        ('n_fabricacao_vinho_cnpj_ativos','data_inicio_cadastral_fabricacao_vinho_ativos_mais_antiga','ano_inicio_cadastral_fabricacao_vinho_ativos_mais_antigo')]:
        if connection.execute(f'SELECT count(*) FROM caracterizacao WHERE {count}=0 AND ({date} IS NOT NULL OR {year} IS NOT NULL)').fetchone()[0]:
            raise ValueError('Data cadastral atribuída a município sem a atividade correspondente.')
    extra=[d[0] for d in connection.execute('DESCRIBE caracterizacao').fetchall() if d[0] not in IDENTITY]
    if connection.execute('SELECT count(*) FROM (SELECT codigo_ibge FROM painel GROUP BY codigo_ibge HAVING count(DISTINCT hash('+','.join(extra)+'))<>1)').fetchone()[0]:raise ValueError('Características atuais variam indevidamente por ano histórico.')
    return {'linhas_pib_entrada':n_pib,'linhas_painel_saida':n_panel,'municipio_ano_duplicados':duplicates,
        'municipios_caracterizacao':connection.execute('SELECT count(*) FROM caracterizacao').fetchone()[0],
        'colunas_originais_pib_preservadas':pib_columns,'tipos_e_valores_pib_preservados':True,
        'classificacoes_exclusivas_e_exaustivas':True,'contagens_reconciliadas_com_entradas':True,
        'retrato_cadastral_constante_por_municipio':True,'ausencias_datas_preservadas':True,
        'distincao_principal_secundario_validada':True,'parciais_situacao_validadas':True}


def source_exclusions(connection):
    results={}
    for table,view,key in [('sipeagro','sip_valido','id_estabelecimento'),('cnpj','rf_valido','cnpj')]:
        total=connection.execute(f'SELECT count(*) FROM {table}').fetchone()[0]
        included=connection.execute(f'SELECT count(*) FROM {view}').fetchone()[0]
        results[table]={'entrada':total,'agregados':included,'excluidos':total-included,
            'codigo_valido_fora_pib':connection.execute(f'SELECT count(*) FROM {view} WHERE codigo_ibge NOT IN (SELECT codigo_ibge FROM municipios_pib)').fetchone()[0]}
    results['sipeagro']['motivos']=records(connection,'''SELECT territorio_status,tipo_pessoa,count(*) AS estabelecimentos
        FROM sipeagro WHERE id_estabelecimento NOT IN (SELECT id_estabelecimento FROM sip_valido) GROUP BY ALL ORDER BY ALL''')
    results['sipeagro']['produtores_principais_excluidos']=connection.execute('SELECT count(*) FROM sipeagro WHERE vinicola_definicao_principal AND id_estabelecimento NOT IN (SELECT id_estabelecimento FROM sip_valido)').fetchone()[0]
    results['cnpj']['motivos']=records(connection,'''SELECT CASE WHEN uf_receita='EX' THEN 'estabelecimento_no_exterior'
        WHEN codigo_ibge IS NULL THEN 'codigo_ibge_nao_resolvido' ELSE 'codigo_ibge_invalido' END AS motivo,count(*) AS estabelecimentos
        FROM cnpj WHERE cnpj NOT IN (SELECT cnpj FROM rf_valido) GROUP BY ALL ORDER BY ALL''')
    return results


def make_report(connection,validations,references):
    by_group=records(connection,'SELECT grupo_vitivinicola AS grupo,count(*) AS municipios FROM caracterizacao GROUP BY ALL ORDER BY ALL')
    by_uf=records(connection,'''SELECT sigla_uf AS uf,
        count(*) FILTER (WHERE grupo_vitivinicola='vinho_e_uva') AS vinho_e_uva,
        count(*) FILTER (WHERE grupo_vitivinicola='somente_vinho') AS somente_vinho,
        count(*) FILTER (WHERE grupo_vitivinicola='somente_uva') AS somente_uva,
        count(*) FILTER (WHERE grupo_vitivinicola='nenhuma_identificada') AS nenhuma_identificada,
        count(*) AS total_municipios,count(*) FILTER (WHERE tem_produtores_vinho_sipeagro) AS com_vinicolas_sipeagro,
        count(*) FILTER (WHERE tem_fabricacao_vinho_cnpj_ativos) AS com_fabricacao_vinho_cnpj_ativa
        FROM caracterizacao GROUP BY ALL ORDER BY uf''')
    comparison={}
    for suffix,column in [('cnpj_ativos','tem_fabricacao_vinho_cnpj_ativos'),('cnpj_todas_situacoes','tem_fabricacao_vinho_cnpj'),('cnpj_principal_ativos','tem_fabricacao_vinho_cnae_principal_ativos')]:
        comparison[suffix]=records(connection,f'''SELECT tem_produtores_vinho_sipeagro AS sipeagro,{column} AS receita,
            count(*) AS municipios FROM caracterizacao GROUP BY ALL ORDER BY ALL''')
    years={}
    for column in ['ano_primeira_concessao_producao_vinho','ano_inicio_cadastral_fabricacao_vinho_mais_antigo','ano_inicio_cadastral_fabricacao_vinho_ativos_mais_antigo']:
        years[column]=records(connection,f'SELECT {column} AS ano,count(*) AS municipios FROM caracterizacao WHERE {column} IS NOT NULL GROUP BY ALL ORDER BY ano')
    before=[]
    for cutoff in [2002,2010,2020]:
        before.append({'antes_de':cutoff,**records(connection,f'''SELECT
            count(*) FILTER (WHERE ano_primeira_concessao_producao_vinho<{cutoff}) AS concessao_producao_vinho,
            count(*) FILTER (WHERE ano_inicio_cadastral_fabricacao_vinho_mais_antigo<{cutoff}) AS inicio_cadastral_vinho_todas_situacoes,
            count(*) FILTER (WHERE ano_inicio_cadastral_fabricacao_vinho_ativos_mais_antigo<{cutoff}) AS inicio_cadastral_vinho_ativos
            FROM caracterizacao''')[0]})
    counts=[d[0] for d in connection.execute('DESCRIBE caracterizacao').fetchall() if d[0].startswith('n_')]
    totals=records(connection,'SELECT '+','.join(f'sum({name})::BIGINT AS {name}' for name in counts)+' FROM caracterizacao')[0]
    return {'gerado_em_utc':datetime.now(timezone.utc).isoformat(),'referencias_cadastrais':references,
        'classificacao_principal':GROUPS,'municipios_por_grupo':by_group,'municipios_por_uf_e_grupo':by_uf,
        'municipios_com_vinicolas_rs_mg_sp':[r for r in by_uf if r['uf'] in {'RS','MG','SP'}],
        'classificacoes_alternativas':{column:records(connection,f'SELECT {column} AS grupo,count(*) AS municipios FROM caracterizacao GROUP BY ALL ORDER BY ALL') for column in ['grupo_cnae_fabricacao_vinho_ativos','grupo_cnae_fabricacao_vinho_todas_situacoes','grupo_cnae_fabricacao_vinho_principal_ativos']},
        'comparacao_identificacao_municipal':comparison,'distribuicoes_anos':years,
        'municipios_com_registros_anteriores':before,'estabelecimentos_territorio':source_exclusions(connection),
        'totais_contagens_municipais':totals,'validacoes':validations,
        'limites':[
            'Características de 2026 repetidas por código no painel 2002–2023: não são exposições observadas anualmente.',
            'Presença de vinícolas principal usa SIPEAGRO PJ/PF sem excluir PJ não ativas. Uva na classificação exige CNPJ ativo (02).',
            'Zero significa nenhuma unidade identificada com território elegível nesta extração, não inexistência real da atividade.',
            'Estabelecimentos sem código territorial confiável não são distribuídos artificialmente entre municípios.',
            'Datas de concessão e de início cadastral são administrativas, não comprovação de início efetivo de produção.',
            'A data de início cadastral do CNPJ não informa quando o CNAE de fabricação de vinho foi incluído.',
            'Indicadores de principal e secundário podem se sobrepor; totais de atividade usam CNPJ distinto na união.',
            'Os totais SIPEAGRO e Receita não devem ser somados; a união de identificadores remove sobreposição entre fontes.',
            'Nenhuma taxa de crescimento, deflacionamento, efeito causal ou reconstrução de estoque histórico foi calculado.',
        ]}


def dictionary(connection,table,metadata,root):
    original_path=root/'artifacts/processed/pib_municipios_dicionario.json'
    original={}
    if original_path.exists():
        original={v['nome_padronizado']:v for v in json.loads(original_path.read_text(encoding='utf-8'))['variaveis']}
    variables=[]
    for name,kind,*_ in connection.execute('DESCRIBE '+table).fetchall():
        if name in metadata:
            entry={**metadata[name],'referencia_temporal':'Retrato cadastral da extração indicada em ano_referencia_caracterizacao; não observado em cada ano histórico.'}
            if name in DATE_DESCRIPTIONS:entry['referencia_temporal']='Data administrativa mais antiga observada nos cadastros atuais; não é estoque histórico.'
        elif name in original:
            entry={'descricao':original[name]['descricao'],'unidade':original[name]['unidade_saida'],
                'fonte':'IBGE — PIB dos Municípios','referencia_temporal':'Ano da linha do PIB' if table=='painel' else 'Identificação territorial da última linha disponível no PIB'}
        else:
            entry={'descricao':'Município existe no painel PIB de entrada.' if name=='municipio_presente_pib' else name.replace('_',' '),
                'unidade':'booleano' if kind=='BOOLEAN' else 'identificador ou nome','fonte':'Bases processadas locais','referencia_temporal':'Identificação territorial'}
        entry.update(nome=name,tipo_parquet=kind,
            ausencia='NULL preservado para datas e variáveis do PIB; contagens sem registros elegíveis recebem zero.')
        variables.append(entry)
    return {'base':table,'chave':['codigo_ibge','ano'] if table=='painel' else ['codigo_ibge'],
        'variaveis':variables,'grupos':GROUPS,
        'observacao_temporal':'O ano do PIB e o ano da caracterização cadastral são distintos. Não interpretar as contagens como série histórica.'}


def html_table(rows):
    if not rows:return '<p>Sem ocorrências.</p>'
    names=list(rows[0])
    return '<div class="scroll"><table><thead><tr>'+''.join('<th>'+escape(str(n))+'</th>' for n in names)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+escape(str(row.get(n)))+'</td>' for n in names)+'</tr>' for row in rows)+'</tbody></table></div>'


def html_report(report):
    body=['<!doctype html><html lang="pt-BR"><meta charset="utf-8"><title>Painel econômico municipal — validação</title><style>body{font:16px/1.6 system-ui;max-width:1400px;margin:2rem auto;padding:1rem;color:#24372e}h1,h2{color:#722b49}.scroll{overflow:auto;max-height:650px}table{border-collapse:collapse;font-size:14px}td,th{border:1px solid #d6dcd5;padding:8px;text-align:left}th{background:#eef1eb}pre{white-space:pre-wrap}.note{padding:1rem;background:#faf3f6;border-left:4px solid #722b49}</style><h1>Caracterização vitivinícola municipal e painel econômico</h1><p class="note">As contagens e classificações são retrato de 2026, repetido em cada linha histórica apenas por vínculo territorial. Elas não informam se a atividade existia no ano do PIB. Datas administrativas foram mantidas separadas. Zero significa não identificado na extração e não comprova inexistência.</p>']
    for title,key in [('Municípios por grupo','municipios_por_grupo'),('Municípios por UF e grupo','municipios_por_uf_e_grupo'),('Vinícolas em RS, MG e SP','municipios_com_vinicolas_rs_mg_sp'),('Municípios com registros anteriores — limites estritos e cumulativos','municipios_com_registros_anteriores')]:
        body.append('<h2>'+title+'</h2>'+html_table(report[key]))
    for title,key in [('Comparação SIPEAGRO e CNAEs','comparacao_identificacao_municipal'),('Classificações alternativas','classificacoes_alternativas'),('Distribuição dos anos municipais','distribuicoes_anos')]:
        body.append('<h2>'+title+'</h2>')
        for name,rows in report[key].items():body.append('<h3>'+escape(name)+'</h3>'+html_table(rows))
    for title,key in [('Estabelecimentos elegíveis e excluídos da agregação','estabelecimentos_territorio'),('Totais e controle de sobreposição','totais_contagens_municipais'),('Validações técnicas','validacoes'),('Fontes e integridade','fontes'),('Produtos','produtos'),('Limites de interpretação','limites')]:
        body.append('<h2>'+title+'</h2><pre>'+escape(json.dumps(report[key],ensure_ascii=False,indent=2,default=str))+'</pre>')
    body.append('</html>');return ''.join(body)


def replace_file(source,target):
    for attempt in range(6):
        try:source.replace(target);return
        except PermissionError:
            if attempt==5:raise
            time.sleep(.25*(attempt+1))


def run(root,expected_rows=122466):
    config=json.loads((root/'config/analysis.json').read_text(encoding='utf-8-sig'))
    relative_output=Path(config['outputs']['processed'])
    if relative_output.is_absolute() or not (root/relative_output).resolve().is_relative_to(root.resolve()):raise ValueError('Saída deve ser relativa e interna ao projeto.')
    output=root/relative_output;output.mkdir(parents=True,exist_ok=True)
    paths={name:output/filename for name,filename in INPUTS.items()}
    hashes={name:digest(path) for name,path in paths.items()}
    public={path:digest(path) for path in (root/'site').rglob('*') if path.is_file()}
    connection=duckdb.connect()
    try:
        for name,path in paths.items():connection.read_parquet(str(path)).create_view(name)
        references=verify_inputs(connection,expected_rows)
        columns,binaries,groups=build(connection,references)
        validations=validate(connection,columns,binaries,groups)
        report=make_report(connection,validations,references)
        report['fontes']={name:{'arquivo':path.relative_to(root).as_posix(),'sha256':hashes[name]} for name,path in paths.items()}
        with tempfile.TemporaryDirectory(prefix='painel_economico_') as temporary:
            temporary=Path(temporary);products=[]
            for table,filename,key in [('caracterizacao','caracterizacao_vitivinicola_municipal','codigo_ibge'),('painel','painel_economico_municipal','codigo_ibge,ano')]:
                target=temporary/(filename+'.parquet')
                connection.execute(f'COPY (SELECT * FROM {table} ORDER BY {key}) TO ? (FORMAT PARQUET,COMPRESSION ZSTD)',[str(target)])
                connection.read_parquet(str(target)).create_view('reaberto')
                if not same_rows(connection,table,'reaberto'):raise ValueError(f'Parquet alterou valores: {filename}')
                n=connection.execute('SELECT count(*) FROM reaberto').fetchone()[0]
                connection.execute('DROP VIEW reaberto')
                schema=dictionary(connection,table,columns,root)
                (temporary/(filename+'_dicionario.json')).write_text(json.dumps(schema,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
                products.append({'arquivo':(relative_output/(filename+'.parquet')).as_posix(),'linhas':n,
                    'colunas':len(schema['variaveis']),'chave':key,'sha256':digest(target),'reaberto_e_conferido':True})
            report['produtos']=products
            source_ok=all(digest(path)==hashes[name] for name,path in paths.items())
            public_ok=all(digest(path)==value for path,value in public.items())
            if not source_ok or not public_ok:raise ValueError('Entrada ou dashboard mudou durante o processamento.')
            report['validacoes'].update(entradas_preservadas_por_sha256=source_ok,dashboard_preservado_por_sha256=public_ok,parquets_reabertos_e_conferidos=True)
            (temporary/'painel_economico_validacao.json').write_text(json.dumps(report,ensure_ascii=False,indent=2,default=str)+'\n',encoding='utf-8')
            (temporary/'painel_economico_validacao.html').write_text(html_report(report),encoding='utf-8')
            for path in temporary.iterdir():
                partial=output/(path.name+'.partial');shutil.copy2(path,partial);replace_file(partial,output/path.name)
        print(f'Concluído: {validations["municipios_caracterizacao"]:,} municípios; {validations["linhas_painel_saida"]:,} linhas no painel.',flush=True)
        print(json.dumps({'grupos':report['municipios_por_grupo'],'vinicolas_rs_mg_sp':report['municipios_com_vinicolas_rs_mg_sp'],'exclusoes':report['estabelecimentos_territorio'],'registros_anteriores':report['municipios_com_registros_anteriores']},ensure_ascii=False,indent=2),flush=True)
        return report
    finally:connection.close()
