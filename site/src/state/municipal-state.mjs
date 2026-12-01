import {normalize} from '../components/ui.mjs';
import {inTerritory} from './territory.mjs';
export const bases={sipeagro_cantina:'Cantinas · SIPEAGRO',sipeagro_produtor:'Produtores/elaboradores de vinho · SIPEAGRO',sipeagro_vinho:'Categoria VINHO · SIPEAGRO',receita_vinho:'CNAE fabricação de vinho · Receita Federal'};
export function comparisonRows(records,state){
 const query=normalize(state.q).trim();
 return records.filter(r=>{
  if(!inTerritory(r,state.ufs))return false;
  if(query&&!normalize(`${r.municipio} ${r.corede||''}`).includes(query))return false;
  if(state.grupo==='com'&&!r[state.base])return false;
  if(state.grupo==='sem'&&r[state.base])return false;
  return true;
 }).map(r=>({...r,contagem:r[state.base],valor:r.valores[state.indicador]?.[state.ano]??null}));
}
