"""Gera relatório e tabela auditável do cruzamento Receita × SIPEAGRO."""
import csv
from collections import Counter
import json
from pathlib import Path


def run(root=Path.cwd()):
    folder = root / 'artifacts/sipeagro'
    modern=root/'artifacts/processed/vinicolas_validacao.html'
    if modern.exists():
        print(f'Relatório nacional atual: {modern.relative_to(root)}. O relatório antigo foi preservado como histórico.')
        return
    cross = json.loads((folder/'cruzamento.json').read_text(encoding='utf-8'))
    summary = cross['resumo']
    lookup = json.loads((folder/'receita_categoria_vinho.json').read_text(encoding='utf-8'))
    broad = lookup['resumo']
    profiles = json.loads((folder/'consolidado.json').read_text(encoding='utf-8'))['perfis']
    receita = {r['cnpj']:r for r in json.loads((root/'artifacts/cnpj/wine_establishments.json').read_text(encoding='utf-8'))['records']}
    outside = {c:r for c,r in lookup['por_cnpj'].items() if r['uf']=='RS' and r['situacao_codigo']=='02' and r['cnae_principal']!='1112700' and '1112700' not in r['cnaes_secundarios']}
    outside_activities = Counter(a for c in outside for a in set(profiles[c]['atividades_vinho']))
    enriched_names = sum(not receita[c]['nome_fantasia'] and len(p['razoes_sociais'])==1 for c,p in cross['por_cnpj'].items())
    num = lambda n: f'{n:,}'.replace(',', '.')
    lines = ['# Cruzamento Receita Federal × SIPEAGRO', '',
        'O cruzamento identifica atividades informadas no SIPEAGRO por CNPJ completo. Não representa certificação de visitação, produção atual ou validade vigente do registro.', '',
        '## Fonte e unidade de contagem', '',
        f"Planilha local: `{summary['fonte']['arquivo']}`; {num(summary['linhas_nacionais'])} linhas nacionais, {num(summary['linhas_rs'])} linhas do RS. O cruzamento do mapa usa somente UF = RS no SIPEAGRO. São {num(summary['cnpjs_pj_rs'])} CNPJs válidos e distintos de pessoas jurídicas nesse recorte, considerando todas as bebidas.", '',
        f"O subconjunto com categoria **VINHO**, na legislação de vinhos e derivados, contém **{num(summary['cnpjs_categoria_vinho_rs'])} CNPJs** no RS. Desses, {num(summary['cnpjs_produtor_vinho_rs'])} têm atividade **PRODUTOR OU ELABORADOR**.", '',
        'A mesma pessoa jurídica aparece em várias linhas por categoria, atividade e registro. A coluna “Qtd. de estabelecimentos” não foi somada. As linhas foram consolidadas por CNPJ; repetições idênticas são removidas. Os dígitos verificadores dos CNPJs foram conferidos. Pessoas físicas são excluídas desta vinculação por CNPJ, sem exportação de CPF.', '',
        f"## Resultado nos {num(summary['base_mapa'])} CNPJs ativos do mapa", '',
        'Cada atividade é uma informação independente por CNPJ. Não se escolhe uma atividade prioritária nem se retiram cantinas que também sejam produtoras. As contagens abaixo se referem às linhas de categoria VINHO; um CNPJ pode aparecer em várias linhas da tabela.', '',
        '| Atividade no SIPEAGRO, categoria VINHO | CNPJs distintos |', '| --- | ---: |']
    for activity, count in sorted(summary['atividades_vinho_mapa'].items(),key=lambda item:(-item[1],item[0])):
        lines.append(f"| {activity} | {num(count)} |")
    lines += ['', f"São **{num(summary['correspondencias_cnpj_completo'])} correspondências exatas** com qualquer categoria SIPEAGRO e **{num(summary['categoria_vinho_mapa'])} com categoria VINHO**. A seleção de produção/vinificação reúne {num(summary['producao_vinificacao_mapa'])} CNPJs: produtor/elaborador, cantina ou posto de vinificação.", '',
        'Para marcar produção de vinho, categoria VINHO, legislação de vinhos e a atividade precisam ocorrer na mesma linha. Um importador de vinho que também produz cerveja não é classificado como produtor de vinho por combinar linhas independentes.', '',
        f"Há {num(summary['atividades_vinho_mapa'].get('CANTINA',0))} CNPJs com CANTINA, {num(summary['atividades_vinho_mapa'].get('PRODUTOR OU ELABORADOR',0))} com PRODUTOR OU ELABORADOR e {num(summary['cantina_e_produtor_vinho_mapa'])} com ambas. A soma das atividades não representa estabelecimentos distintos.", '',
        'O filtro permite marcar várias atividades: qualquer uma (união/OU) ou todas as selecionadas (interseção/E). O resultado combinado conta cada CNPJ completo uma única vez. As contagens individuais consideram os demais filtros, antes de aplicar a combinação de atividades. O escopo pode ser Categoria VINHO ou Todas as categorias de produto; os nomes da coluna Atividade são preservados sem juntar termos semelhantes automaticamente.', '',
        'O vínculo pelos oito primeiros dígitos identifica apenas outra unidade da mesma empresa. Ele não confirma registro da matriz ou filial consultada e não transfere nome, categoria ou atividade ao CNPJ sem correspondência exata. Ausência na planilha não permite classificar um estabelecimento como “não vinícola”.', '',
        '## Auditoria além do filtro CNAE original', '',
        f"Os {num(broad['sipeagro_pj_rs_categoria_vinho'])} CNPJs do SIPEAGRO com categoria VINHO foram procurados nos dez arquivos nacionais da Receita, sem exigir o CNAE 1112700. Foram localizados **{num(broad['localizados_receita'])}**, sem duplicatas, e **{num(broad['nao_localizados_receita'])} não foram localizados** nos arquivos disponíveis.", '',
        f"Entre os localizados há **{num(broad['ativos_rs'])} ativos no RS**: {num(broad['ativos_rs_com_cnae_vinho'])} já estão no mapa e **{num(broad['ativos_rs_sem_cnae_vinho'])} não declaram o CNAE de fabricação de vinho**, nem principal nem secundário.", '',
        f"Entre os ativos no RS fora do filtro CNAE, {num(outside_activities['PRODUTOR OU ELABORADOR'])} têm produtor/elaborador, {num(outside_activities['CANTINA'])} têm cantina e {num(outside_activities['POSTO DE VINIFICAÇÃO'])} têm posto de vinificação, com possíveis sobreposições. Esses CNPJs estão na auditoria, mas não foram adicionados automaticamente ao mapa: o universo de {num(summary['base_mapa'])} foi preservado para manter explícita a seleção original.", '',
        f"Situações cadastrais encontradas na Receita (código: quantidade): {broad['situacoes_receita']}. UFs encontradas: {broad['ufs_receita']}. Essa informação não determina a situação vigente do registro SIPEAGRO. “Não localizado” é ausência de correspondência nos arquivos locais e não comprova inexistência.", '',
        '## Localidades e nomes', '',
        f"A coluna Município do SIPEAGRO também contém distritos. **{num(summary['distritos_compativeis_mapa'])} diferenças de nome** foram reconhecidas como distritos compatíveis com o município da Receita pela lista do IBGE. Permanecem **{num(summary['municipios_divergentes_mapa'])} diferenças não equivalidas**, sinalizadas para revisão. A variante Tuiuti foi relacionada a Tuiuty exclusivamente dentro de Bento Gonçalves; não há aproximação genérica de nomes.", '',
        'Os endereços e pontos do mapa continuam sendo os da Receita, sem substituir o município por um distrito. CNPJs coincidentes não garantem que as bases descrevam o mesmo endereço no tempo, pois as datas de referência são desconhecidas.', '',
        f'A razão social do SIPEAGRO foi usada como nome de exibição em {num(enriched_names)} registros que não tinham nome fantasia na Receita. A fonte do nome aparece nos detalhes. Isso somente acontece com correspondência de CNPJ completo e razão social única.', '',
        '## Datas, situação e limitações', '',
        'A planilha tem 12 colunas: região, UF, município, pessoa física/jurídica, CPF/CNPJ, razão social, código de registro, atividade, legislação, classificação, categoria e quantidade de estabelecimentos. **Não há coluna de situação, validade ou data de concessão do registro**.', '',
        f"Os metadados internos do XLSX indicam criação em `{summary['fonte']['metadado_criacao_xlsx']}` e modificação em `{summary['fonte']['metadado_modificacao_xlsx']}`. São datas do arquivo, não confirmação da data de referência do cadastro. A base Receita também permanece sem data de referência confirmada. Logo, nenhum dos cruzamentos deve ser descrito como situação regulatória atual comprovada.", '',
        '## Reproduzir', '', '```powershell',
        'python -X utf8 src/vinhos_rs/ingestion/sipeagro.py',
        'python -X utf8 src/vinhos_rs/analysis/sipeagro_receita.py',
        'python -X utf8 src/vinhos_rs/analysis/sipeagro_report.py',
        'python -X utf8 src/vinhos_rs/geography/wine_map.py', '```', '',
        'Saídas locais em `artifacts/sipeagro/`: consolidação por CNPJ, cruzamento do universo do mapa, auditoria de todos os CNPJs da categoria VINHO e `cruzamento-mapa.csv`. O mapa e seu gráfico anual respondem às atividades selecionadas e à regra de combinação. CNPJs fora do universo original ficam apenas na auditoria.', '',
        'Fontes: [catálogo SIPEAGRO/MAPA](https://dados.agricultura.gov.br/dataset/sipeagro), [distritos do RS/IBGE](https://servicodados.ibge.gov.br/api/v1/localidades/estados/43/distritos), [leiaute da Receita Federal](https://www.gov.br/receitafederal/dados/cnpj-metadados.pdf).', '']
    target = root/'docs/sipeagro-cruzamento.md'
    target.write_text('\n'.join(lines),encoding='utf-8')
    fields = ['cnpj','nome_fantasia_receita','municipio_receita','correspondencia','categoria_vinho','atividades_sipeagro','atividades_vinho','registros_sipeagro','razao_social_sipeagro','municipios_sipeagro','distrito_compativel','localidade_revisar']
    with (folder/'cruzamento-mapa.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        writer = csv.DictWriter(stream,fieldnames=fields,delimiter=';')
        writer.writeheader()
        for cnpj,p in sorted(cross['por_cnpj'].items()):
            r=receita[cnpj]
            writer.writerow({'cnpj':cnpj, 'nome_fantasia_receita':r['nome_fantasia'],
                'municipio_receita':r['municipio'], 'atividades_sipeagro':' | '.join(p['atividades']),
                'correspondencia':p['tipo_correspondencia'], 'categoria_vinho':p['categoria_vinho'],
                'atividades_vinho':' | '.join(p['atividades_vinho']), 'registros_sipeagro':' | '.join(p['registros']),
                'razao_social_sipeagro':' | '.join(p['razoes_sociais']), 'municipios_sipeagro':' | '.join(p['municipios']),
                'distrito_compativel':p['distrito_compativel'], 'localidade_revisar':p['municipio_divergente']})
    print(target,flush=True)


if __name__ == '__main__':
    run()
