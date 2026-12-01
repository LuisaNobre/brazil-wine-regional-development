import {inTerritory} from './territory.mjs';
export function normalize(value) {
  return String(value ?? '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
}
export function filterFeatures(features, state) {
  const query = normalize(state.q).trim(), digits = query.replace(/\D/g, '');
  return features.filter(feature => {
    const p = feature.properties;
    if (!inTerritory(p,state.ufs)) return false;
    if (state.municipio && p.codigo_ibge !== state.municipio) return false;
    if (state.atividade && p.papel_vinho !== state.atividade) return false;
    if (state.unidade && p.matriz_filial !== state.unidade) return false;
    if (state.localizacao === 'pendente' && feature.geometry) return false;
    if (state.localizacao && state.localizacao !== 'pendente' && p.precisao !== state.localizacao) return false;
    return !query || normalize(`${p.nome} ${p.municipio} ${p.cnpj} ${p.cep}`).includes(query)
      || (digits.length >= 5 && /^[-./\d\s]+$/.test(query) && (p.cnpj.includes(digits) || p.cep.includes(digits)));
  });
}
export function summarize(features) {
  const municipalities = new Map(); let mapped = 0, primary = 0;
  for (const feature of features) {
    const p = feature.properties;
    if (feature.geometry) mapped++;
    if (p.papel_vinho === 'principal') primary++;
    const key = p.codigo_ibge || p.municipio_receita;
    if (!municipalities.has(key)) municipalities.set(key, {id: key, name: p.uf?`${p.municipio} · ${p.uf}`:p.municipio, count: 0});
    municipalities.get(key).count++;
  }
  return {total: features.length, mapped, pending: features.length-mapped, primary, secondary: features.length-primary, cities: municipalities.size,
    ranking: [...municipalities.values()].sort((a,b) => b.count-a.count || a.name.localeCompare(b.name, 'pt-BR'))};
}
