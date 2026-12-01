// Distribuição do início de atividade de estabelecimentos ativos, por CNPJ completo.
export function activityYear(raw) {
  if (typeof raw !== 'string' || !/^\d{8}$/.test(raw)) return null;
  const year = Number(raw.slice(0, 4)), month = Number(raw.slice(4, 6)), day = Number(raw.slice(6, 8));
  if (year < 1 || month < 1 || month > 12 || day < 1) return null;
  const leap = year % 4 === 0 && (year % 100 !== 0 || year % 400 === 0);
  const days = [31, leap ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
  return day <= days[month - 1] ? year : null;
}

export function openingCohorts(features) {
  const unique = new Map();
  let duplicates = 0;
  for (const feature of features) {
    const p = feature.properties;
    if (p.situacao_codigo !== '02') continue;
    const key = String(p.cnpj ?? '').replace(/\D/g, '');
    if (key.length !== 14) throw new Error('CNPJ completo ausente ou inválido no gráfico de início de atividade.');
    if (unique.has(key)) {
      const previous = unique.get(key);
      if (previous.inicio_atividade !== p.inicio_atividade) {
        throw new Error('CNPJ repetido com datas de início conflitantes. Revise os dados antes de exibir o gráfico.');
      }
      duplicates++;
    } else unique.set(key, p);
  }
  const counts = new Map();
  let missingDates = 0;
  for (const p of unique.values()) {
    const year = activityYear(p.inicio_atividade);
    if (year === null) { missingDates++; continue; }
    counts.set(year, (counts.get(year) ?? 0) + 1);
  }
  const years = [...counts.keys()].sort((a, b) => a - b);
  const minYear = years[0] ?? null, maxYear = years.at(-1) ?? null;
  const series = [];
  if (minYear !== null) {
    for (let year = minYear; year <= maxYear; year++) series.push({year, count: counts.get(year) ?? 0});
  }
  return {series, uniqueCount: unique.size, counted: unique.size - missingDates, missingDates, duplicates, minYear, maxYear};
}
