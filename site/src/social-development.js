import {referenceText} from './components/reference-counts.mjs';
const $=id=>document.getElementById(id);
const fmt=value=>Number.isFinite(value)?new Intl.NumberFormat('pt-BR',{minimumFractionDigits:3,maximumFractionDigits:3}).format(value):'—';
const el=(tag,text,cls)=>{const item=document.createElement(tag);if(text!=null)item.textContent=text;if(cls)item.className=cls;return item;};
const average=rows=>{const values=rows.filter(Number.isFinite);return {value:values.length?values.reduce((a,b)=>a+b,0)/values.length:null,n:values.length};};
function bars(target,rows){
  const box=$(target);box.replaceChildren();
  for(const row of rows){
    const item=el('div',null,'social-bar'),track=el('span',null,'social-track');
    if(row.kind)item.classList.add('social-reference-'+row.kind);
    const value=Number.isFinite(row.value)?fmt(row.value):'Sem informação';
    const label=el('strong',row.label);
    if(Number.isFinite(row.value)){const fill=el('i');fill.style.width=`${100*row.value}%`;track.append(fill);}
    track.setAttribute('role','img');track.setAttribute('aria-label',`${row.label}: ${value}, na escala de 0 a 1`);
    item.append(label,track,el('span',value,'social-value'));box.append(item);
  }
}
async function init(){
  if(!$('social-indicator'))return;
  const indicator=$('social-indicator'),city=$('social-city');
  try{
    const response=await fetch(new URL('../public/data/analise-economica/desenvolvimento-social-polos.json',import.meta.url));
    if(!response.ok)throw new Error('Dados sociais indisponíveis');
    const data=await response.json();
    const stateReference=(place,key,mode)=>{const record=data.estados[place.uf][mode],n=record.cobertura[key];return {label:`${place.uf} · média municipal ${mode==='completo'?'estadual':'sem capital'} (n=${n.validos}/${n.total})`,value:record.indices[key],kind:mode};};
    const pairedMean=(key,mode)=>{const valid=data.municipios.filter(p=>Number.isFinite(p.indices[key])&&Number.isFinite(data.estados[p.uf][mode].indices[key]));return {label:`Média das referências ${mode==='completo'?'estaduais':'sem capital'} (n=${valid.length}/14 polos)`,value:average(valid.map(p=>data.estados[p.uf][mode].indices[key])).value,kind:mode};};
    const renderOverview=()=>{
      const key=indicator.value,rows=data.municipios.map(r=>({label:`${r.municipio} · ${r.uf}`,value:r.indices[key]}));
      const avg=average(rows.map(r=>r.value));
      bars('social-overview',[...data.municipios.flatMap(p=>[{label:`${p.municipio} · ${p.uf}`,value:p.indices[key]},stateReference(p,key,'completo'),stateReference(p,key,'sem_capital')]),{label:`Média simples dos polos disponíveis (n=${avg.n}/14)`,value:avg.value},pairedMean(key,'completo'),pairedMean(key,'sem_capital')]);
      const valid=rows.filter(r=>Number.isFinite(r.value));
      if(!valid.length){$('social-overview-reading').textContent='Sem observações válidas para este indicador.';return;}
      const low=valid.reduce((a,b)=>a.value<b.value?a:b),high=valid.reduce((a,b)=>a.value>b.value?a:b);
      $('social-overview-reading').textContent=`${key==='IVCAD'?'IVCAD geral':data.dimensoes[key]}: ${valid.length} de 14 polos com informação. Média simples: ${fmt(avg.value)}; ${valid.filter(r=>r.value>avg.value).length} polos ficam acima e ${valid.filter(r=>r.value<avg.value).length} abaixo dessa média. Menor valor: ${low.label}, ${fmt(low.value)}; maior: ${high.label}, ${fmt(high.value)}. Valores menores indicam menor vulnerabilidade entre as famílias abrangidas.`;
      const comparisons=['completo','sem_capital'].map(mode=>`Em relação à média municipal ${mode==='completo'?'do estado completo':'do estado sem capital'}: ${referenceText(data.municipios.map(p=>({own:{v:p.indices[key]},state:{v:data.estados[p.uf][mode].indices[key]}})),'v')}`);
      $('social-overview-reading').textContent+=` ${comparisons.join('; ')}. Nas médias das referências, cada UF entra uma vez por polo válido, para manter os mesmos pesos da média dos polos.`;
    };
    const renderCity=()=>{
      const place=data.municipios.find(r=>r.codigo_ibge===city.value);
      bars('social-dimensions',Object.entries(data.dimensoes).flatMap(([key,label])=>{
        const avg=average(data.municipios.map(r=>r.indices[key]));
        const reference={label:`${key} · Média dos polos (n=${avg.n}/14)`,value:avg.value};
        return city.value==='mean'?[{...reference,label:`${label} · média (n=${avg.n}/14)`},pairedMean(key,'completo'),pairedMean(key,'sem_capital')]:[{label:`${key} · ${place.municipio}`,value:place.indices[key]},reference,stateReference(place,key,'completo'),stateReference(place,key,'sem_capital')];
      }));
      $('social-dimensions-reading').textContent=Object.entries(data.dimensoes).map(([key,label])=>`${label}: ${['completo','sem_capital'].map(mode=>`${mode==='completo'?'estado completo':'sem capital'} — ${referenceText(data.municipios.map(p=>({own:{v:p.indices[key]},state:{v:data.estados[p.uf][mode].indices[key]}})),'v')}`).join(' ')}`).join(' ');
    };
    indicator.addEventListener('change',renderOverview);city.addEventListener('change',renderCity);
    renderOverview();renderCity();
  }catch(error){$('social-error').hidden=false;$('social-error').textContent='Os gráficos estão indisponíveis. Consulte o mapa de calor e a tabela abaixo.';console.warn(error);}
}
init();
