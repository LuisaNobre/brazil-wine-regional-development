"""Consolida os agregados do diagnóstico em um relatório Markdown local."""
import json
from pathlib import Path


def run(root=Path.cwd()):
    folder = root / 'artifacts/cnpj'
    modern=root/'artifacts/processed/vinicolas_validacao.html'
    if not (folder/'diagnostico.json').exists() and modern.exists():
        print(f'Os agregados antigos foram arquivados. Relatório atual: {modern.relative_to(root)}')
        return
    def load(name):
        return json.loads((folder / name).read_text(encoding='utf-8'))
    summary = load('diagnostico.json')
    wine = load('fabricacao_vinho.json')
    number = lambda n: f'{n:,}'.replace(',', '.')
    lines = ['# Diagnóstico inicial do CNPJ — Rio Grande do Sul', '',
        f"Leitura completa de {len(summary['arquivos'])} arquivos de estabelecimentos.", '',
        f"- Registros nos arquivos nacionais: **{number(summary['total_registros'])}**.",
        f"- Registros no RS: **{number(summary['rs_registros'])}**.",
        f"- Registros ativos no RS: **{number(summary['rs_ativos'])}**.",
        f"- Códigos municipais observados no RS: **{number(summary['municipios_rs_no_cadastro'])}**.", '',
        'As contagens são de registros, sem verificação de duplicidade de CNPJ entre arquivos. A data de referência da base ainda não foi identificada.', '',
        '## Situação cadastral no RS', '', '| Código | Situação | Registros |', '| --- | --- | ---: |']
    labels = {'01':'Nula','02':'Ativa','03':'Suspensa','04':'Inapta','08':'Baixada'}
    for code, count in sorted(summary['situacao_rs'].items()):
        lines.append(f'| {code} | {labels.get(code, "Não reconhecida")} | {number(count)} |')
    for code, title in [('1112700','Fabricação de vinho')]:
        active = [r for r in wine if r['cnae']==code and r['situacao']=='02']
        main = sum(r['registros'] for r in active if r['papel']=='principal')
        extra = sum(r['registros'] for r in active if r['papel']=='secundario_apenas')
        lines += ['',f'## {title} — CNAE {code}', '',
            f'Registros ativos: **{number(main)}** com atividade principal e **{number(extra)}** somente como secundária; **{number(main+extra)}** no conjunto.', '',
            '| Município (código Receita) | Principal | Somente secundária | Total |', '| --- | ---: | ---: | ---: |']
        groups = {}
        for r in active:
            key=(r['municipio_receita'],r['municipio'])
            g=groups.setdefault(key,{'principal':0,'secundario_apenas':0})
            g[r['papel']]+=r['registros']
        ranking=sorted(groups.items(),key=lambda item:(-sum(item[1].values()),item[0][0]))
        for (municipality,name),g in ranking[:20]:
            lines.append(f"| {name or 'Sem correspondência'} ({municipality}) | {number(g['principal'])} | {number(g['secundario_apenas'])} | {number(sum(g.values()))} |")
        if ranking and main+extra:
            top5=sum(sum(g.values()) for _,g in ranking[:5])
            share = f'{top5/(main+extra):.1%}'.replace('.', ',')
            lines += ['',f'Os cinco primeiros municípios concentram {share} dos registros ativos deste recorte.']
    lines += ['', '## Qualidade e limites', '',f"Linhas fora do leiaute: {sum(f['linhas_fora_layout'] for f in summary['arquivos'])}.", '', '| Verificação no RS | Registros sinalizados |', '| --- | ---: |']
    for key,value in sorted(summary['qualidade_rs'].items()):
        lines.append(f'| {key} | {number(value)} |')
    lines += ['', 'As verificações de CNPJ e CEP avaliam o formato, não dígitos verificadores ou existência do endereço. Um registro pode ter mais de um problema. Zero ocorrências não garante qualidade integral.', '',
        'CNAE cadastrado não comprova produção efetiva nem abertura à visitação. O recorte inicial contempla fabricação de vinho; cultivo de uva e comércio de bebidas exigem classificações próprias.', '',
        'O município é identificado pela tabela da Receita; mapas exigem correspondência validada com o IBGE. Coortes de abertura não representam uma série histórica do estoque ativo. O cadastro, isoladamente, não estima impacto no turismo ou no desenvolvimento.', '',
        'Metodologia: `docs/cnpj.md`. Leiaute: https://www.gov.br/receitafederal/dados/cnpj-metadados.pdf', '']
    target = root / 'docs/cnpj-diagnostico.md'
    target.write_text('\n'.join(lines), encoding='utf-8')
    print(target)


if __name__ == '__main__':
    run()
