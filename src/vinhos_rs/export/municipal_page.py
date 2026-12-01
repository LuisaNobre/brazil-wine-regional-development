"""Integra indicadores por município, com fonte, período e unidade explícitos."""
from collections import Counter
from datetime import datetime, timezone
import csv
import hashlib
import json
from pathlib import Path
import sys

if not __package__:
    sys.path.insert(0,str(Path(__file__).resolve().parents[2]))


def number(raw, brazilian=False):
    if raw is None or str(raw).strip() in {'','-','...','NA','nan'}:
        return None
    value=str(raw).strip().replace('%','')
    if brazilian:
        value=value.replace('.','').replace(',','.')
    return float(value)


def run(root=Path.cwd()):
    from vinhos_rs.geography.brazil import references
    municipalities,_,_=references(root)
    records={str(m['id']):{'codigo_ibge':str(m['id']),'municipio':m['nome'],'uf':m['uf'],
        'receita_vinho':0,'sipeagro_vinho':0,'sipeagro_cantina':0,'sipeagro_produtor':0,'valores':{}} for m in municipalities}
    prefixes={code[:6]:code for code in records}
    if len(prefixes)!=len(records):raise ValueError('Código IBGE de seis dígitos ambíguo.')
    receita=json.loads((root/'site/public/data/fabricantes.geojson').read_text(encoding='utf-8'))['features']
    for feature in receita:
        code=feature['properties']['codigo_ibge']
        if code in records:records[code]['receita_vinho']+=1
    sipeagro=json.loads((root/'site/public/data/sipeagro.json').read_text(encoding='utf-8'))
    for r in sipeagro['records']:
        if not r['codigo_ibge']:continue
        target=records[r['codigo_ibge']]
        activities=r['atividades_por_categoria'].get('VINHO',[])
        target['sipeagro_vinho']+='VINHO' in r['categorias']
        target['sipeagro_cantina']+='CANTINA' in activities
        target['sipeagro_produtor']+='PRODUTOR OU ELABORADOR' in activities
    indicators={
        'turismo_peso':{'nome':'Participação do turismo no VA municipal','fonte':'DEE-RS · atividades turísticas','unidade':'%','anos':[],'nota':'Coluna PESO_VA_TOTAL. Não representa número de visitantes.'},
        'turismo_va':{'nome':'Valor adicionado das atividades turísticas','fonte':'DEE-RS · atividades turísticas','unidade':'valor na base','anos':[],'nota':'Coluna VA_ATIVIDADE_TURISTICA. Unidade monetária e tratamento de preços não estão documentados no CSV; comparação nominal exploratória.'},
        'idese':{'nome':'Idese','fonte':'Base Idese local','unidade':'índice','anos':[],'nota':'Somente TIPO_UNID = Municipio. Valores de regiões ou do estado não entram na comparação municipal.'},
        'idese_renda':{'nome':'Idese · bloco Renda','fonte':'Base Idese local','unidade':'índice','anos':[],'nota':'Coluna Cod_Variavel = Bloco_Renda.'},
        'idese_educacao':{'nome':'Idese · bloco Educação','fonte':'Base Idese local','unidade':'índice','anos':[],'nota':'Coluna Cod_Variavel = Bloco_Educacao.'},
        'idese_saude':{'nome':'Idese · bloco Saúde','fonte':'Base Idese local','unidade':'índice','anos':[],'nota':'Coluna Cod_Variavel = Bloco_Saude.'},
        'populacao':{'nome':'População na base Idese','fonte':'Base Idese local','unidade':'habitantes','anos':[],'nota':'Coluna Cod_Variavel = Pop; período conforme a base local.'},
        'emprego_total':{'nome':'Vínculos formais ativos · todos os setores','fonte':'RAIS · arquivo local em RAIS/2025','unidade':'vínculos','anos':['arquivo'],'nota':'Ativos em 31/12 por município do estabelecimento. Ano de referência não confirmado. São vínculos, não pessoas únicas.'},
        'emprego_vinho':{'nome':'Vínculos formais ativos · CNAE fabricação de vinho','fonte':'RAIS · arquivo local em RAIS/2025','unidade':'vínculos','anos':['arquivo'],'nota':'Ativos em 31/12 no CNAE 1112700. Ano de referência não confirmado. Não é emprego individual dos CNPJs mapeados.'},
    }
    quality={'turismo_arquivos':0,'turismo_arquivos_identicos_ignorados':0,'turismo_linhas_duplicadas_ignoradas':0,'turismo_linhas_unicas':0,'idese_linhas_municipais':0}
    seen_hashes,seen_rows=set(),{}
    for path in sorted((root/'dados/DEE-RS').glob('*.csv')):
        quality['turismo_arquivos']+=1
        digest=hashlib.sha256(path.read_bytes()).hexdigest()
        if digest in seen_hashes:
            quality['turismo_arquivos_identicos_ignorados']+=1;continue
        seen_hashes.add(digest)
        with path.open(encoding='utf-8-sig',newline='') as stream:
            for row in csv.DictReader(stream):
                code=prefixes.get(row['COD_IBGE_6D'].strip())
                if not code:raise ValueError('Município de turismo não relacionado ao IBGE.')
                year=str(int(row['ANO'])); key=(code,year)
                if key in seen_rows:
                    if seen_rows[key]!=row:raise ValueError('Dados de turismo conflitantes no mesmo município e ano.')
                    quality['turismo_linhas_duplicadas_ignoradas']+=1;continue
                seen_rows[key]=row;quality['turismo_linhas_unicas']+=1
                values=records[code]['valores']
                values.setdefault('turismo_peso',{})[year]=number(row['PESO_VA_TOTAL'],True)
                values.setdefault('turismo_va',{})[year]=number(row['VA_ATIVIDADE_TURISTICA'],True)
                records[code]['corede']=row['COREDE'];records[code]['regiao_funcional']=row['REGIAO_FUNCIONAL']
    variable_map={'Idese':'idese','Bloco_Renda':'idese_renda','Bloco_Educacao':'idese_educacao','Bloco_Saude':'idese_saude','Pop':'populacao'}
    with (root/'dados/idese/base_idese.csv').open(encoding='latin-1',newline='') as stream:
        for row in csv.DictReader(stream):
            if row['TIPO_UNID']!='Municipio' or row['Cod_Variavel'] not in variable_map:continue
            code=row['COD'];year=str(int(row['Ano']))
            if code not in records:raise ValueError('Município Idese não relacionado ao IBGE.')
            target=records[code]['valores'].setdefault(variable_map[row['Cod_Variavel']],{})
            value=number(row['VALOR'])
            if year in target:raise ValueError('Duplicidade de indicador Idese no mesmo município e ano.')
            target[year]=value;quality['idese_linhas_municipais']+=1
    rais=json.loads((root/'artifacts/municipios/rais.json').read_text(encoding='utf-8'))
    for code in records:
        for key in ['emprego_total','emprego_vinho']:
            if records[code]['uf'] in {'RS','SC','PR'}:
                records[code]['valores'][key]={'arquivo':rais[key].get(code,0)}
    for key,meta in indicators.items():
        meta['ufs_disponiveis']=['PR','RS','SC'] if key.startswith('emprego_') else ['RS']
    for indicator,meta in indicators.items():
        meta['anos']=sorted({year for r in records.values() for year in r['valores'].get(indicator,{})})
    from openpyxl import load_workbook
    pnud=load_workbook(root/'dados/PNUD/base_de_dados.xlsx',read_only=True,data_only=True)
    pnud_levels=Counter(row[1] for row in list(pnud['Base de Dados'].iter_rows(values_only=True))[1:]);pnud.close()
    result={'metadata':{'gerado_em_utc':datetime.now(timezone.utc).isoformat(),'total_municipios':len(records),
        'indicadores':indicators,'qualidade':quality,'rais':{'fonte':rais['fonte'],'ano_referencia':None,'qualidade':rais['qualidade']},
        'pnud':{'agregacoes':dict(pnud_levels),'incluido':False,'motivo':'Arquivo local contém Brasil, UFs e regiões metropolitanas/RIDEs; não há nível municipal.'},
        'sipeagro_localidades_nao_relacionadas':sipeagro['metadata']['sem_municipio_relacionado'],
        'nota':'Relações descritivas por município. Contagens cadastrais são retratos sem data de referência confirmada e não variam com o ano do indicador. Não demonstram impacto causal.'},'records':list(records.values())}
    target=root/'site/public/data/municipios-indicadores.json'
    target.write_text(json.dumps(result,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
    out=root/'artifacts/municipios/qualidade.json';out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(result['metadata'],ensure_ascii=False,indent=2),encoding='utf-8')
    print(f"Municípios: {len(records)}; turismo {quality['turismo_linhas_unicas']} observações; {quality['turismo_arquivos_identicos_ignorados']} arquivos idênticos ignorados.",flush=True)


if __name__=='__main__':run()
