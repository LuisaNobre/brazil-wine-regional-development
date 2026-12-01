"""Figuras científicas estáticas com dados municipais não ponderados."""
from pathlib import Path
import textwrap
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
import time

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter,MaxNLocator
import numpy as np

from .growth_analysis import GEOGRAPHIES,INDICATORS,SECTORS,GROUPS,COMPARISONS,PERIODS,records

COLORS=['#722b49','#26786a','#c28b2c','#496d9b','#84618b']
SECTOR_COLORS=['#26786a','#722b49','#496d9b','#c28b2c']


def number(value,_=None):
    if abs(value)>=1000000:text=f'{value/1000000:.1f} mi'
    elif abs(value)>=1000:text=f'{value/1000:.1f} mil'
    elif abs(value)>=1:text=f'{value:.0f}'
    else:text=f'{value:.1f}'
    return text.replace('.',',')


def style(axis,symmetric=False):
    axis.spines[['top','right']].set_visible(False)
    axis.grid(axis='y',alpha=.18,zorder=0)
    axis.yaxis.set_major_formatter(FuncFormatter(number))
    if symmetric:axis.set_yscale('symlog',linthresh=100,linscale=1)


def calendar_axis(axis):
    axis.xaxis.set_major_locator(MaxNLocator(integer=True,nbins=7))
    axis.xaxis.set_major_formatter(FuncFormatter(lambda value,pos:str(int(value))))


def save(figure,output,stem,title,geography,comparison,kind):
    figure.savefig(output/'graficos'/(stem+'.png'),dpi=135,facecolor='white',bbox_inches='tight')
    figure.savefig(output/'graficos'/(stem+'.svg'),facecolor='white',bbox_inches='tight')
    plt.close(figure)
    return {'geografia':geography,'comparacao':comparison,'tipo':kind,'titulo':title,
        'png':'graficos/'+stem+'.png','svg':'graficos/'+stem+'.svg'}


def index_figure(c,output,geography,comparison,indicator,min_group):
    periods=PERIODS[indicator];fig,axes=plt.subplots(4,2,figsize=(15,18))
    title=f'{GEOGRAPHIES[geography]} — {INDICATORS[indicator]} nominal: índices municipais'
    fig.suptitle(title+'\n'+COMPARISONS[comparison],fontsize=17,y=.995)
    data=records(c,'SELECT * FROM indices_agregados WHERE geografia=? AND comparacao=? AND indicador=? ORDER BY ano',
        [geography,comparison,indicator])
    handles=[]
    for row,(start,end) in enumerate(periods):
        for col,(stat,label) in enumerate([('media','Média municipal'),('mediana','Mediana municipal')]):
            ax=axes[row,col]
            for i,(group,group_label) in enumerate(GROUPS[comparison]):
                selected=[x for x in data if x['grupo']==group and x['ano_inicial']==start and x['ano_final']==end]
                valid=[x for x in selected if x[stat] is not None]
                sizes=[x['n_validos'] for x in selected]
                n=f'{min(sizes)}' if sizes and min(sizes)==max(sizes) else f'{min(sizes)}–{max(sizes)}' if sizes else '0'
                low=not sizes or min(sizes)<min_group
                label_n=f'{group_label}: n={n}'+(' *' if low else '')
                line,=ax.plot([x['ano'] for x in selected],[x[stat] if x[stat] is not None else np.nan for x in selected],color=COLORS[i],linewidth=2,label=label_n)
                if row==0 and col==0:handles.append(line)
            style(ax);calendar_axis(ax);ax.axhline(100,color='#777',ls=':',lw=1)
            ax.set_title(f'{start}–{end} · {label}',fontsize=11)
            ax.set_ylabel(f'Índice (base {start} = 100)')
            ax.set_xlabel('Ano');ax.set_xlim(start,end)
            ax.legend(fontsize=8,loc='best')
    fig.text(.02,.008,'Cadastro: novembro de 2026. Índice de cada município antes da agregação; pesos iguais. * N válido abaixo do limiar.\nCoorte com extremos válidos; N anual explicita eventuais observações intermediárias ausentes. Comparação nominal e retrospectiva, não causal.',fontsize=10)
    fig.tight_layout(rect=(0,.05,1,.955),h_pad=2)
    return save(fig,output,f'{geography}_{comparison}_indices_{indicator}',title,geography,comparison,'indices')


def sector_figure(c,output,geography,comparison,min_group):
    fig,axes=plt.subplots(4,2,figsize=(16,19));title=f'{GEOGRAPHIES[geography]} — crescimento nominal acumulado dos setores'
    fig.suptitle(title+'\n'+COMPARISONS[comparison],fontsize=16,y=.995)
    data=records(c,"SELECT * FROM resumo_taxas_completo WHERE geografia=? AND comparacao=? AND tipo_taxa='crescimento_acumulado' AND indicador NOT IN ('pib','pib_per_capita')",[geography,comparison])
    groups=GROUPS[comparison];positions=np.arange(len(groups));width=.18
    for row,(start,end) in enumerate(PERIODS[SECTORS[0]]):
        for col,(stat,label) in enumerate([('media','Média das taxas municipais'),('mediana','Mediana das taxas municipais')]):
            ax=axes[row,col];group_ns=[]
            for j,sector in enumerate(SECTORS):
                values=[]
                for group,_ in groups:
                    selected=next(x for x in data if x['grupo']==group and x['indicador']==sector and x['ano_inicial']==start and x['ano_final']==end)
                    values.append(selected[stat] if selected[stat] is not None else np.nan)
                ax.bar(positions+(j-1.5)*width,values,width,color=SECTOR_COLORS[j],label=INDICATORS[sector],zorder=3)
            for group,label_group in groups:
                ns=[x['n_validos'] for x in data if x['grupo']==group and x['ano_inicial']==start and x['ano_final']==end]
                n=f'{min(ns)}' if min(ns)==max(ns) else f'{min(ns)}–{max(ns)}'
                group_ns.append(textwrap.fill(label_group,17)+f'\nn={n}'+(' *' if min(ns)<min_group else ''))
            ax.set_xticks(positions,group_ns,fontsize=8)
            style(ax,True);ax.axhline(0,color='#777',lw=.8)
            ax.set_title(f'{start}–{end} · {label}',fontsize=11)
            ax.set_ylabel('Crescimento acumulado (%)\nescala simétrica logarítmica')
    handles,labels=axes[0,0].get_legend_handles_labels()
    fig.legend(handles,[textwrap.fill(x,30) for x in labels],loc='upper center',bbox_to_anchor=(.5,.955),ncol=4,frameon=False,fontsize=9)
    fig.text(.02,.008,'Taxas calculadas individualmente; sem ponderação e sem exclusão de extremos. N pode variar por setor/validade dos extremos.\n* N válido abaixo do limiar. Cadastro de 2026; valores nominais. A escala comprime extremos, mas não os remove.',fontsize=10)
    fig.tight_layout(rect=(0,.045,1,.91),h_pad=2)
    return save(fig,output,f'{geography}_{comparison}_crescimento_setores',title,geography,comparison,'setores')


def composition_figure(c,output,geography,comparison,min_group):
    fig,axes=plt.subplots(4,2,figsize=(15,17));title=f'{GEOGRAPHIES[geography]} — composição setorial do VAB municipal'
    fig.suptitle(title+'\n'+COMPARISONS[comparison],fontsize=16,y=.995)
    data=records(c,'SELECT * FROM resumos_composicao WHERE geografia=? AND comparacao=? ORDER BY ano',[geography,comparison])
    for row,sector in enumerate(SECTORS):
        for col,(stat,label) in enumerate([('media','Média das participações municipais'),('mediana','Mediana das participações municipais')]):
            ax=axes[row,col]
            for i,(group,group_label) in enumerate(GROUPS[comparison]):
                selected=[x for x in data if x['indicador']==sector and x['grupo']==group]
                valid=[x for x in selected if x[stat] is not None];n=selected[0]['n_validos'] if selected else 0
                ax.plot([x['ano'] for x in selected],[x[stat] if x[stat] is not None else np.nan for x in selected],color=COLORS[i],lw=2,label=f'{group_label}: n={n}'+(' *' if n<min_group else ''))
            style(ax);calendar_axis(ax);ax.set_xlim(2002,2021);ax.set_ylabel('Participação no VAB total (%)');ax.set_xlabel('Ano')
            ax.set_title(textwrap.fill(INDICATORS[sector]+' · '+label,65),fontsize=10)
            ax.legend(fontsize=8,loc='best')
    fig.text(.02,.008,'Coorte fixa com quatro setores e VAB total válidos em todos os anos 2002–2021; médias sem ponderação. * N abaixo do limiar.\nMedianas dos quatro setores não precisam somar 100%. Valores negativos são preservados. Classificação de 2026, retrospectiva e não causal.',fontsize=10)
    fig.tight_layout(rect=(0,.05,1,.955),h_pad=1.8)
    return save(fig,output,f'{geography}_{comparison}_composicao_setorial',title,geography,comparison,'composicao')


def boxplot_figure(c,output,geography,comparison,rate,min_group):
    data=records(c,'SELECT * FROM resumo_taxas_completo WHERE geografia=? AND comparacao=? AND tipo_taxa=?',[geography,comparison,rate])
    extreme_rows=records(c,'SELECT indicador,ano_inicial,ano_final,grupo,valor_taxa FROM valores_extremos WHERE geografia=? AND comparacao=? AND tipo_taxa=?',[geography,comparison,rate])
    extremes={}
    for r in extreme_rows:extremes.setdefault((r['indicador'],r['ano_inicial'],r['ano_final'],r['grupo']),[]).append(r['valor_taxa'])
    fig,axes=plt.subplots(6,4,figsize=(23,24));rate_label='Crescimento acumulado nominal (%)' if rate=='crescimento_acumulado' else 'CAGR nominal (% ao ano)'
    title=f'{GEOGRAPHIES[geography]} — distribuições municipais: '+rate_label
    fig.suptitle(title+'\n'+COMPARISONS[comparison],fontsize=17,y=.995)
    for row,(indicator,label) in enumerate(INDICATORS.items()):
        for col,(start,end) in enumerate(PERIODS[indicator]):
            ax=axes[row,col];stats=[];positions=[];ticklabels=[]
            for position,(group,group_label) in enumerate(GROUPS[comparison],1):
                s=next(x for x in data if x['indicador']==indicator and x['ano_inicial']==start and x['ano_final']==end and x['grupo']==group)
                ticklabels.append(textwrap.fill(group_label,13)+f'\nn={s["n_validos"]}'+(' *' if s['n_validos']<min_group else ''))
                if not s['n_validos']:continue
                positions.append(position)
                stats.append({'med':s['mediana'],'q1':s['p25'],'q3':s['p75'],
                    'whislo':s['bigode_inferior'],'whishi':s['bigode_superior'],
                    'fliers':extremes.get((indicator,start,end,group),[])})
            if stats:
                artists=ax.bxp(stats,positions=positions,patch_artist=True,widths=.55,manage_ticks=False,
                    medianprops={'color':'#111','lw':1.5},flierprops={'marker':'.','markersize':2,'alpha':.35,'markeredgecolor':'#722b49'})
                for patch,position in zip(artists['boxes'],positions):
                    patch.set_facecolor(COLORS[position-1]);patch.set_alpha(.55)
            ax.set_xticks(range(1,len(ticklabels)+1),ticklabels,fontsize=7)
            ax.set_xlim(.4,len(ticklabels)+.6);style(ax,True);ax.axhline(0,color='#777',lw=.7)
            ax.set_title(textwrap.fill(label,35)+f'\n{start}–{end}',fontsize=9)
            if col==0:ax.set_ylabel('%' if rate=='crescimento_acumulado' else '% ao ano')
    fig.text(.02,.008,'Escala simétrica logarítmica; nenhum extremo foi removido. Caixas: P25–P75; linha: mediana; pontos: Tukey 1,5 IQR (n≥4).\nCom n<4, bigodes abrangem todos os valores, sem classificação de extremos. * N válido abaixo do limiar; n=0 permanece sem caixa.\nCadastro de novembro de 2026; comparação retrospectiva nominal, sem ponderação e sem interpretação causal.',fontsize=11)
    fig.tight_layout(rect=(0,.06,1,.96),h_pad=2.2,w_pad=1.5)
    return save(fig,output,f'{geography}_{comparison}_boxplots_{rate}',title,geography,comparison,'boxplots')


def file_hash(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def render_job(arguments):
    import duckdb
    output,geography,comparison,min_group,fingerprint=arguments
    output=Path(output)
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'svg.fonttype':'none','axes.labelcolor':'#26372d','axes.titleweight':'bold'})
    c=duckdb.connect();c.execute('SET threads=1')
    for name,file in [('indices_agregados','indices_agregados'),('resumo_taxas_completo','resumos_crescimento'),('resumos_composicao','resumos_composicao'),('valores_extremos','valores_extremos_por_grupo')]:
        c.read_parquet(str(output/'tabelas'/(file+'.parquet'))).create_view(name)
    cache_path=output/'graficos'/('.cache_'+geography+'_'+comparison+'.json')
    try:cache=json.loads(cache_path.read_text(encoding='utf-8'))
    except (FileNotFoundError,json.JSONDecodeError):cache={}
    jobs=[('indices_pib',index_figure,('pib',)),('indices_pib_per_capita',index_figure,('pib_per_capita',)),
        ('crescimento_setores',sector_figure,()),('composicao_setorial',composition_figure,()),
        ('boxplots_crescimento_acumulado',boxplot_figure,('crescimento_acumulado',)),('boxplots_cagr',boxplot_figure,('cagr',))]
    figures=[]
    try:
        for name,function,extra in jobs:
            old=cache.get(name);valid=old and old.get('fingerprint')==fingerprint
            if valid:
                valid=all((output/old['figure'][ext]).exists() and file_hash(output/old['figure'][ext])==old[ext+'_sha256'] for ext in ['png','svg'])
            if valid:figure=old['figure']
            else:
                figure=function(c,output,geography,comparison,*extra,min_group)
                cache[name]={'fingerprint':fingerprint,'figure':figure,**{ext+'_sha256':file_hash(output/figure[ext]) for ext in ['png','svg']}}
                temporary=cache_path.with_suffix('.tmp')
                temporary.write_text(json.dumps(cache,ensure_ascii=False),encoding='utf-8')
                for attempt in range(6):
                    try:temporary.replace(cache_path);break
                    except PermissionError:
                        if attempt==5:raise
                        time.sleep(.25*(attempt+1))
            figures.append(figure)
        print(f'Gráficos concluídos: {GEOGRAPHIES[geography]}, comparação {comparison}.',flush=True)
        return figures
    finally:c.close()


def make_charts(c,output,min_group,source_hash,workers=3):
    if workers<1:raise ValueError('Número de processos gráficos deve ser positivo.')
    signature=f'{source_hash}:{file_hash(Path(__file__))}:{file_hash(Path(__file__).with_name("growth_analysis.py"))}:{min_group}:{matplotlib.__version__}:{np.__version__}'
    fingerprint=hashlib.sha256(signature.encode()).hexdigest()
    jobs=[(str(output),geo,comp,min_group,fingerprint) for geo in GEOGRAPHIES for comp in GROUPS]
    if workers==1:return [figure for job in jobs for figure in render_job(job)]
    figures=[]
    with ProcessPoolExecutor(max_workers=workers) as executor:
        for result in executor.map(render_job,jobs):figures.extend(result)
    return figures
