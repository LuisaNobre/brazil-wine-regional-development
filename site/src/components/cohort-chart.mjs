import {openingCohorts} from '../state/cohorts.mjs';

const ns = 'http://www.w3.org/2000/svg';
const fmt = n => new Intl.NumberFormat('pt-BR').format(n);
function svgNode(tag, attributes = {}, text) {
  const element = document.createElementNS(ns, tag);
  for (const [key, value] of Object.entries(attributes)) element.setAttribute(key, value);
  if (text !== undefined) element.textContent = text;
  return element;
}

export function renderCohortChart(features) {
  const container = document.getElementById('cohort-chart');
  const summary = document.getElementById('cohort-summary');
  const highlight = document.getElementById('cohort-highlight');
  const body = document.getElementById('cohort-table-body');
  container.replaceChildren(); body.replaceChildren();
  let result;
  try { result = openingCohorts(features); }
  catch (error) {
    summary.textContent = error.message;
    highlight.textContent = 'Gráfico não exibido para evitar contagens incorretas.';
    return;
  }
  const {series, uniqueCount, counted, missingDates, duplicates, minYear, maxYear} = result;
  summary.textContent = `${fmt(counted)} CNPJs únicos com data válida, de ${fmt(uniqueCount)} ativos nos filtros atuais.${counted ? ` Anos registrados: ${minYear} a ${maxYear}.` : ''}${missingDates ? ` ${fmt(missingDates)} sem data válida, fora das barras.` : ''}${duplicates ? ` ${fmt(duplicates)} repetições de CNPJ removidas.` : ''}`;
  highlight.textContent = counted ? 'Passe o cursor ou use Tab nas barras para consultar o valor de cada ano.' : 'Nenhum estabelecimento ativo com data válida nos filtros atuais.';
  if (!series.length) return;

  const width = Math.max(720, series.length * 15 + 110), height = 370;
  const margin = {top: 34, right: 26, bottom: 68, left: 66};
  const plotWidth = width - margin.left - margin.right, plotHeight = height - margin.top - margin.bottom;
  const highest = Math.max(...series.map(row => row.count));
  const magnitude = 10 ** Math.floor(Math.log10(Math.max(1, highest / 5)));
  const step = [1, 2, 5, 10].map(n => n * magnitude).find(n => n >= highest / 5);
  const upper = Math.max(step, Math.ceil(highest / step) * step);
  const svg = svgNode('svg', {viewBox: `0 0 ${width} ${height}`, role: 'group', 'aria-labelledby': 'cohort-svg-title cohort-svg-description', class: 'cohort-svg'});
  svg.append(svgNode('title', {id: 'cohort-svg-title'}, 'Ano de início de atividade dos estabelecimentos ativos'),
    svgNode('desc', {id: 'cohort-svg-description'}, 'Eixo horizontal: ano de início cadastral. Eixo vertical: quantidade de CNPJs completos distintos. A tabela abaixo contém os mesmos valores.'));
  for (let value = 0; value <= upper; value += step) {
    const y = margin.top + plotHeight * (1 - value / upper);
    svg.append(svgNode('line', {x1: margin.left, x2: width - margin.right, y1: y, y2: y, class: 'cohort-grid'}),
      svgNode('text', {x: margin.left - 12, y: y + 5, 'text-anchor': 'end', class: 'cohort-axis'}, fmt(value)));
  }
  svg.append(svgNode('text', {x: margin.left, y: 17, class: 'cohort-axis-title'}, 'CNPJs distintos'));
  const band = plotWidth / series.length;
  for (const [index, row] of series.entries()) {
    const x = margin.left + band * (index + .12), barWidth = band * .76;
    const barHeight = plotHeight * row.count / upper;
    const label = `${row.year}: ${fmt(row.count)} ${row.count === 1 ? 'CNPJ ativo iniciou' : 'CNPJs ativos iniciaram'} atividade nesse ano.`;
    const group = svgNode('g', {class: 'cohort-year'});
    // A área transparente dá acesso também aos anos com zero e às barras pequenas.
    const hit = svgNode('rect', {x: margin.left + band * index, y: margin.top, width: band, height: plotHeight, fill: 'transparent', tabindex: '0', role: 'img', 'aria-label': label, class: 'cohort-hit'});
    hit.append(svgNode('title', {}, label));
    const bar = svgNode('rect', {x, y: margin.top + plotHeight - barHeight, width: barWidth, height: barHeight, class: 'cohort-bar', 'data-year': row.year, 'data-count': row.count});
    group.append(bar, hit);
    group.addEventListener('pointerenter', () => { highlight.textContent = label; });
    hit.addEventListener('focus', () => { highlight.textContent = label; });
    svg.append(group);
    const endpoint = index === 0 || index === series.length - 1;
    const interval = series.length > 100 ? 10 : series.length > 20 ? 5 : series.length > 10 ? 2 : 1;
    if (endpoint || (row.year % interval === 0 && index >= 3 && index < series.length - 3)) {
      svg.append(svgNode('text', {x: x + barWidth / 2, y: margin.top + plotHeight + 25, 'text-anchor': 'middle', class: 'cohort-axis'}, String(row.year)));
    }
    const tr = document.createElement('tr');
    const year = document.createElement('th'); year.scope = 'row'; year.textContent = row.year;
    const count = document.createElement('td'); count.textContent = fmt(row.count);
    tr.append(year, count); body.append(tr);
  }
  svg.append(svgNode('text', {x: margin.left + plotWidth / 2, y: height - 12, 'text-anchor': 'middle', class: 'cohort-axis-title'}, 'Ano de início de atividade registrado no CNPJ'));
  container.append(svg);
}
