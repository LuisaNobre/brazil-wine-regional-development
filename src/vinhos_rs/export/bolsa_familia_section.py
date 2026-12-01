"""Recorte do Bolsa Família para a página inicial. Sem acesso à rede."""
from pathlib import Path
import json
from html import escape
import duckdb

ROOT=Path(__file__).resolve().parents[3]
SITE=ROOT/'site'
DATA=SITE/'public/data/analise-economica'
CAPITALS={'RS':'4314902','SC':'4205407','SP':'3550308','ES':'3205309'}


def calculate(population_path):
    with duckdb.connect() as db:
        paths=sorted((ROOT/'artifacts/processed').glob('bolsa_familia_municipal_202[456].parquet'))
        db.read_parquet([str(p) for p in paths]).create_view('beneficio')
        month=db.execute('SELECT max(competencia) FROM beneficio').fetchone()[0]
        families=dict(db.execute('SELECT codigo_ibge,familias_beneficiarias FROM beneficio WHERE competencia=?',[month]).fetchall())
        history=db.execute('SELECT codigo_ibge,competencia,familias_beneficiarias FROM beneficio ORDER BY competencia,codigo_ibge').fetchall()
    population=json.loads(Path(population_path).read_text(encoding='utf-8'))
    locations=json.loads((ROOT/'artifacts/geography/municipios_ibge_br.json').read_text(encoding='utf-8'))
    polos=json.loads((DATA/'perfis-emprego-2025.json').read_text(encoding='utf-8'))['municipios']
    selected={r['codigo_ibge'] for r in polos}
    rows=[]
    for r in locations:
        code=str(r['id']);pop=population['municipios'].get(code);family=families.get(code)
        uf=r['regiao-imediata']['regiao-intermediaria']['UF']['sigla']
        rows.append({'codigo_ibge':code,'municipio':r['nome'],'uf':uf,'familias':family,
                     'populacao':pop,'por_10mil':10000*family/pop if family is not None and pop is not None and pop>0 else None,'polo':code in selected})
    states={}
    for uf,capital in CAPITALS.items():
        states[uf]={}
        for mode in ['completo','sem_capital']:
            members=[r for r in rows if r['uf']==uf and (mode=='completo' or r['codigo_ibge']!=capital)]
            if any(r['por_10mil'] is None for r in members):
                raise ValueError('Referência estadual incompleta: '+uf)
            total=sum(r['familias'] for r in members);pop=sum(r['populacao'] for r in members)
            states[uf][mode]={'familias':total,'populacao':pop,'por_10mil':10000*total/pop}
    bycode={r['codigo_ibge']:r for r in rows}
    selected_rows=[bycode[r['codigo_ibge']] for r in polos]
    means={}
    for mode in ['completo','sem_capital']:
        valid=[r for r in selected_rows if r['por_10mil'] is not None]
        means[mode]={'n':len(valid),'municipal':sum(r['por_10mil'] for r in valid)/len(valid),
                     'estadual':sum(states[r['uf']][mode]['por_10mil'] for r in valid)/len(valid)}
    monthly={}
    for code,period,family in history:
        monthly.setdefault(period,{})[code]=family
    series=[]
    for period,values in monthly.items():
        state_period={}
        for uf,capital in CAPITALS.items():
            state_period[uf]={}
            for mode in ['completo','sem_capital']:
                members=[r for r in rows if r['uf']==uf and (mode=='completo' or r['codigo_ibge']!=capital)]
                valid=all(values.get(r['codigo_ibge']) is not None and r['populacao'] is not None for r in members)
                state_period[uf][mode]=10000*sum(values[r['codigo_ibge']] for r in members)/sum(r['populacao'] for r in members) if valid else None
        places=[]
        for r in selected_rows:
            family=values.get(r['codigo_ibge']);pop=r['populacao']
            places.append({'codigo_ibge':r['codigo_ibge'],'familias':family,'por_10mil':10000*family/pop if family is not None and pop else None})
        valid=[r for r in places if r['por_10mil'] is not None]
        series.append({'competencia':period,'polos':places,'estados':state_period,'media':sum(r['por_10mil'] for r in valid)/len(valid) if valid else None,'n':len(valid)})
    return {'competencia':month,'ano_populacao':population['ano'],'fonte_populacao':population['fonte'],
            'municipios':rows,'polos':selected_rows,'estados':states,'medias':means,'serie':series,
            'metodo_temporal':'População municipal de 2026 fixa em todas as competências. Não são taxas com população anual contemporânea.'}


def export(population_path):
    data=calculate(population_path)
    (DATA/'bolsa-familia-territorios.json').write_text(json.dumps(data,ensure_ascii=False,allow_nan=False,separators=(',',':')),encoding='utf-8')
    month=data['competencia'];period=month[4:]+'/'+month[:4]
    below={mode:sum(r['por_10mil']<data['estados'][r['uf']][mode]['por_10mil'] for r in data['polos'] if r['por_10mil'] is not None) for mode in ['completo','sem_capital']}
    n=data['medias']['completo']['n']
    counts={mode:{'above':sum(r['por_10mil']>data['estados'][r['uf']][mode]['por_10mil'] for r in data['polos'] if r['por_10mil'] is not None),'equal':sum(abs(r['por_10mil']-data['estados'][r['uf']][mode]['por_10mil'])<1e-9 for r in data['polos'] if r['por_10mil'] is not None)} for mode in ['completo','sem_capital']}
    f=lambda v,d=1:'—' if v is None else format(v,f',.{d}f').replace(',','@').replace('.',',').replace('@','.')
    table=[]
    for r in data['polos']:
        table.append('<tr><th scope="row">'+escape(r['municipio'])+' · '+r['uf']+'</th>'+''.join('<td class="numeric">'+f(v,0 if i<2 else 1)+'</td>' for i,v in enumerate([r['familias'],r['populacao'],r['por_10mil'],data['estados'][r['uf']]['completo']['por_10mil'],data['estados'][r['uf']]['sem_capital']['por_10mil']]))+'</tr>')
    table.append(f'<tr><th scope="row">Média simples dos polos (n={n}/14)</th><td>—</td><td>—</td><td class="numeric">{f(data["medias"]["completo"]["municipal"])}</td><td class="numeric">{f(data["medias"]["completo"]["estadual"])}</td><td class="numeric">{f(data["medias"]["sem_capital"]["estadual"])}</td></tr>')
    annual=[]
    for point in data['serie']:
        if not (point['competencia'].endswith('12') or point['competencia']==month):
            continue
        for r,p in zip(data['polos'],point['polos']):
            annual.append('<tr><th scope="row">'+escape(r['municipio'])+' · '+r['uf']+'</th><td>'+point['competencia'][4:]+'/'+point['competencia'][:4]+'</td>'+''.join('<td class="numeric">'+f(v,0 if i==0 else 1)+'</td>' for i,v in enumerate([p['familias'],p['por_10mil'],point['estados'][r['uf']]['completo'],point['estados'][r['uf']]['sem_capital']]))+'</tr>')
        annual.append(f'<tr><th scope="row">Média dos polos (n={point["n"]}/14)</th><td>{point["competencia"][4:]}/{point["competencia"][:4]}</td><td>—</td><td>{f(point["media"])}</td><td>{f(sum(point["estados"][r["uf"]]["completo"] for r in data["polos"])/len(data["polos"]))}</td><td>{f(sum(point["estados"][r["uf"]]["sem_capital"] for r in data["polos"])/len(data["polos"]))}</td></tr>')
    options='<option value="all">Todos os 14 municípios</option><option value="mean">Média dos 14 municípios</option>'+''.join(f'<option value="{r["codigo_ibge"]}">{escape(r["municipio"])} · {r["uf"]}</option>' for r in data['polos'])
    html=f'''<div id="bolsa-familia-territorios">
      <h3>Bolsa Família: famílias beneficiárias por 10 mil habitantes</h3>
      <p class="prose">Em {period}, {below['completo']} dos {n} polos com informação têm menos famílias beneficiárias por 10 mil habitantes que o próprio estado; {below['sem_capital']} ficam abaixo da referência estadual sem a capital. Acima: {counts['completo']['above']} em relação ao estado completo e {counts['sem_capital']['above']} em relação ao estado sem capital; empatados: {counts['completo']['equal']} e {counts['sem_capital']['equal']}, respectivamente. A média simples dos polos é {f(data['medias']['completo']['municipal'])} famílias por 10 mil habitantes.</p>
      <p class="figure-source">Fonte: Ministério do Desenvolvimento e Assistência Social, Família e Combate à Fome — Bolsa Família; IBGE — Estimativas da População {data['ano_populacao']}. Cálculo: famílias beneficiárias ÷ habitantes × 10.000. As referências estaduais dividem a soma das famílias pela soma da população, retirando a capital de ambos os totais na segunda referência. Não são médias simples dos municípios.</p>
      <p class="analysis-note">O indicador mede a abrangência relativa do benefício, não o percentual de pessoas ou de famílias pobres. Menor cobertura pode estar associada a menor pobreza, mas também ao tamanho das famílias, à elegibilidade e ao acesso ao cadastro. A permanência no programa e as regras de proteção também afetam a cobertura. A comparação é descritiva e não demonstra efeito da vitivinicultura sobre a pobreza.</p>
      <figure class="social-figure"><figcaption><h4>Os 14 polos e as duas referências estaduais</h4><p>Famílias beneficiárias por 10 mil habitantes · {period} · população {data['ano_populacao']}</p></figcaption><div id="bf-comparison"></div><p class="figure-source">A última linha apresenta médias simples dos polos válidos e das respectivas referências estaduais, com o mesmo peso por polo; não representa uma nova taxa estadual.</p></figure>
      <figure class="social-figure"><figcaption><h4>Distribuição municipal da abrangência do Bolsa Família</h4><p>{period} · os 14 polos estão destacados em azul</p></figcaption><div class="bf-map-controls"><button type="button" id="bf-map-brasil">Brasil</button><button type="button" id="bf-map-polos">Ver os 14 polos</button></div><div id="bf-map" aria-label="Mapa municipal das famílias beneficiárias por 10 mil habitantes"></div><div class="bf-map-legend">Famílias por 10 mil habitantes: <span>0–250</span><span>250–500</span><span>500–1.000</span><span>1.000–2.000</span><span>2.000 ou mais</span><span>Sem informação: cinza</span></div><p id="bf-map-status" class="figure-source" aria-live="polite">Selecione um município para consultar os valores. A tabela oferece uma alternativa ao mapa.</p></figure>
      <div class="social-table-scroll" tabindex="0" role="region" aria-label="Bolsa Família nos 14 polos"><table class="report-table"><caption>Competência {period} · população {data['ano_populacao']}</caption><thead><tr><th scope="col">Município</th><th scope="col">Famílias beneficiárias</th><th scope="col">Habitantes</th><th scope="col">Famílias / 10 mil hab.</th><th scope="col">Estado / 10 mil hab.</th><th scope="col">Estado sem capital / 10 mil hab.</th></tr></thead><tbody>{''.join(table)}</tbody></table></div>
      <figure class="social-figure"><figcaption><h4>Evolução da abrangência do Bolsa Família · 2024–2026</h4><p>Observações mensais de janeiro de 2024 a novembro de 2026</p></figcaption><label class="social-control" for="bf-history-city">Visualização<select id="bf-history-city">{options}</select></label><div id="bf-history-chart"></div><div id="bf-history-legend" class="bf-history-legend"></div><p id="bf-history-reading" class="figure-source" aria-live="polite"></p><p class="analysis-note">Denominador fixo: população IBGE de 2026 em todos os meses. A trajetória reflete mudanças no número de famílias beneficiárias, sem ajuste pela evolução populacional. Os estoques mensais não são somados. A tabela usa dezembro de 2024, dezembro de 2025 e a competência mais recente, novembro de 2026; são meses diferentes, sujeitos a variações sazonais e cadastrais.</p></figure>
      <div class="social-table-scroll" tabindex="0" role="region" aria-label="Bolsa Família nos três anos"><table class="report-table"><caption>Comparação entre 2024, 2025 e 2026 · população fixa de 2026</caption><thead><tr><th scope="col">Município</th><th scope="col">Competência</th><th scope="col">Famílias beneficiárias</th><th scope="col">Famílias / 10 mil hab.</th><th scope="col">Estado / 10 mil hab.</th><th scope="col">Estado sem capital / 10 mil hab.</th></tr></thead><tbody>{''.join(annual)}</tbody></table></div>
      </div>'''
    (SITE/'content/bolsa-familia-territorios.html').write_text(html,encoding='utf-8')
    page=(SITE/'index.html').read_text(encoding='utf-8')
    start,end='<!-- inicio:bolsa-familia-territorios -->','<!-- fim:bolsa-familia-territorios -->'
    block=start+html+end
    if start in page:
        a,b=page.index(start),page.index(end)+len(end);page=page[:a]+block+page[b:]
    else:
        marker='<h3>Pobreza registrada e abrangência do Bolsa Família</h3>'
        a=page.index(marker);b=page.index('<h3>Vulnerabilidade multidimensional',a)
        page=page[:a]+block+'\n      <p class="figure-source">As séries de pobreza, extrema pobreza e baixa renda do Cadastro Único permanecem indisponíveis para comparação. As faixas de renda e a cobertura cadastral mudam ao longo do tempo.</p>\n      '+page[b:]
    if 'src/bolsa-familia-territorios.js' not in page:
        page=page.replace('</head>','  <script type="module" src="./src/bolsa-familia-territorios.js"></script>\n</head>')
    (SITE/'index.html').write_text(page,encoding='utf-8')
    print('Bolsa Família:',period,'; polos abaixo da UF:',below,'; municípios com taxa:',sum(r['por_10mil'] is not None for r in data['municipios']))


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--populacao',type=Path,required=True)
    export(parser.parse_args().populacao)
