"""Exporta apenas o recorte social disponível para a página inicial, sem rede."""
from pathlib import Path
from html import escape
import json
import math
import openpyxl

ROOT = Path(__file__).resolve().parents[3]
SITE = ROOT / 'site'
DATA = SITE / 'public/data/analise-economica'
DIMENSIONS = {
    'NC': 'Necessidade de cuidados',
    'DPI': 'Desenvolvimento na primeira infância',
    'DCA': 'Desenvolvimento de crianças e adolescentes',
    'TQA': 'Trabalho e qualificação de adultos',
    'DR': 'Disponibilidade de recursos',
    'CH': 'Condições habitacionais',
}
CAPITALS = {'RS': '4314902', 'SC': '4205407', 'SP': '3550308', 'ES': '3205309'}


def state_means(records, geography, columns):
    result = {}
    for uf, capital in CAPITALS.items():
        result[uf] = {}
        for mode in ['completo', 'sem_capital']:
            codes = [str(r['id']) for r in geography if r['regiao-imediata']['regiao-intermediaria']['UF']['sigla'] == uf
                     and (mode == 'completo' or str(r['id']) != capital)]
            indices, coverage = {}, {}
            for key in columns:
                valid = [records[c][key] for c in codes if c in records and records[c][key] is not None]
                indices[key] = math.fsum(valid)/len(valid) if valid else None
                coverage[key] = {'validos': len(valid), 'total': len(codes)}
            result[uf][mode] = {'indices': indices, 'cobertura': coverage}
    return result


def number(value):
    return '—' if value is None else f'{value:.3f}'.replace('.', ',')


def export():
    # Referência e origem confirmadas pela usuária: outubro/2026, paineis.mds.gov.br.
    sources = list((ROOT / 'dados/CadastroUnicoMDS').glob('*.xlsx'))
    if len(sources) != 1:
        raise ValueError('É necessário identificar inequivocamente a tabela municipal do IVCAD.')
    workbook = openpyxl.load_workbook(sources[0], read_only=True, data_only=True)
    source_rows = iter(workbook.active.values)
    headers = list(next(source_rows))
    columns = {key: headers.index(key) for key in ['IVCAD', *DIMENSIONS]}
    records = {}
    for row in source_rows:
        code = str(row[0]).strip()
        if code in records:
            raise ValueError('Código municipal duplicado: ' + code)
        values = {}
        for key, index in columns.items():
            value = row[index]
            if value in ('-', '—', ''):
                value = None
            if value is not None and (not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 <= value <= 1):
                raise ValueError('Índice fora da escala: ' + code + '/' + key)
            values[key] = value
        records[code] = values
    workbook.close()
    polos = json.loads((DATA / 'perfis-emprego-2025.json').read_text(encoding='utf-8'))['municipios']
    if len(polos) != 14 or len({r['codigo_ibge'] for r in polos}) != 14:
        raise ValueError('Recorte deve conter exatamente os mesmos 14 polos.')
    rows = [{'codigo_ibge': r['codigo_ibge'], 'municipio': r['municipio'], 'uf': r['uf'],
             'indices': records.get(r['codigo_ibge'], {key: None for key in columns})} for r in polos]
    geography = json.loads((ROOT/'artifacts/geography/municipios_ibge_br.json').read_text(encoding='utf-8'))
    states = state_means(records, geography, columns)
    payload = {'fonte': 'Ministério do Desenvolvimento e Assistência Social, Família e Combate à Fome — IVCAD',
               'competencia': '202610', 'origem': 'https://paineis.mds.gov.br', 'referencia_confirmada_por': 'usuaria', 'referencia_estadual_validada': False, 'serie_historica_disponivel': False,
               'dimensoes': DIMENSIONS, 'municipios': rows, 'estados': states,
               'metodo_referencia_estadual': 'Média aritmética simples dos índices municipais válidos, com igual peso por município; não é o IVCAD oficial estadual.'}
    (DATA / 'desenvolvimento-social-polos.json').write_text(json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')
    valid = [r for r in rows if r['indices']['IVCAD'] is not None]
    if not valid:
        raise ValueError('Nenhum índice válido no recorte.')
    lowest = min(valid, key=lambda r: r['indices']['IVCAD'])
    highest = max(valid, key=lambda r: r['indices']['IVCAD'])
    missing = [r['municipio'] for r in rows if r['indices']['IVCAD'] is None]
    coverage = f'{len(valid)} dos 14 polos têm IVCAD informado.'
    if missing:
        coverage += ' Sem informação: ' + ', '.join(escape(name) for name in missing) + '.'
    findings = []
    for key in ['TQA', 'DR', 'CH']:
        available = [r for r in rows if r['indices'][key] is not None]
        a, b = min(available, key=lambda r: r['indices'][key]), max(available, key=lambda r: r['indices'][key])
        below = {mode: sum(r['indices'][key] < states[r['uf']][mode]['indices'][key] for r in available if states[r['uf']][mode]['indices'][key] is not None) for mode in ['completo','sem_capital']}
        findings.append(f'<p><strong>{escape(DIMENSIONS[key])}.</strong> {below["completo"]} dos {len(available)} polos com informação ficam abaixo da média dos índices municipais do próprio estado; {below["sem_capital"]} ficam abaixo da referência sem a capital. O índice varia de {number(a["indices"][key])}, em {escape(a["municipio"])}, a {number(b["indices"][key])}, em {escape(b["municipio"])}. Valores menores indicam menor vulnerabilidade nessa dimensão entre as famílias abrangidas.</p>')
    options = ''.join(f'<option value="{key}">{escape(label)}</option>' for key, label in {'IVCAD': 'IVCAD geral', **DIMENSIONS}.items())
    cities = '<option value="mean">Média dos polos disponíveis</option>' + ''.join(f'<option value="{r["codigo_ibge"]}">{escape(r["municipio"])} · {r["uf"]}</option>' for r in rows)
    heat_rows, detail_rows = [], []
    for row in rows:
        name = escape(row['municipio']) + ' · ' + row['uf']
        cells = []
        for key in DIMENSIONS:
            value = row['indices'][key]
            color = '#f1edf0' if value is None else f'rgb({round(250-130*value)}, {round(247-204*value)}, {round(249-176*value)})'
            cells.append(f'<td style="background:{color};color:{"#fff" if value is not None and value > .6 else "#302c31"}" title="{escape(DIMENSIONS[key])}: {number(value)}">{number(value)}</td>')
        heat_rows.append(f'<tr><th scope="row">{name}</th>{"".join(cells)}</tr>')
        detail_rows.append(f'<tr><th scope="row">{name}</th>' + ''.join(f'<td class="numeric">{number(row["indices"][key])}</td>' for key in ['IVCAD', *DIMENSIONS]) + '</tr>')
    averages = {}
    for key in columns:
        values = [r['indices'][key] for r in rows if r['indices'][key] is not None]
        averages[key] = sum(values)/len(values) if values else None
    mean_label = f'Média simples dos polos disponíveis (n={len(valid)}/14)'
    detail_rows.append('<tr><th scope="row">' + mean_label + '</th>' + ''.join(f'<td class="numeric">{number(averages[key])}</td>' for key in ['IVCAD',*DIMENSIONS]) + '</tr>')
    heat_rows.append('<tr><th scope="row">' + mean_label + '</th>' + ''.join(f'<td>{number(averages[key])}</td>' for key in DIMENSIONS) + '</tr>')
    state_rows = []
    for uf, modes in states.items():
        for mode, record in modes.items():
            label = uf + (' · todos os municípios' if mode == 'completo' else ' · sem a capital')
            cells = ''.join(f'<td class="numeric">{number(record["indices"][key])} <small>(n={record["cobertura"][key]["validos"]}/{record["cobertura"][key]["total"]})</small></td>' for key in ['IVCAD',*DIMENSIONS])
            state_rows.append('<tr><th scope="row">'+label+'</th>'+cells+'</tr>')
    state_table = '<div class="social-table-scroll" tabindex="0" role="region" aria-label="Médias municipais estaduais do IVCAD"><table class="report-table"><caption>Médias simples dos municípios por estado · outubro de 2026 · n = municípios válidos / total do recorte</caption><thead><tr><th scope="col">Referência</th>'+''.join(f'<th scope="col">{key}</th>' for key in ['IVCAD',*DIMENSIONS])+'</tr></thead><tbody>'+''.join(state_rows)+'</tbody></table></div>'
    html = f'''    <section id="desenvolvimento-social" class="report-section" aria-labelledby="social-title">
      <h2 id="social-title">Desenvolvimento social, pobreza e vulnerabilidade nos territórios vitivinícolas</h2>
      <p class="prose">O dinamismo produtivo e as oportunidades de emprego não descrevem, por si, as condições de vida de todas as famílias. Nos mesmos 14 polos, o IVCAD permite observar vulnerabilidades que podem coexistir com a atividade econômica, especialmente nas condições de trabalho, no acesso à renda e na habitação.</p>
      <p class="analysis-note"><strong>IVCAD: outubro de 2026. Apenas um retrato disponível, sem série histórica.</strong> Os polos são comparados com a média dos índices municipais do próprio estado, com e sem a capital. Essas referências descrevem diferenças territoriais, sem demonstrar evolução no tempo ou efeito da atividade econômica. O Bolsa Família tem período e critérios de comparação próprios, indicados abaixo.</p>
      <h3>Pobreza registrada e abrangência do Bolsa Família</h3>
      <p class="prose">Não há observações históricas validadas disponíveis para comparar a pobreza, a extrema pobreza, a baixa renda, a inscrição no Cadastro Único ou a cobertura do Bolsa Família nos polos e em seus estados. Assim, ainda não é possível avaliar se a pobreza registrada diminuiu mais rapidamente nesses territórios ou se a abrangência do benefício é relativamente menor.</p>
      <p class="figure-source">As proporções exigem contagens de pessoas e estimativas populacionais anuais compatíveis do IBGE. O Cadastro Único identifica administrativamente a população cadastrada; não estima a taxa efetiva de pobreza municipal. As faixas de renda mudam ao longo do tempo, e pobreza e extrema pobreza podem ser recortes sobrepostos conforme a definição. A passagem do Bolsa Família ao Auxílio Brasil, em novembro de 2021, e a retomada do Bolsa Família, em março de 2023, também exigem cautela: menor cobertura pode refletir regras e procedimentos cadastrais, sem significar menor pobreza.</p>
      <h3>Vulnerabilidade multidimensional nos 14 polos</h3>
      <p class="figure-source">{coverage} Ausência de informação não significa ausência de vulnerabilidade.</p>
      <p class="figure-source">A média simples dá o mesmo peso a cada município com informação válida, sem substituir ausências por zero. É uma referência descritiva dos polos disponíveis, não o índice conjunto de suas famílias nem uma referência estadual.</p>
      <p class="prose">O IVCAD varia entre 0 e 1: quanto mais próximo de 1, maior a vulnerabilidade. Entre os polos, o menor índice observado é o de <strong>{escape(lowest['municipio'])} ({number(lowest['indices']['IVCAD'])})</strong>, e o maior é o de <strong>{escape(highest['municipio'])} ({number(highest['indices']['IVCAD'])})</strong>. A diversidade dos resultados recomenda olhar cada dimensão, além do índice geral.</p>
      <p class="figure-source">Fonte: Ministério do Desenvolvimento e Assistência Social, Família e Combate à Fome — IVCAD. <a href="https://www.gov.br/mds/pt-br/orgaos/SAGICAD/dados-e-ferramentas-informacionais/ivcad/ivcad">Escala e dimensões oficiais</a>. O índice caracteriza as famílias abrangidas pelo cálculo, não toda a população municipal. Referência: outubro de 2026. Fonte dos dados: <a href="https://paineis.mds.gov.br">paineis.mds.gov.br</a>. Os totais gerais de famílias cadastradas não foram usados como pesos para calcular índices estaduais, pois não identificam necessariamente a população de referência do IVCAD.</p>
      <figure class="social-figure"><figcaption><h4>Os polos em perspectiva</h4><p>Todos os 14 municípios · escala fixa de 0 a 1</p></figcaption><label class="social-control" for="social-indicator">Indicador<select id="social-indicator">{options}</select></label><div id="social-overview"></div><p id="social-overview-reading" class="figure-source" aria-live="polite"></p></figure>
      <p class="analysis-note">Referências estaduais: média aritmética dos índices dos municípios com informação válida, com igual peso por município. A segunda média exclui a capital. Ausências ficam fora do cálculo, sem substituição por zero. Essas referências não são o IVCAD oficial do conjunto das famílias do estado. A cobertura de cada indicador está na tabela abaixo.</p>
      {state_table}
      <h4>As dimensões da vulnerabilidade</h4>
      <p class="figure-source">NC: cuidados; DPI: primeira infância; DCA: crianças e adolescentes; TQA: trabalho e qualificação; DR: recursos; CH: habitação. A cor usa a escala oficial de 0 a 1, sem normalização por coluna: tons mais escuros indicam maior vulnerabilidade. Ausências aparecem como travessão.</p>
      <div class="social-table-scroll" tabindex="0" role="region" aria-label="Mapa de calor das dimensões de vulnerabilidade"><table class="report-table social-heat"><caption>IVCAD · seis dimensões · outubro de 2026</caption><thead><tr><th scope="col">Município</th>{''.join(f'<th scope="col" title="{escape(label)}">{key}</th>' for key,label in DIMENSIONS.items())}</tr></thead><tbody>{''.join(heat_rows)}</tbody></table></div>
      <figure class="social-figure"><figcaption><h4>Perfil de vulnerabilidade de cada polo</h4><p>Seis dimensões · escala fixa de 0 a 1</p></figcaption><label class="social-control" for="social-city">Município<select id="social-city">{cities}</select></label><div id="social-dimensions"></div><p id="social-dimensions-reading" class="figure-source" aria-live="polite"></p></figure>
      <div class="prose">{''.join(findings)}<p>Essas diferenças mostram que os polos não compartilham um perfil social uniforme. O retrato social de outubro de 2026 e as trajetórias anteriores de PIB e emprego têm períodos e populações de referência distintos; sua justaposição não demonstra que maior dinamismo veio acompanhado de melhora social. Também não é possível avaliar uma trajetória de redução da vulnerabilidade sem observações comparáveis no tempo.</p></div>
      <div class="social-table-scroll" tabindex="0" role="region" aria-label="Tabela detalhada de vulnerabilidade"><table class="report-table"><caption>Índices municipais · escala de 0 a 1 · outubro de 2026</caption><thead><tr><th scope="col">Município</th>{''.join(f'<th scope="col">{key}</th>' for key in ['IVCAD',*DIMENSIONS])}</tr></thead><tbody>{''.join(detail_rows)}</tbody></table></div>
      <p class="analysis-note">Não há série histórica comparável disponível para o IVCAD e suas dimensões. Ausências não foram substituídas por zero, e não houve interpolação. As comparações são exploratórias e descritivas; não atribuem os resultados à vitivinicultura ou ao enoturismo.</p>
      <noscript><p>O mapa de calor e a tabela detalhada permanecem disponíveis. Ative JavaScript para selecionar os indicadores e o município nos gráficos.</p></noscript><p id="social-error" role="alert" hidden></p>
    </section>'''
    # Preservar o bloco do benefício quando a seção IVCAD for exportada novamente.
    benefit = SITE / 'content/bolsa-familia-territorios.html'
    if benefit.exists():
        a = html.index('<h3>Pobreza registrada e abrangência do Bolsa Família</h3>')
        b = html.index('<h3>Vulnerabilidade multidimensional', a)
        html = html[:a] + '<!-- inicio:bolsa-familia-territorios -->' + benefit.read_text(encoding='utf-8') + '<!-- fim:bolsa-familia-territorios -->\n      <p class="figure-source">As séries de pobreza, extrema pobreza e baixa renda do Cadastro Único permanecem indisponíveis para comparação.</p>\n      ' + html[b:]
    (SITE / 'content/desenvolvimento-social.html').write_text(html, encoding='utf-8')
    page = (SITE / 'index.html').read_text(encoding='utf-8')
    start, end = '<!-- inicio:desenvolvimento-social -->', '<!-- fim:desenvolvimento-social -->'
    if start in page:
        a, b = page.index(start), page.index(end) + len(end)
        page = page[:a] + start + '\n' + html + '\n' + end + page[b:]
    else:
        page = page.replace('  </main>', start + '\n' + html + '\n' + end + '\n  </main>')
    if 'src/social-development.js' not in page:
        page = page.replace('</head>', '  <link rel="stylesheet" href="./src/social-development.css">\n  <script type="module" src="./src/social-development.js"></script>\n</head>')
    if 'href="#desenvolvimento-social"' not in page:
        page = page.replace('<a href="#emprego">Turismo e emprego</a>', '<a href="#emprego">Turismo e emprego</a><a href="#desenvolvimento-social">Desenvolvimento social</a>')
    (SITE / 'index.html').write_text(page, encoding='utf-8')
    print(f'Seção social: {len(rows)} polos; {len(valid)} IVCAD válidos; outubro de 2026; médias municipais de quatro estados, com e sem capital.')


if __name__ == '__main__':
    export()
