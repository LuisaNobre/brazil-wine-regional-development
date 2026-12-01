import {el,fmt,fetchJson,renderBars,csvDownload,showError} from './components/ui.mjs';
import {municipalMap} from './components/municipal-map.mjs';
import {filterSipeagro,activitiesFor} from './state/sipeagro-state.mjs';
import {territoryControl,cityOptions} from './components/territory.mjs';
import {parseTerritory,territoryQuery,inTerritory,territoryLabel} from './state/territory.mjs';
const $=id=>document.getElementById(id),params=new URLSearchParams(location.search);
const controls={q:$('sip-search'),categoria:$('sip-category'),municipio:$('sip-city'),modo:$('sip-mode')};
const state={q:params.get('q')||'',categoria:params.get('categoria')||'VINHO',municipio:params.get('municipio')||'',modo:params.get('modo')||'qualquer',atividades:params.getAll('atividade')};
state.ufs=parseTerritory(params);
let all=[],filtered=[],map,options=[],limit=50,territory;
function details(record){const box=$('sip-detail');box.replaceChildren(el('h3',record.nome));const values=[['CNPJ',record.cnpj],['UF',record.ufs.join(', ')],['Localidade informada',record.localidades_originais.join('; ')],['Município relacionado',record.codigo_ibge?`${record.municipio} · ${record.codigo_ibge}`:'Não relacionado sem ambiguidade'],['Categorias',record.categorias.join('; ')],['Atividades na categoria selecionada',activitiesFor(record,state.categoria).join('; ')],['Todos os códigos de registro',record.registros.join('; ')],['Situação e validade','Não informadas nesta planilha']];const dl=el('dl');for(const [label,value] of values)dl.append(el('dt',label),el('dd',value));box.append(dl);map?.select(record.codigo_ibge);}
function table(){const body=$('sip-table');body.replaceChildren();for(const r of filtered.slice(0,limit)){const tr=el('tr'),name=el('td'),button=el('button',r.nome);button.type='button';button.onclick=()=>details(r);name.append(button);tr.append(name,el('td',r.cnpj),el('td',r.localidades_originais.join('; ')+' · '+r.ufs.join(', ')),el('td',activitiesFor(r,state.categoria).join('; ')));body.append(tr);}$('sip-table-note').textContent=`Mostrando ${fmt(Math.min(limit,filtered.length))} de ${fmt(filtered.length)} CNPJs distintos.`;$('sip-more').hidden=limit>=filtered.length;}
function apply(){for(const [key,control] of Object.entries(controls))state[key]=control.value;state.atividades=options.filter(o=>o.input.checked).map(o=>o.name);
 const query=new URLSearchParams();for(const key of ['q','municipio','categoria','modo'])if(state[key]&&state[key]!==({categoria:'VINHO',modo:'qualquer'})[key])query.set(key,state[key]);state.atividades.forEach(a=>query.append('atividade',a));territoryQuery(query,state.ufs);history.replaceState(null,'',location.pathname+(query.size?'?'+query:''));
 filtered=filterSipeagro(all,state);const base=filterSipeagro(all,{...state,atividades:[]}),available=new Set(all.filter(r=>inTerritory(r,state.ufs)).filter(r=>state.categoria==='*'||r.categorias.includes(state.categoria)).flatMap(r=>activitiesFor(r,state.categoria)));
 const counts=new Map();for(const r of base)for(const a of new Set(activitiesFor(r,state.categoria)))counts.set(a,(counts.get(a)||0)+1);
 for(const o of options){o.label.hidden=!available.has(o.name)&&!o.input.checked;o.count.textContent=fmt(counts.get(o.name)||0);}
 const cities=new Map(),activities=new Map();for(const r of filtered){if(r.codigo_ibge)cities.set(r.codigo_ibge,(cities.get(r.codigo_ibge)||0)+1);for(const a of new Set(activitiesFor(r,state.categoria)))activities.set(a,(activities.get(a)||0)+1);}
 $('sip-total').textContent=fmt(filtered.length);$('sip-cities').textContent=fmt(cities.size);$('sip-activity-count').textContent=fmt(activities.size);$('sip-unresolved').textContent=fmt(filtered.filter(r=>!r.codigo_ibge).length);
 $('sip-summary').textContent=`${territoryLabel(state.ufs)} · ${fmt(filtered.length)} CNPJs na categoria ${state.categoria==='*'?'todas':state.categoria}. ${state.atividades.length?`${state.atividades.length} atividade(s) selecionada(s), regra ${state.modo==='todas'?'todas (E)':'qualquer uma (OU)'}.`:'Sem restrição por atividade.'} Situação do registro não informada na planilha.`;
 renderBars($('sip-bars'),[...activities].map(([name,count])=>({name,count})).sort((a,b)=>b.count-a.count),row=>{for(const o of options)o.input.checked=o.name===row.name;$('sip-activity-panel').open=true;apply();});
 const values=all.length?new Map(window.__sipMunicipalities.filter(m=>inTerritory(m,state.ufs)).map(m=>[m.codigo_ibge,cities.get(m.codigo_ibge)||0])):new Map();map?.update(values,'CNPJs');map?.select(state.municipio);limit=50;table();$('sip-detail').replaceChildren();
}
async function start(){try{
 const [data,boundaries]=await Promise.all([fetchJson('./public/data/sipeagro.json'),fetchJson('./public/data/municipios-br.geojson')]);all=data.records.sort((a,b)=>a.nome.localeCompare(b.nome,'pt-BR'));window.__sipMunicipalities=data.municipios;
 const categories=[...new Set(all.flatMap(r=>r.categorias))].sort();$('sip-category').replaceChildren();for(const category of ['*',...categories]){const option=el('option',category==='*'?'Todas as categorias':category);option.value=category;$('sip-category').append(option);}
 cityOptions($('sip-city'),data.municipios,state.ufs);territory=territoryControl(await fetchJson('./public/data/estados.json'),state.ufs,ufs=>{state.ufs=ufs;cityOptions($('sip-city'),data.municipios,ufs);apply();map?.territory(ufs);});
 for(const [key,control] of Object.entries(controls)){control.value=state[key];control.addEventListener(key==='q'?'input':'change',apply);}
 options=[...new Set(all.flatMap(r=>r.atividades))].sort().map(name=>{const label=el('label',null,'activity-option'),input=el('input');input.type='checkbox';input.value=name;input.checked=state.atividades.includes(name);input.name='atividade';const count=el('strong');label.append(input,el('span',name),count);$('sip-options').append(label);input.onchange=apply;return {name,label,input,count};});
 $('sip-activity-panel').open=state.atividades.length>0;
 $('sip-controls').onsubmit=event=>event.preventDefault();$('sip-reset').onclick=()=>{controls.q.value='';controls.municipio.value='';controls.categoria.value='VINHO';controls.modo.value='qualquer';options.forEach(o=>o.input.checked=false);territory.reset();};$('sip-more').onclick=()=>{limit+=50;table();};
 $('sip-download').onclick=()=>csvDownload(filtered.map(r=>({fonte_cadastral:'SIPEAGRO / MAPA',...r,atividades_selecionadas:activitiesFor(r,state.categoria)})),['fonte_cadastral','cnpj','ufs','nome','localidades_originais','codigo_ibge','municipio','categorias','atividades_selecionadas','atividades','registros','situacao_registro','validade_registro'],'sipeagro.csv');
 map=municipalMap('sip-map',boundaries,new Map(data.municipios.map(m=>[m.codigo_ibge,m.nome+' / '+m.uf])),code=>{controls.municipio.value=code;apply();});
 $('sip-source-note').textContent=`Universo da planilha consolidada: ${fmt(data.metadata.total)} CNPJs de pessoas jurídicas no Brasil, dos quais ${fmt(data.metadata.categoria_vinho)} possuem categoria VINHO. ${fmt(data.metadata.sem_municipio_relacionado)} CNPJs do universo completo ficaram sem município relacionado. Nenhuma atividade ou razão social foi buscada na Receita para esta página.`;
 map?.territory(state.ufs);apply();window.__sipeagroPage={getFiltered:()=>filtered,getMap:()=>map};
 }catch(error){showError(error);}}
start();
