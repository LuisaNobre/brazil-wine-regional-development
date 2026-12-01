"""Análise nominal retrospectiva, municipal e não ponderada (cadastros de 2026)."""
from datetime import datetime, timezone
import hashlib
from html import escape
import json
from pathlib import Path
import shutil
import time

import duckdb

GEOGRAPHIES={'BR':'Brasil','RS':'Rio Grande do Sul','MG':'Minas Gerais','SP':'São Paulo'}
INDICATORS={
    'pib':'PIB','pib_per_capita':'PIB per capita',
    'vab_agropecuaria':'Agropecuária','vab_industria':'Indústria',
    'vab_servicos_exceto_administracao_publica':'Serviços, exceto administração pública',
    'vab_administracao_publica':'Administração pública',
}
SECTORS=list(INDICATORS)[2:]
GROUPS={
    'A':[('com_vinho','Com produtores de vinho'),('sem_vinho','Sem produtores de vinho')],
    'B':[('vinho_e_uva','Vinícolas e uva'),('somente_vinho','Somente vinícolas'),('somente_uva','Somente uva'),('nenhuma_identificada','Nenhuma identificada')],
    'C':[('nenhum','Nenhum'),('um','1'),('dois_a_cinco','2 a 5'),('seis_a_dez','6 a 10'),('mais_de_dez','Mais de 10')],
}
COMPARISONS={'A':'Com e sem produtores','B':'Quatro grupos de atividade','C':'Intensidade da atividade vinícola'}
BASE_PERIODS=[(2002,2023),(2002,2010),(2010,2019),(2019,2023)]
SECTOR_PERIODS=[(2002,2021),(2002,2010),(2010,2019),(2019,2021)]
PERIODS={name:BASE_PERIODS if name in ['pib','pib_per_capita'] else SECTOR_PERIODS for name in INDICATORS}
KEYS=['geografia','comparacao','grupo','indicador','ano_inicial','ano_final','tipo_taxa']


def sha256(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def records(c,sql,params=None):
    cursor=c.execute(sql,params or []);names=[d[0] for d in cursor.description]
    return [dict(zip(names,row)) for row in cursor.fetchall()]


def check_source(c):
    n=c.execute('SELECT count(*) FROM painel').fetchone()[0]
    duplicate=c.execute('SELECT count(*) FROM (SELECT codigo_ibge,ano FROM painel GROUP BY ALL HAVING count(*)>1)').fetchone()[0]
    if duplicate:raise ValueError('Chaves município/ano duplicadas.')
    if c.execute("SELECT count(*) FROM painel WHERE codigo_ibge IS NULL OR NOT regexp_full_match(codigo_ibge,'[0-9]{7}')").fetchone()[0]:raise ValueError('Código IBGE inválido.')
    if c.execute('SELECT count(*) FROM painel WHERE ano_referencia_caracterizacao<>2026 OR ano_referencia_caracterizacao IS NULL OR caracterizacao_historica_observada IS DISTINCT FROM false').fetchone()[0]:raise ValueError('A análise exige caracterização estática explicitamente referida a 2026.')
    if c.execute('''SELECT count(*) FROM (SELECT codigo_ibge FROM painel GROUP BY codigo_ibge
       HAVING count(DISTINCT hash(n_produtores_vinho_sipeagro,tem_produtores_vinho_sipeagro,grupo_vitivinicola))<>1)''').fetchone()[0]:raise ValueError('Classificações variam entre os anos do PIB.')
    if c.execute('SELECT count(*) FROM painel WHERE tem_produtores_vinho_sipeagro IS DISTINCT FROM (n_produtores_vinho_sipeagro>0) OR n_produtores_vinho_sipeagro IS NULL OR n_produtores_vinho_sipeagro<0').fetchone()[0]:raise ValueError('Presença e intensidade de produtores inconsistentes.')
    return {'linhas_entrada':n,'municipios':c.execute('SELECT count(DISTINCT codigo_ibge) FROM painel').fetchone()[0],
        'anos':list(c.execute('SELECT min(ano),max(ano) FROM painel').fetchone()),'duplicatas':duplicate}


def build(c):
    # O cadastro estático é tomado da última linha por código; nunca usa o ano de concessão como filtro histórico.
    c.execute('''CREATE TEMP TABLE municipios AS SELECT codigo_ibge,nome_municipio,sigla_uf,n_produtores_vinho_sipeagro,
        CASE WHEN tem_produtores_vinho_sipeagro THEN 'com_vinho' ELSE 'sem_vinho' END AS grupo_a,
        grupo_vitivinicola AS grupo_b,
        CASE WHEN n_produtores_vinho_sipeagro=0 THEN 'nenhum' WHEN n_produtores_vinho_sipeagro=1 THEN 'um'
             WHEN n_produtores_vinho_sipeagro<=5 THEN 'dois_a_cinco' WHEN n_produtores_vinho_sipeagro<=10 THEN 'seis_a_dez' ELSE 'mais_de_dez' END AS grupo_c
        FROM painel QUALIFY row_number() OVER(PARTITION BY codigo_ibge ORDER BY ano DESC)=1''')
    c.execute('CREATE TEMP TABLE geografias(geografia VARCHAR,uf VARCHAR,nome VARCHAR)')
    c.executemany('INSERT INTO geografias VALUES (?,?,?)',[(g,None if g=='BR' else g,label) for g,label in GEOGRAPHIES.items()])
    c.execute('CREATE TEMP TABLE grupos(comparacao VARCHAR,grupo VARCHAR,rotulo VARCHAR,ordem INTEGER)')
    c.executemany('INSERT INTO grupos VALUES (?,?,?,?)',[(comp,key,label,i) for comp,groups in GROUPS.items() for i,(key,label) in enumerate(groups)])
    c.execute('''CREATE TEMP TABLE enquadramentos AS SELECT m.codigo_ibge,g.geografia,x.comparacao,x.grupo
        FROM municipios m JOIN geografias g ON g.uf IS NULL OR m.sigla_uf=g.uf
        CROSS JOIN LATERAL (VALUES ('A',m.grupo_a),('B',m.grupo_b),('C',m.grupo_c)) x(comparacao,grupo)''')
    c.execute('''CREATE TEMP TABLE grade_grupos AS SELECT g.geografia,t.comparacao,t.grupo,t.rotulo,t.ordem,
        count(e.codigo_ibge)::INTEGER AS n_municipios_grupo FROM geografias g CROSS JOIN grupos t
        LEFT JOIN enquadramentos e ON e.geografia=g.geografia AND e.comparacao=t.comparacao AND e.grupo=t.grupo GROUP BY ALL''')
    c.execute('''CREATE TEMP TABLE cobertura_territorial AS SELECT m.*,a.primeiro_ano,a.ultimo_ano,a.anos_observados,
        a.primeiro_ano>2002 AS entrada_posterior_2002,a.ultimo_ano<2023 AS saida_anterior_2023,
        a.anos_observados<>a.ultimo_ano-a.primeiro_ano+1 AS lacunas_internas,
        a.nomes_distintos,a.ufs_distintas,
        (a.primeiro_ano>2002 OR a.ultimo_ano<2023 OR a.anos_observados<>a.ultimo_ano-a.primeiro_ano+1 OR a.nomes_distintos>1 OR a.ufs_distintas>1) AS sinal_territorial
        FROM municipios m JOIN (SELECT codigo_ibge,min(ano) AS primeiro_ano,max(ano) AS ultimo_ano,count(DISTINCT ano) AS anos_observados,
        count(DISTINCT nome_municipio) AS nomes_distintos,count(DISTINCT sigla_uf) AS ufs_distintas FROM painel GROUP BY codigo_ibge) a USING(codigo_ibge)''')
    c.execute('CREATE TEMP TABLE periodos(indicador VARCHAR,ano_inicial INTEGER,ano_final INTEGER)')
    c.executemany('INSERT INTO periodos VALUES (?,?,?)',[(name,a,b) for name,periods in PERIODS.items() for a,b in periods])
    c.execute('CREATE TEMP TABLE valores AS '+ ' UNION ALL '.join(f"SELECT codigo_ibge,ano,'{name}' AS indicador,{name}::DOUBLE AS valor FROM painel" for name in INDICATORS))
    c.execute('''CREATE TEMP TABLE extremos_periodos AS SELECT m.*,p.indicador,p.ano_inicial,p.ano_final,p.ano_final-p.ano_inicial AS anos_periodo,
        a.valor AS valor_inicial,b.valor AS valor_final,a.ano IS NOT NULL AS observacao_inicial,b.ano IS NOT NULL AS observacao_final
        FROM cobertura_territorial m CROSS JOIN periodos p
        LEFT JOIN valores a ON a.codigo_ibge=m.codigo_ibge AND a.indicador=p.indicador AND a.ano=p.ano_inicial
        LEFT JOIN valores b ON b.codigo_ibge=m.codigo_ibge AND b.indicador=p.indicador AND b.ano=p.ano_final''')
    c.execute('''CREATE TEMP TABLE taxas_municipais AS SELECT *,
        CASE WHEN NOT observacao_inicial THEN 'sem_observacao_inicial' WHEN NOT observacao_final THEN 'sem_observacao_final'
          WHEN valor_inicial IS NULL THEN 'valor_inicial_ausente' WHEN valor_final IS NULL THEN 'valor_final_ausente'
          WHEN NOT isfinite(valor_inicial) OR NOT isfinite(valor_final) THEN 'valor_nao_finito'
          WHEN valor_inicial=0 THEN 'denominador_zero' ELSE 'valido' END AS status_crescimento,
        CASE WHEN NOT observacao_inicial OR NOT observacao_final THEN 'sem_observacao_extremos'
          WHEN valor_inicial IS NULL OR valor_final IS NULL THEN 'valor_ausente'
          WHEN NOT isfinite(valor_inicial) OR NOT isfinite(valor_final) THEN 'valor_nao_finito'
          WHEN valor_inicial=0 THEN 'denominador_zero' WHEN valor_inicial<0 THEN 'base_negativa'
          WHEN valor_final<0 THEN 'valor_final_negativo' ELSE 'valido' END AS status_cagr,
        CASE WHEN observacao_inicial AND observacao_final AND isfinite(valor_inicial) AND isfinite(valor_final) AND valor_inicial<>0
          THEN 100.0*(valor_final/valor_inicial-1) END AS crescimento_acumulado_pct,
        CASE WHEN observacao_inicial AND observacao_final AND isfinite(valor_inicial) AND isfinite(valor_final) AND valor_inicial>0 AND valor_final>=0
          THEN 100.0*(power(valor_final/valor_inicial,1.0/anos_periodo)-1) END AS cagr_pct_ano,
        valor_inicial<0 AS base_negativa,valor_final<0 AS final_negativo
        FROM extremos_periodos''')
    c.execute('''CREATE TEMP TABLE taxas_longas AS
        SELECT *, 'crescimento_acumulado' AS tipo_taxa,crescimento_acumulado_pct AS valor_taxa,status_crescimento AS status FROM taxas_municipais
        UNION ALL SELECT *, 'cagr',cagr_pct_ano,status_cagr FROM taxas_municipais''')
    c.execute('''CREATE TEMP VIEW amostra_taxas AS SELECT e.geografia,e.comparacao,e.grupo,t.*
        FROM taxas_longas t JOIN enquadramentos e USING(codigo_ibge)''')
    c.execute('''CREATE TEMP TABLE grade_taxas AS SELECT g.*,p.*,t.tipo_taxa FROM grade_grupos g CROSS JOIN periodos p
        CROSS JOIN (VALUES ('crescimento_acumulado'),('cagr')) t(tipo_taxa)''')


def summarize(c,source,grid,dimensions,value,target,min_group):
    keys=','.join(dimensions)
    c.execute(f'''CREATE OR REPLACE TEMP TABLE {target} AS WITH agg AS (
        SELECT {keys},count(*)::INTEGER AS n_validos,avg({value}) AS media,median({value}) AS mediana,
        stddev_samp({value}) AS desvio_padrao,quantile_cont({value},0.25) AS p25,quantile_cont({value},0.75) AS p75,
        min({value}) AS minimo,max({value}) AS maximo
        FROM {source} WHERE {value} IS NOT NULL AND isfinite({value}) GROUP BY {keys})
        SELECT g.*,coalesce(a.n_validos,0) AS n_validos,g.n_municipios_grupo-coalesce(a.n_validos,0) AS n_invalidos_ou_fora_coorte,
        a.media,a.mediana,a.desvio_padrao,a.p25,a.p75,a.minimo,a.maximo,
        coalesce(a.n_validos,0)<{int(min_group)} AS poucas_observacoes,
        coalesce(a.n_validos,0)=0 AS grupo_sem_observacoes_validas,
        CASE WHEN a.n_validos>=4 THEN a.p25-1.5*(a.p75-a.p25) END AS limite_inferior_tukey,
        CASE WHEN a.n_validos>=4 THEN a.p75+1.5*(a.p75-a.p25) END AS limite_superior_tukey
        FROM {grid} g LEFT JOIN agg a USING({keys})''')


def statistics(c,min_group=10):
    summarize(c,'amostra_taxas','grade_taxas',KEYS,'valor_taxa','resumos_crescimento',min_group)
    keys=','.join(KEYS)
    c.execute(f'''CREATE TEMP TABLE valores_extremos AS SELECT a.*,s.p25,s.p75,s.limite_inferior_tukey,s.limite_superior_tukey,s.n_validos
        FROM amostra_taxas a JOIN resumos_crescimento s USING({keys})
        WHERE a.valor_taxa IS NOT NULL AND isfinite(a.valor_taxa) AND s.n_validos>=4
        AND (a.valor_taxa<s.limite_inferior_tukey OR a.valor_taxa>s.limite_superior_tukey)''')
    c.execute(f'''CREATE TEMP TABLE estatisticas_caudas AS SELECT {','.join('a.'+k for k in KEYS)},
        count(*) FILTER (WHERE a.valor_taxa<s.limite_inferior_tukey OR a.valor_taxa>s.limite_superior_tukey)::INTEGER AS n_extremos,
        min(a.valor_taxa) FILTER(WHERE s.n_validos<4 OR a.valor_taxa>=s.limite_inferior_tukey) AS bigode_inferior,
        max(a.valor_taxa) FILTER(WHERE s.n_validos<4 OR a.valor_taxa<=s.limite_superior_tukey) AS bigode_superior
        FROM amostra_taxas a JOIN resumos_crescimento s USING({keys})
        WHERE a.valor_taxa IS NOT NULL AND isfinite(a.valor_taxa) GROUP BY ALL''')
    c.execute(f'''CREATE TEMP TABLE resumo_taxas_completo AS SELECT s.*,coalesce(t.n_extremos,0) AS n_extremos,
        t.bigode_inferior,t.bigode_superior,s.n_validos>=4 AS tukey_avaliado
        FROM resumos_crescimento s LEFT JOIN estatisticas_caudas t USING({keys})''')
    c.execute('''CREATE TEMP TABLE diferencas_com_sem AS SELECT a.geografia,a.indicador,a.ano_inicial,a.ano_final,a.tipo_taxa,
        a.n_validos AS n_com_vinho,b.n_validos AS n_sem_vinho,a.media AS media_com_vinho,b.media AS media_sem_vinho,
        a.mediana AS mediana_com_vinho,b.mediana AS mediana_sem_vinho,
        a.media-b.media AS diferenca_medias_pp,a.mediana-b.mediana AS diferenca_medianas_pp,
        a.poucas_observacoes OR b.poucas_observacoes AS poucas_observacoes
        FROM resumo_taxas_completo a JOIN resumo_taxas_completo b
        ON a.geografia=b.geografia AND a.indicador=b.indicador AND a.ano_inicial=b.ano_inicial AND a.ano_final=b.ano_final AND a.tipo_taxa=b.tipo_taxa
        WHERE a.comparacao='A' AND b.comparacao='A' AND a.grupo='com_vinho' AND b.grupo='sem_vinho' ''')
    c.execute('''CREATE TEMP TABLE validade_taxas AS SELECT geografia,comparacao,grupo,indicador,ano_inicial,ano_final,tipo_taxa,status,
        count(*) AS municipios FROM amostra_taxas GROUP BY ALL''')
    # Índices são normalizados por município antes de qualquer média/mediana.
    c.execute('''CREATE TEMP TABLE indices_municipais AS SELECT t.codigo_ibge,t.indicador,t.ano_inicial,t.ano_final,v.ano,
        100.0*v.valor/t.valor_inicial AS indice_base_100
        FROM taxas_municipais t JOIN valores v ON t.codigo_ibge=v.codigo_ibge AND t.indicador=v.indicador AND v.ano BETWEEN t.ano_inicial AND t.ano_final
        WHERE t.indicador IN ('pib','pib_per_capita') AND t.status_crescimento='valido' AND v.valor IS NOT NULL AND isfinite(v.valor)''')
    c.execute('''CREATE TEMP VIEW amostra_indices AS SELECT e.geografia,e.comparacao,e.grupo,i.* FROM indices_municipais i JOIN enquadramentos e USING(codigo_ibge)''')
    c.execute('''CREATE TEMP TABLE grade_indices AS SELECT g.*,p.*,r.ano FROM grade_grupos g CROSS JOIN periodos p
        CROSS JOIN LATERAL range(p.ano_inicial,p.ano_final+1) r(ano) WHERE p.indicador IN ('pib','pib_per_capita')''')
    dims=['geografia','comparacao','grupo','indicador','ano_inicial','ano_final','ano']
    summarize(c,'amostra_indices','grade_indices',dims,'indice_base_100','resumos_indices',min_group)
    c.execute('''CREATE TEMP TABLE indices_agregados AS SELECT i.*,s.n_validos AS n_aptos_extremos,
        i.n_validos<>s.n_validos AS amostra_varia_no_tempo
        FROM resumos_indices i JOIN resumos_crescimento s ON i.geografia=s.geografia AND i.comparacao=s.comparacao
        AND i.grupo=s.grupo AND i.indicador=s.indicador AND i.ano_inicial=s.ano_inicial AND i.ano_final=s.ano_final
        WHERE s.tipo_taxa='crescimento_acumulado' ''')
    share_select=[]
    for sector in SECTORS:
        share_select.append(f"SELECT codigo_ibge,ano,'{sector}' AS indicador,{sector}::DOUBLE AS valor_setor,vab_total::DOUBLE AS vab_total FROM painel WHERE ano BETWEEN 2002 AND 2021")
    c.execute('CREATE TEMP TABLE participacoes_base AS '+' UNION ALL '.join(share_select))
    c.execute('''CREATE TEMP TABLE participacoes_municipais AS SELECT *,
        CASE WHEN valor_setor IS NULL OR vab_total IS NULL THEN 'valor_ausente' WHEN NOT isfinite(valor_setor) OR NOT isfinite(vab_total) THEN 'valor_nao_finito'
             WHEN vab_total=0 THEN 'denominador_zero' ELSE 'valido' END AS status,
        CASE WHEN isfinite(valor_setor) AND isfinite(vab_total) AND vab_total<>0 THEN 100.0*valor_setor/vab_total END AS participacao_pct,
        valor_setor<0 AS setor_negativo,vab_total<0 AS vab_total_negativo FROM participacoes_base''')
    c.execute('''CREATE TEMP TABLE coorte_composicao AS SELECT codigo_ibge FROM participacoes_municipais
        GROUP BY codigo_ibge HAVING count(*)=80 AND count(*) FILTER(WHERE status='valido')=80''')
    c.execute('''CREATE TEMP VIEW amostra_participacoes AS SELECT e.geografia,e.comparacao,e.grupo,s.*
        FROM participacoes_municipais s JOIN coorte_composicao b USING(codigo_ibge) JOIN enquadramentos e USING(codigo_ibge)''')
    c.execute('''CREATE TEMP TABLE grade_participacoes AS SELECT g.*,s.indicador,y.ano FROM grade_grupos g
        CROSS JOIN (SELECT DISTINCT indicador FROM periodos WHERE indicador NOT IN ('pib','pib_per_capita')) s CROSS JOIN range(2002,2022) y(ano)''')
    summarize(c,'amostra_participacoes','grade_participacoes',['geografia','comparacao','grupo','indicador','ano'],
        'participacao_pct','resumos_composicao',min_group)
    c.execute('''CREATE TEMP TABLE variacoes_participacao AS SELECT m.codigo_ibge,p.indicador,p.ano_inicial,p.ano_final,
        a.participacao_pct AS participacao_inicial_pct,b.participacao_pct AS participacao_final_pct,
        b.participacao_pct-a.participacao_pct AS variacao_pp
        FROM municipios m CROSS JOIN periodos p
        LEFT JOIN participacoes_municipais a ON a.codigo_ibge=m.codigo_ibge AND a.indicador=p.indicador AND a.ano=p.ano_inicial
        LEFT JOIN participacoes_municipais b ON b.codigo_ibge=m.codigo_ibge AND b.indicador=p.indicador AND b.ano=p.ano_final
        WHERE p.indicador NOT IN ('pib','pib_per_capita')''')
    c.execute('''CREATE TEMP VIEW amostra_variacoes AS SELECT e.geografia,e.comparacao,e.grupo,s.* FROM variacoes_participacao s JOIN enquadramentos e USING(codigo_ibge)''')
    c.execute("CREATE TEMP TABLE grade_variacoes AS SELECT g.*,p.* FROM grade_grupos g CROSS JOIN periodos p WHERE p.indicador NOT IN ('pib','pib_per_capita')")
    summarize(c,'amostra_variacoes','grade_variacoes',['geografia','comparacao','grupo','indicador','ano_inicial','ano_final'],
        'variacao_pp','resumos_variacao_composicao',min_group)


def verify_results(c):
    invalid=c.execute('''SELECT count(*) FROM taxas_municipais WHERE (valor_inicial=0 AND (crescimento_acumulado_pct IS NOT NULL OR cagr_pct_ano IS NOT NULL))
        OR (status_crescimento<>'valido' AND crescimento_acumulado_pct IS NOT NULL) OR (status_cagr<>'valido' AND cagr_pct_ano IS NOT NULL)''').fetchone()[0]
    if invalid:raise ValueError('Taxas inválidas não foram mantidas nulas.')
    non_finite=c.execute('SELECT count(*) FROM taxas_municipais WHERE (crescimento_acumulado_pct IS NOT NULL AND NOT isfinite(crescimento_acumulado_pct)) OR (cagr_pct_ano IS NOT NULL AND NOT isfinite(cagr_pct_ano))').fetchone()[0]
    if non_finite:raise ValueError('Taxa não finita na saída.')
    if c.execute('SELECT count(*) FROM indices_municipais WHERE ano=ano_inicial AND abs(indice_base_100-100)>1e-9').fetchone()[0]:raise ValueError('Índice municipal não inicia em 100.')
    if c.execute('SELECT count(*) FROM resumo_taxas_completo WHERE n_validos+n_invalidos_ou_fora_coorte<>n_municipios_grupo OR n_extremos>n_validos').fetchone()[0]:raise ValueError('Amostras não reconciliam.')
    if c.execute('SELECT count(*) FROM resumos_composicao WHERE n_validos>n_municipios_grupo').fetchone()[0]:raise ValueError('Municípios duplicados na composição.')
    duplicates=c.execute('SELECT count(*) FROM (SELECT codigo_ibge,indicador,ano_inicial,ano_final FROM taxas_municipais GROUP BY ALL HAVING count(*)>1)').fetchone()[0]
    if duplicates:raise ValueError('Taxas municipais duplicadas.')
    return {'taxas_municipais':c.execute('SELECT count(*) FROM taxas_municipais').fetchone()[0],
        'resumos_taxas':c.execute('SELECT count(*) FROM resumo_taxas_completo').fetchone()[0],
        'ocorrencias_extremos_por_recorte':c.execute('SELECT count(*) FROM valores_extremos').fetchone()[0],
        'municipios_com_sinal_territorial':c.execute('SELECT count(*) FROM cobertura_territorial WHERE sinal_territorial').fetchone()[0],
        'municipios_coorte_composicao':c.execute('SELECT count(*) FROM coorte_composicao').fetchone()[0],
        'indices_amostra_varia_no_tempo':c.execute('SELECT count(*) FROM indices_agregados WHERE amostra_varia_no_tempo').fetchone()[0],
        'denominadores_zero_nao_calculados':True,'ausencias_nao_substituidas_por_zero':True,
        'indices_municipais_base_100_validados':True,'nenhum_extremo_excluido_automaticamente':True}


METHODOLOGY='''Análise econômica exploratória nominal — classificação cadastral de novembro de 2026.

Unidade: município IBGE de sete dígitos. Brasil, RS, MG e SP são analisados separadamente; Brasil inclui os três estados.
Comparações: A presença de produtores principais SIPEAGRO; B quatro grupos existentes (uva por CNPJ ativo); C intensidade 0, 1, 2–5, 6–10, >10.
Taxa acumulada (%) = 100*(valor final / valor inicial - 1). CAGR (% ao ano) = 100*((valor final / valor inicial)^(1/número de anos) - 1).
Ambos os extremos devem existir e conter valores finitos. Denominador zero não gera taxa. Taxa acumulada com base negativa é preservada e sinalizada; interpretação requer cautela.
CAGR exige base positiva e final não negativo. Final zero com base positiva produz -100% ao ano; razões negativas não geram CAGR.
Estatísticas: média aritmética municipal sem ponderação, mediana, desvio-padrão amostral (n-1), P25 e P75 interpolados, mínimo, máximo e N válido. n=1 não tem desvio-padrão; n=0 mantém estatísticas nulas.
Grupos com n válido < limiar configurado (padrão 10) são sinalizados, não eliminados. Tukey 1,5*IQR é calculado por geografia/comparação/grupo/indicador/período/taxa, somente com n>=4. Não é teste de erro ou causalidade. Nenhum extremo é excluído das estatísticas ou gráficos.
Diferenças = média(com produtores) - média(sem produtores), e mediana(com) - mediana(sem), em pontos percentuais (ao ano para CAGR). Não são diferenças percentuais relativas nem inferência causal.
Índices: cada município é normalizado para base 100 no ano inicial; depois são calculadas média e mediana. A coorte exige extremos válidos. Intermediários ausentes permanecem ausentes, com N anual e alerta de mudança de amostra exportados.
Participações: 100*VAB do setor/VAB total do mesmo município/ano. Denominador nulo ou zero mantém participação nula. Sinais negativos são preservados. Variação em p.p. = participação final - inicial, por município antes de agregar.
Curvas de composição: coorte fixa de municípios com todos os quatro setores e VAB total válidos em todos os anos 2002–2021. Médias e medianas são participações municipais não ponderadas. Medianas dos quatro setores não precisam somar 100; gráficos são linhas, não áreas empilhadas.
PIB e PIB per capita: períodos 2002–2023, 2002–2010, 2010–2019 e 2019–2023. Setores: 2002–2021, 2002–2010, 2010–2019 e 2019–2021; não se extrapolam VABs para 2022–2023.
Valores a preços correntes: crescimento nominal inclui inflação; não mede crescimento real ou bem-estar. PIB per capita envolve mudanças de população/referência censitária em 2022–2023.
Cadastro de 2026 não é exposição observada em anos anteriores. Sobrevivência, seleção retrospectiva, causalidade reversa, porte e estrutura econômica/geográfica não foram controlados. Não há teste de significância nem estimativa causal.
Sinais territoriais: entrada/saída da série, lacunas de anos e mudanças de nome ou UF. Código contínuo não garante limites territoriais constantes. A base não foi harmonizada em áreas mínimas comparáveis; nenhuma criação municipal foi inferida apenas a partir da primeira concessão.
Boxplots e barras setoriais usam escala simétrica logarítmica explicitamente indicada para manter a visualização de valores extremos positivos e negativos sem excluí-los. Os valores e tabelas originais das taxas permanecem sem transformação de escala.
'''


def export_tables(c,folder):
    tables={
        'taxas_municipais':'taxas_municipais', 'resumos_crescimento':'resumo_taxas_completo',
        'diferencas_com_sem_vinicolas':'diferencas_com_sem', 'valores_extremos_por_grupo':'valores_extremos',
        'validade_taxas':'validade_taxas','cobertura_territorial':'cobertura_territorial',
        'indices_municipais':'indices_municipais','indices_agregados':'indices_agregados',
        'participacoes_setoriais_municipais':'participacoes_municipais','variacoes_participacao_setorial':'variacoes_participacao',
        'resumos_composicao':'resumos_composicao','resumos_variacao_composicao':'resumos_variacao_composicao',
        'tamanhos_grupos':'grade_grupos',
    }
    files=[]
    for name,table in tables.items():
        path=folder/(name+'.parquet')
        c.execute(f'COPY {table} TO ? (FORMAT PARQUET,COMPRESSION ZSTD)',[str(path)])
        n=c.execute(f'SELECT count(*) FROM {table}').fetchone()[0]
        files.append({'arquivo':path.name,'linhas':n,'sha256':sha256(path)})
        if name not in ['indices_municipais','participacoes_setoriais_municipais']:
            c.execute(f"COPY {table} TO ? (FORMAT CSV,HEADER,DELIMITER ';')",[str(folder/(name+'.csv'))])
    c.execute("COPY (SELECT * FROM cobertura_territorial WHERE sinal_territorial) TO ? (FORMAT CSV,HEADER,DELIMITER ';')",[str(folder/'municipios_sinais_territoriais.csv')])
    return files


def export_aggregates(c,folder,metadata):
    folder.mkdir(exist_ok=True)
    exports={}
    for geography in GEOGRAPHIES:
        payload={'metadados':metadata,'geografia':geography,'nome_geografia':GEOGRAPHIES[geography],
            'rotulos':{'indicadores':INDICATORS,'comparacoes':COMPARISONS,'grupos':GROUPS},
            'resumos_crescimento':records(c,'SELECT * FROM resumo_taxas_completo WHERE geografia=?',[geography]),
            'diferencas_com_sem':records(c,'SELECT * FROM diferencas_com_sem WHERE geografia=?',[geography]),
            'indices':records(c,'SELECT * FROM indices_agregados WHERE geografia=?',[geography]),
            'composicao':records(c,'SELECT * FROM resumos_composicao WHERE geografia=?',[geography]),
            'variacao_composicao':records(c,'SELECT * FROM resumos_variacao_composicao WHERE geografia=?',[geography]),
            'tamanhos_grupos':records(c,'SELECT * FROM grade_grupos WHERE geografia=?',[geography])}
        path=folder/(geography+'.json');path.write_text(json.dumps(payload,ensure_ascii=False,allow_nan=False),encoding='utf-8')
        exports[geography]={'arquivo':path.name,'sha256':sha256(path),'bytes':path.stat().st_size}
    (folder/'manifest.json').write_text(json.dumps({'metadados':metadata,'arquivos':exports},ensure_ascii=False,indent=2),encoding='utf-8')
    return exports


def html_table(rows):
    if not rows:return '<p>Sem observações.</p>'
    def value(v):
        if v is None:return '—'
        if isinstance(v,float):return f'{v:,.2f}'.replace(',','X').replace('.',',').replace('X','.')
        return str(v)
    names=list(rows[0]);return '<div class="scroll"><table><tr>'+''.join('<th>'+escape(str(n))+'</th>' for n in names)+'</tr>'+''.join('<tr>'+''.join('<td>'+escape(value(row[n]))+'</td>' for n in names)+'</tr>' for row in rows)+'</table></div>'


def report_html(c,metadata,figures):
    body=['<!doctype html><html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Vitivinicultura e crescimento nominal municipal</title><style>body{font:16px/1.6 system-ui;max-width:1450px;margin:2rem auto;padding:1rem;color:#26372d}h1,h2{color:#722b49}.scroll{overflow:auto;max-height:650px}table{border-collapse:collapse;font-size:14px}th,td{border:1px solid #d6dcd5;padding:8px;text-align:right}th{background:#eef1eb}pre{white-space:pre-wrap}.note{background:#faf2f6;border-left:4px solid #722b49;padding:1rem}img{max-width:100%;height:auto}summary{cursor:pointer;font-weight:bold}.links{display:flex;gap:1rem;flex-wrap:wrap}</style><h1>Vitivinicultura e crescimento econômico municipal</h1><p class="note">Comparação retrospectiva, descritiva e nominal. A classificação usa cadastros de novembro de 2026, não a atividade observada em cada ano histórico. Não é avaliação causal, crescimento real ou medida completa de desenvolvimento.</p><p>Taxas calculadas por município e depois agregadas sem ponderação. Extremos permanecem nas tabelas e gráficos. Grupos pequenos são sinalizados. Arquivos em <a href="tabelas/resumos_crescimento.csv">CSV</a>, <a href="tabelas/resumos_crescimento.parquet">Parquet</a> e <a href="agregados/manifest.json">JSON agregado reutilizável</a>.</p>']
    for geography,label in GEOGRAPHIES.items():
        body.append('<h2>'+label+'</h2><p>PIB e PIB per capita, 2002–2023. Taxas em %, CAGR em % ao ano e diferenças em pontos percentuais. N é número de municípios com extremos válidos.</p>')
        rows=records(c,"SELECT indicador,tipo_taxa,n_com_vinho,n_sem_vinho,media_com_vinho,media_sem_vinho,mediana_com_vinho,mediana_sem_vinho,diferenca_medias_pp,diferenca_medianas_pp,poucas_observacoes FROM diferencas_com_sem WHERE geografia=? AND indicador IN ('pib','pib_per_capita') AND ano_inicial=2002 AND ano_final=2023 ORDER BY indicador,tipo_taxa",[geography])
        body.append(html_table(rows))
        body.append('<details><summary>Tamanhos dos grupos A, B e C — todos os municípios da extração</summary>'+html_table(records(c,'SELECT comparacao,rotulo,n_municipios_grupo FROM grade_grupos WHERE geografia=? ORDER BY comparacao,ordem',[geography]))+'</details>')
        for comp,comp_label in COMPARISONS.items():
            body.append('<details><summary>'+comp+' — '+comp_label+' — gráficos e demais períodos</summary>')
            for figure in figures:
                if figure['geografia']==geography and figure['comparacao']==comp:
                    body.append('<h3>'+escape(figure['titulo'])+'</h3><a href="'+figure['svg']+'">Abrir SVG</a><br><a href="'+figure['png']+'"><img loading="lazy" src="'+figure['png']+'" alt="'+escape(figure['titulo'])+'"></a>')
            body.append('</details>')
    body.append('<h2>Cobertura e sinais territoriais</h2><p>Entradas tardias não provam, isoladamente, criação municipal. Mudanças de limites de municípios com código contínuo podem não ser identificadas; não foi realizada harmonização territorial.</p>'+html_table(records(c,'SELECT codigo_ibge,nome_municipio,sigla_uf,primeiro_ano,ultimo_ano,anos_observados,nomes_distintos,ufs_distintas FROM cobertura_territorial WHERE sinal_territorial ORDER BY primeiro_ano,codigo_ibge')))
    body.append('<h2>Valores negativos e denominadores zero</h2>'+html_table(records(c,"SELECT indicador,count(*) FILTER(WHERE valor<0) AS valores_negativos,count(*) FILTER(WHERE valor=0) AS zeros,count(*) FILTER(WHERE valor IS NULL) AS ausentes FROM valores GROUP BY indicador ORDER BY indicador")))
    body.append('<details><summary>Localização dos valores negativos — preservados</summary>'+html_table(records(c,'SELECT v.codigo_ibge,m.nome_municipio,m.sigla_uf,v.ano,v.indicador,v.valor FROM valores v JOIN municipios m USING(codigo_ibge) WHERE v.valor<0 ORDER BY indicador,ano,codigo_ibge'))+'</details>')
    body.append('<h2>Metodologia e limitações</h2><pre>'+escape(METHODOLOGY)+'</pre><h2>Metadados e validações</h2><pre>'+escape(json.dumps(metadata,ensure_ascii=False,indent=2,default=str))+'</pre></html>')
    return ''.join(body)


def console_summary(c,min_group=10):
    lines=['ANÁLISE NOMINAL E DESCRITIVA — CLASSIFICAÇÃO CADASTRAL DE NOVEMBRO DE 2026',
        'Sem ponderação; diferenças = com produtores menos sem produtores. Não são efeitos causais.']
    for geography,label in GEOGRAPHIES.items():
        lines.append('\n'+label+' — crescimento nominal acumulado, 2002–2023:')
        for row in records(c,"SELECT * FROM diferencas_com_sem WHERE geografia=? AND tipo_taxa='crescimento_acumulado' AND indicador IN ('pib','pib_per_capita') AND ano_inicial=2002 AND ano_final=2023 ORDER BY indicador",[geography]):
            def number(value):return 'não disponível' if value is None else f'{value:.2f}'
            lines.append(f"  {INDICATORS[row['indicador']]}: n com/sem={row['n_com_vinho']}/{row['n_sem_vinho']}; médias={number(row['media_com_vinho'])}%/{number(row['media_sem_vinho'])}%; medianas={number(row['mediana_com_vinho'])}%/{number(row['mediana_sem_vinho'])}%; diferenças média/mediana={number(row['diferenca_medias_pp'])}/{number(row['diferenca_medianas_pp'])} p.p.")
        small=records(c,'SELECT comparacao,rotulo,n_municipios_grupo FROM grade_grupos WHERE geografia=? AND n_municipios_grupo<? ORDER BY comparacao,ordem',[geography,min_group])
        if small:lines.append(f'  Grupos com menos de {min_group} municípios (antes dos filtros de validade): '+str(small))
    return '\n'.join(lines)


def run(root,min_group=10,workers=3):
    if min_group<1:raise ValueError('Limiar de grupo pequeno deve ser positivo.')
    source=root/'artifacts/processed/painel_economico_municipal.parquet'
    output=root/'artifacts/analise_crescimento_economico';output.mkdir(parents=True,exist_ok=True)
    for folder in ['tabelas','graficos','agregados']:(output/folder).mkdir(exist_ok=True)
    source_hash=sha256(source)
    public={path:sha256(path) for path in (root/'site').rglob('*') if path.is_file()}
    c=duckdb.connect()
    try:
        c.read_parquet(str(source)).create_view('painel')
        input_checks=check_source(c)
        print('Calculando taxas municipais, participações e estatísticas por grupo...',flush=True)
        build(c);statistics(c,min_group);checks=verify_results(c)
        tables=export_tables(c,output/'tabelas')
        metadata={'gerado_em_utc':datetime.now(timezone.utc).isoformat(),'fonte':source.relative_to(root).as_posix(),
            'sha256_fonte':source_hash,'classificacao_cadastral':'2026-11','valores':'preços correntes; taxas nominais',
            'ponderacao':'nenhuma; estatísticas municipais com pesos iguais','limiar_grupo_pequeno':min_group,
            'regra_extremos':'Tukey 1,5 IQR por recorte, n>=4; sem exclusão automática',
            'validacoes_entrada':input_checks,'validacoes_saida':checks,'tabelas':tables,
            'versao_duckdb':duckdb.__version__}
        exports=export_aggregates(c,output/'agregados',metadata)
        from .growth_charts import make_charts
        figures=make_charts(c,output,min_group,source_hash,workers)
        import matplotlib,numpy
        metadata.update(versao_matplotlib=matplotlib.__version__,versao_numpy=numpy.__version__,processos_graficos=workers)
        metadata.update(graficos=len(figures),formatos_graficos=['PNG','SVG'],agregados=exports)
        metadata['entrada_preservada']=sha256(source)==source_hash
        metadata['dashboard_preservado']=all(sha256(path)==digest for path,digest in public.items())
        if not metadata['entrada_preservada'] or not metadata['dashboard_preservado']:raise ValueError('Fonte ou dashboard mudou durante a análise.')
        (output/'metodologia.txt').write_text(METHODOLOGY,encoding='utf-8')
        (output/'metadados.json').write_text(json.dumps(metadata,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
        (output/'graficos/manifest.json').write_text(json.dumps(figures,ensure_ascii=False,indent=2),encoding='utf-8')
        (output/'relatorio.html').write_text(report_html(c,metadata,figures),encoding='utf-8')
        summary=console_summary(c,min_group)
        (output/'resumo_terminal.txt').write_text(summary,encoding='utf-8')
        print(summary,flush=True)
        print(f'Concluído: {len(figures)} figuras em PNG e SVG. Relatório: {output.relative_to(root)}/relatorio.html',flush=True)
        return metadata
    finally:c.close()
