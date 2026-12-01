import {normalize} from '../components/ui.mjs';
import {inTerritory} from './territory.mjs';
export function activitiesFor(record,category){return category==='*'?record.atividades:record.atividades_por_categoria[category]||[];}
export function filterSipeagro(records,state){
 const query=normalize(state.q).trim(),digits=query.replace(/\D/g,'');
 return records.filter(r=>{
  if(!inTerritory(r,state.ufs))return false;
  if(state.categoria!=='*'&&!r.categorias.includes(state.categoria||'VINHO'))return false;
  if(state.municipio==='__sem_municipio'&&r.codigo_ibge)return false;
  if(state.municipio&&state.municipio!=='__sem_municipio'&&r.codigo_ibge!==state.municipio)return false;
  const selected=[...new Set(state.atividades||[])],declared=new Set(activitiesFor(r,state.categoria||'VINHO'));
  if(selected.length&&(state.modo==='todas'?!selected.every(a=>declared.has(a)):!selected.some(a=>declared.has(a))))return false;
  return !query||normalize([r.nome,r.cnpj,r.municipio,...r.localidades_originais].join(' ')).includes(query)||(digits.length>=5&&/^[-./\d\s]+$/.test(query)&&r.cnpj.includes(digits));
 });
}
