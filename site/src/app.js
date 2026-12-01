import {filterFeatures, summarize} from './state/filters.mjs';
import {renderCohortChart} from './components/cohort-chart.mjs';

import {territoryControl,cityOptions,fitTerritory} from './components/territory.mjs';
import {parseTerritory,territoryQuery,inTerritory,territoryLabel} from './state/territory.mjs';
const $ = id => document.getElementById(id);
const fmt = value => new Intl.NumberFormat('pt-BR').format(value);
const elements = {q: $('search'), municipio: $('municipality'), atividade: $('role'), unidade: $('unit'), localizacao: $('precision')};
const precisionLabels = {cep_logradouro: 'Aproximação por CEP + logradouro', cep_localidade: 'Aproximação somente por CEP', cep_nao_localizado: 'CEP sem correspondência disponível', cep_divergente: 'CEP retornado diverge do cadastro', municipio_cep_divergente: 'Município do CEP diverge do cadastro', coordenadas_ausentes: 'CEP sem coordenadas disponíveis', coordenadas_invalidas: 'Coordenadas inválidas', fora_da_malha_municipal: 'Coordenada fora da malha municipal; requer revisão'};
let all = [], filtered = [], map, popup, limit = 60, ready = false, territory, boundariesData, citiesData=[];
const defaults = {};
const params = new URLSearchParams(location.search);
const state = Object.fromEntries(Object.keys(elements).map(key => [key, params.get(key) || defaults[key] || '']));
state.ufs=parseTerritory(params);
const collection = features => ({type: 'FeatureCollection', features});
const date = raw => /^\d{8}$/.test(raw || '') ? `${raw.slice(6,8)}/${raw.slice(4,6)}/${raw.slice(0,4)}` : 'Não informada';
const cnpj = value => value.replace(/^(\d{2})(\d{3})(\d{3})(\d{4})(\d{2})$/, '$1.$2.$3/$4-$5');
const cep = value => value.replace(/^(\d{5})(\d{3})$/, '$1-$2');
function node(tag, text, className) {const el=document.createElement(tag);if(text!=null)el.textContent=text;if(className)el.className=className;return el;}

function closeDetail() {$('selection-panel').hidden=true;$('results').hidden=false;$('more').hidden=filtered.length<=limit;}
function showDetail(feature, fly=true) {
  const p=feature.properties;
  $('selection-panel').hidden=false;$('results').hidden=true;$('more').hidden=true;
  const detail=$('detail');detail.replaceChildren();
  detail.append(node('h3',p.nome,'detail-title'),node('span','Ativa · 02','detail-tag active'),node('span',p.matriz_filial,'detail-tag'));
  const dl=node('dl');
  const values=[['CNPJ',cnpj(p.cnpj)],['Município',`${p.municipio} · ${p.uf}`],['Endereço cadastral',p.endereco||'Não informado'],['CEP',cep(p.cep)],['Fabricação de vinho',p.papel_vinho==='principal'?'Atividade principal · 1112-7/00':'Somente atividade secundária · 1112-7/00'],['CNAE principal',p.cnae_principal_descricao?`${p.cnae_principal} · ${p.cnae_principal_descricao}`:p.cnae_principal],['Início de atividade',date(p.inicio_atividade)],['Data da situação cadastral',date(p.data_situacao)],['Localização',precisionLabels[p.precisao]||p.precisao]];
  if(p.nome_fonte)values.unshift(['Fonte do nome exibido',p.nome_fonte]);
  if(p.setor_principal)values.push(['Setor da atividade principal',p.setor_principal]);
  if(p.fonte_coordenada)values.push(['Fonte da coordenada',p.fonte_coordenada]);
  if(p.dispersao_metros!=null)values.push(['Dispersão dos endereços de referência',`${fmt(Math.round(p.dispersao_metros))} m · não é margem de erro da fábrica`]);
  for(const [key,value] of values)dl.append(node('dt',key),node('dd',value));detail.append(dl);
  let notice=feature.geometry?'Ponto aproximado de endereços do mesmo CEP. A posição da fábrica não foi verificada.':'Sem ponto no mapa: este registro permanece nos filtros, na lista e na exportação.';
  if(p.registros_na_coordenada>1)notice+=` ${fmt(p.registros_na_coordenada)} estabelecimentos do conjunto completo compartilham esta coordenada.`;
  detail.append(node('p',notice,'precision-notice'));
  if(!p.nome_informado)detail.append(node('p','Nome fantasia não preenchido na base. A razão social não está nos arquivos de estabelecimentos.','result-note'));
  if(fly&&feature.geometry&&map){map.flyTo({center:feature.geometry.coordinates,zoom:12,essential:false});showPopup(feature);}
}
function showPopup(feature) {
  if(popup)popup.remove();const box=node('div');
  box.append(node('h3',feature.properties.nome),node('p',`${feature.properties.municipio} · Ativa · ${feature.properties.papel_vinho==='principal'?'CNAE principal':'CNAE secundário'}`),node('p','Localização aproximada por CEP.'));
  const button=node('button','Consultar cadastro');button.type='button';button.onclick=()=>showDetail(feature,false);box.append(button);
  popup=new maplibregl.Popup({maxWidth:'300px'}).setLngLat(feature.geometry.coordinates).setDOMContent(box).addTo(map);
}
function renderResults() {
  const box=$('results');box.replaceChildren();
  if(!filtered.length)box.append(node('p','Nenhum estabelecimento corresponde aos filtros.','result-note'));
  for(const feature of filtered.slice(0,limit)){
    const p=feature.properties,button=node('button',null,'result-row');button.type='button';
    const dot=node('i',null,`key-dot ${p.papel_vinho==='principal'?'main-dot':'extra-dot'}${feature.geometry?'':' unmapped-dot'}`);dot.setAttribute('aria-hidden','true');
    const text=node('span');text.append(node('strong',p.nome),node('small',`${p.municipio} · ${p.uf} · ${p.papel_vinho==='principal'?'Principal':'Secundária'}`),node('small',feature.geometry?cep(p.cep):'Sem coordenadas validadas'));
    button.append(dot,text);button.onclick=()=>showDetail(feature);box.append(button);
  }
  $('more').hidden=filtered.length<=limit||!$('selection-panel').hidden;
}
function renderRanking(summary) {
  const box=$('ranking');box.replaceChildren();
  for(const row of summary.ranking.slice(0,10)){
    const button=node('button',null,'rank-row');button.type='button';button.setAttribute('aria-label',`${row.name}: ${fmt(row.count)} estabelecimentos. Filtrar município.`);
    const track=node('span',null,'rank-track'),bar=node('span');bar.style.width=`${100*row.count/summary.ranking[0].count}%`;track.append(bar);
    button.append(node('span',row.name),track,node('b',fmt(row.count)));button.onclick=()=>{elements.municipio.value=row.id;apply();$('explorar').scrollIntoView({behavior:'smooth'});};box.append(button);
  }
}
function apply() {
  for(const [key,el] of Object.entries(elements))state[key]=el.value;
  const query=new URLSearchParams();for(const [key,el] of Object.entries(elements)){const value=state[key];if(value&&value!==defaults[key])query.set(key,value);}
  territoryQuery(query,state.ufs);
  history.replaceState(null,'',`${location.pathname}${query.size?'?'+query.toString():''}${location.hash}`);
  filtered=filterFeatures(all,state);const summary=summarize(filtered);limit=60;closeDetail();if(popup)popup.remove();
  for(const [id,value] of Object.entries({'metric-total':summary.total,'metric-mapped':summary.mapped,'metric-cities':summary.cities,'metric-pending':summary.pending,'role-main':summary.primary,'role-extra':summary.secondary}))$(id).textContent=fmt(value);
  $('result-title').textContent=`${fmt(summary.total)} ${summary.total===1?'cadastro':'cadastros'}`;
  $('result-note').textContent=`${fmt(summary.mapped)} no mapa · ${fmt(summary.pending)} sem coordenadas. Todos ativos (02).`;
  renderResults();renderRanking(summary);renderCohortChart(filtered);
  if(ready){map.getSource('fabricantes').setData(collection(filtered.filter(f=>f.geometry)));updateMapNote();}
}
function updateMapNote(){if(!filtered.some(f=>f.geometry)){$('map-message').textContent='Nenhum ponto com coordenadas nos filtros atuais. Consulte a lista ao lado.';$('map-message').hidden=false;}else $('map-message').hidden=true;}
function fit(){if(!map||!ready)return;const points=filtered.filter(f=>f.geometry);if(!points.length)return;const bounds=new maplibregl.LngLatBounds();points.forEach(f=>bounds.extend(f.geometry.coordinates));map.fitBounds(bounds,{padding:{top:90,bottom:90,left:45,right:45},maxZoom:12,duration:650});}
async function clusterClick(event){
  const feature=event.features[0],id=feature.properties.cluster_id,source=map.getSource('fabricantes');
  try{
    const leaves=await source.getClusterLeaves(id,1000,0);
    const same=leaves.every(f=>f.geometry.coordinates.every((v,i)=>Math.abs(v-leaves[0].geometry.coordinates[i])<.0000001));
    if(!same&&map.getZoom()<15){const zoom=await source.getClusterExpansionZoom(id);map.easeTo({center:feature.geometry.coordinates,zoom:Math.min(zoom,17)});return;}
    if(popup)popup.remove();const box=node('div');box.append(node('h3',`${fmt(leaves.length)} cadastros`),node('p',same?'Coordenada de CEP compartilhada. Os endereços cadastrais podem ser diferentes.':'Estabelecimentos agrupados nesta área.'));
    const list=node('div',null,'popup-list');
    for(const leaf of leaves.sort((a,b)=>a.properties.nome.localeCompare(b.properties.nome,'pt-BR'))){const button=node('button',leaf.properties.nome);button.type='button';button.onclick=()=>{const full=all.find(f=>f.id===Number(leaf.properties.id));if(full)showDetail(full,false);};list.append(button);}
    box.append(list);popup=new maplibregl.Popup({maxWidth:'320px'}).setLngLat(feature.geometry.coordinates).setDOMContent(box).addTo(map);
  }catch(error){console.error(error);}
}
function createMap(boundaries){
  if(!globalThis.maplibregl){$('map-message').textContent='Mapa indisponível neste navegador. Todos os cadastros continuam acessíveis na lista e no CSV.';return;}
  map=new maplibregl.Map({container:'map',center:[-53.1,-29.8],zoom:6,maxZoom:18,minZoom:2,attributionControl:false,
    style:{version:8,sources:{streets:{type:'raster',tiles:['https://tile.openstreetmap.org/{z}/{x}/{y}.png'],tileSize:256,maxzoom:19,attribution:'© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a> contributors'},municipios:{type:'geojson',data:boundaries}},layers:[{id:'paper',type:'background',paint:{'background-color':'#e4e8df'}},{id:'streets',type:'raster',source:'streets',paint:{'raster-saturation':-.75,'raster-opacity':.8}},{id:'municipal-fill',type:'fill',source:'municipios',paint:{'fill-color':'#8b967d','fill-opacity':.055}},{id:'municipal-outline',type:'line',source:'municipios',paint:{'line-color':'#8b967d','line-width':.65,'line-opacity':.6}}]}});
  map.addControl(new maplibregl.NavigationControl({showCompass:false}),'top-right');map.addControl(new maplibregl.ScaleControl({unit:'metric'}),'bottom-left');map.addControl(new maplibregl.AttributionControl({compact:true,customAttribution:'Malha: IBGE · Coordenadas: IPEA/CNEFE, complemento CEP/AwesomeAPI'}),'bottom-right');
  map.on('load',()=>{
    map.addSource('fabricantes',{type:'geojson',data:collection(filtered.filter(f=>f.geometry)),maxzoom:19,cluster:true,clusterRadius:38,clusterMaxZoom:18});
    map.addLayer({id:'clusters',type:'circle',source:'fabricantes',filter:['has','point_count'],paint:{'circle-color':'#722b49','circle-radius':['step',['get','point_count'],17,10,21,50,27],'circle-stroke-width':2,'circle-stroke-color':'#fffdf5','circle-opacity':.94}});
    map.addLayer({id:'points',type:'circle',source:'fabricantes',filter:['!',['has','point_count']],paint:{'circle-color':['match',['get','papel_vinho'],'principal','#722b49','#2e7765'],'circle-radius':['interpolate',['linear'],['zoom'],5,4,11,6,16,8],'circle-stroke-width':1.7,'circle-stroke-color':'#fffdf5'}});
    map.on('click','clusters',clusterClick);map.on('click','points',event=>{const feature=all.find(f=>f.id===Number(event.features[0].properties.id));if(feature){showDetail(feature,false);showPopup(feature);}});
    for(const id of ['clusters','points']){map.on('mouseenter',id,()=>{map.getCanvas().style.cursor='pointer';});map.on('mouseleave',id,()=>{map.getCanvas().style.cursor='';});}
    let labels=new Map();
    function updateLabels(){
      if(!ready)return;const next=new Map();
      for(const feature of map.querySourceFeatures('fabricantes')){
        if(!feature.properties.cluster)continue;const id=feature.properties.cluster_id;if(next.has(id))continue;
        let marker=labels.get(id);if(!marker){const el=node('span',String(feature.properties.point_count));el.style.cssText='color:#fffdf5;font:600 11px system-ui;pointer-events:none;text-align:center';el.setAttribute('aria-hidden','true');el.dataset.clusterId=id;marker=new maplibregl.Marker({element:el}).setLngLat(feature.geometry.coordinates);}
        else{const element=marker.getElement(),text=String(feature.properties.point_count),position=marker.getLngLat();if(element.textContent!==text)element.textContent=text;if(position.lng!==feature.geometry.coordinates[0]||position.lat!==feature.geometry.coordinates[1])marker.setLngLat(feature.geometry.coordinates);}
        next.set(id,marker);if(!labels.has(id))marker.addTo(map);
      }
      for(const [id,marker] of labels)if(!next.has(id))marker.remove();labels=next;
    }
    ready=true;map.on('render',updateLabels);updateMapNote();fitTerritory(map,boundariesData,state.ufs);
  });
  let failedTiles=0;map.on('error',event=>{if(event.sourceId==='streets'&&++failedTiles===3){$('basemap').checked=false;map.setLayoutProperty('streets','visibility','none');$('map-message').hidden=false;$('map-message').textContent='Mapa de ruas indisponível. A malha municipal e os pontos continuam disponíveis.';}});
}
function exportCsv(){
  const columns=['fonte_cadastral','cnpj','nome','nome_fonte','uf','municipio','codigo_ibge','cep','endereco','situacao','situacao_codigo','inicio_atividade','papel_vinho','cnae_principal','precisao','fonte_coordenada','dispersao_metros','longitude','latitude'];
  const quote=value=>{let text=String(value??'');if(/^[=+@\t\r]/.test(text))text="'"+text;return '"'+text.replaceAll('"','""')+'"';};
  const lines=[columns.join(';'),...filtered.map(f=>{const row={fonte_cadastral:'Receita Federal',...f.properties,longitude:f.geometry?.coordinates[0],latitude:f.geometry?.coordinates[1]};return columns.map(key=>quote(row[key])).join(';');})];
  const url=URL.createObjectURL(new Blob(['\uFEFF'+lines.join('\r\n')],{type:'text/csv;charset=utf-8'})),a=node('a');a.href=url;a.download='receita-federal-vinho.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
async function start(){
  try{
    const fetchJson=async path=>{const response=await fetch(new URL(path,document.baseURI));if(!response.ok)throw new Error(`${path}: HTTP ${response.status}`);return response.json();};
    const [data,metadata,boundaries]=await Promise.all([fetchJson('./public/data/fabricantes.geojson'),fetchJson('./public/data/mapa-metadata.json'),fetchJson('./public/data/municipios-br.geojson')]);
    all=data.features.sort((a,b)=>a.properties.nome.localeCompare(b.properties.nome,'pt-BR'));
    boundariesData=boundaries;const cities=new Map(all.map(f=>[f.properties.codigo_ibge,{nome:f.properties.municipio,uf:f.properties.uf}]));
    citiesData=[...cities].filter(([code])=>code).map(([codigo_ibge,value])=>({codigo_ibge,...value}));cityOptions(elements.municipio,citiesData,state.ufs);
    territory=territoryControl(await fetchJson('./public/data/estados.json'),state.ufs,ufs=>{state.ufs=ufs;cityOptions(elements.municipio,citiesData,ufs);apply();if(ready)fitTerritory(map,boundariesData,ufs);});
    for(const [key,el] of Object.entries(elements)){el.value=state[key];if(el.value!==state[key])el.value=defaults[key]||'';el.addEventListener(key==='q'?'input':'change',apply);}
    $('filters').addEventListener('submit',event=>event.preventDefault());$('reset').onclick=()=>{for(const [key,el] of Object.entries(elements))el.value=defaults[key]||'';territory.reset();};
    $('fit').onclick=fit;$('more').onclick=()=>{limit+=60;renderResults();};$('close-detail').onclick=closeDetail;$('basemap').onchange=()=>{if(ready)map.setLayoutProperty('streets','visibility',$('basemap').checked?'visible':'none');};
    $('download').disabled=false;$('download').onclick=exportCsv;
    $('coverage-note').textContent=`Conjunto nacional completo: ${fmt(metadata.total)} CNPJs ativos; ${fmt(metadata.mapeados)} com coordenadas validadas na malha municipal; ${fmt(metadata.sem_coordenadas)} sem ponto; ${fmt(metadata.ceps_unicos)} CEPs distintos. Duplicatas no recorte: ${metadata.duplicatas_identicas_recorte_todas_situacoes}.`;
    $('generation-note').textContent=`Mapa preparado em ${new Intl.DateTimeFormat('pt-BR',{dateStyle:'long',timeZone:'America/Bahia'}).format(new Date(metadata.gerado_em_utc))}. A preparação não é a data de referência da base CNPJ. A referência geográfica CNEFE é de 2022.`;
    apply();
    try{createMap(boundaries);}catch(mapError){console.warn(mapError);$('map-message').textContent='Não foi possível iniciar o mapa neste navegador. Consulte os cadastros pela lista ou pelo CSV.';}
    globalThis.__vinhosApp={getFiltered:()=>filtered,getMap:()=>map};
  }catch(error){console.error(error);$('map-message').textContent='Não foi possível carregar os dados.';$('loading-error').hidden=false;$('loading-error').textContent='Abra este site por um servidor HTTP local ou pelo GitHub Pages. Confira se os arquivos de dados foram gerados. Detalhe: '+error.message;$('result-title').textContent='Dados indisponíveis';}
}
start();
