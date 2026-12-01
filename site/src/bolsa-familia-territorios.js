import {referenceText} from './components/reference-counts.mjs';
const $=id=>document.getElementById(id);
const fmt=(v,d=1)=>Number.isFinite(v)?new Intl.NumberFormat('pt-BR',{minimumFractionDigits:d,maximumFractionDigits:d}).format(v):'Sem informação';
const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text!=null)n.textContent=text;if(cls)n.className=cls;return n;};
function comparison(data){
  const means=data.medias,rows=[...data.polos.map(r=>({label:`${r.municipio} · ${r.uf}`,values:[r.por_10mil,data.estados[r.uf].completo.por_10mil,data.estados[r.uf].sem_capital.por_10mil]})),
    {label:`Média dos polos (n=${means.completo.n}/14)`,values:[means.completo.municipal,means.completo.estadual,means.sem_capital.estadual]}];
  const max=Math.max(1,...rows.flatMap(r=>r.values).filter(Number.isFinite));
  const box=$('bf-comparison');box.replaceChildren();
  for(const row of rows){
    const group=el('div',null,'bf-comparison-row');group.append(el('strong',row.label));
    row.values.forEach((value,i)=>{const line=el('div',null,`bf-comparison-line bf-series-${i}`),track=el('span',null,'social-track');
      if(Number.isFinite(value)){const bar=el('i');bar.style.width=`${100*value/max}%`;track.append(bar);}
      line.append(el('span',['Município','Estado','Sem capital'][i]),track,el('span',fmt(value),'social-value'));group.append(line);
    });box.append(group);
  }
}
function history(data){
  const select=$('bf-history-city');if(!select)return;
  const colors=['#722b49','#267b70','#b07825','#475fad','#a84436','#8462a2','#447639','#217d9e','#a05383','#636825','#b56b50','#437578','#744c32','#6479a7'];
  const svg=(tag,attrs={})=>{const n=document.createElementNS('http://www.w3.org/2000/svg',tag);for(const [k,v] of Object.entries(attrs))n.setAttribute(k,v);return n;};
  const render=()=>{
    const points=data.serie,key=select.value,series=[];
    const municipal=p=>points.map(t=>t.polos.find(r=>r.codigo_ibge===p.codigo_ibge)?.por_10mil??null);
    const add=(name,values,color,dash=false,uf=null)=>series.push({name,values,color,dash,uf});
    const selected=data.polos.find(p=>p.codigo_ibge===key);
    if(key==='all')data.polos.forEach((p,i)=>add(`${p.municipio} · ${p.uf}`,municipal(p),colors[i],false,p.uf));
    if(selected)add(selected.municipio,municipal(selected),'#722b49',false,selected.uf);
    if(!selected)add('Média dos polos',points.map(t=>t.media),'#141414');
    const ufs=selected?[selected.uf]:key==='all'?[...new Set(data.polos.map(p=>p.uf))]:[];
    for(const [i,uf] of ufs.entries())for(const mode of ['completo','sem_capital'])add(`${uf} · ${mode==='completo'?'estado completo':'sem capital'}`,points.map(t=>t.estados[uf][mode]),['#7a6473','#528481','#998354','#667390'][i],mode==='sem_capital',uf);
    if(key==='mean')for(const mode of ['completo','sem_capital'])add(`Média das referências · ${mode==='completo'?'estado completo':'sem capital'}`,points.map(t=>{
      const valid=data.polos.filter(p=>t.polos.find(r=>r.codigo_ibge===p.codigo_ibge)?.por_10mil!=null&&Number.isFinite(t.estados[p.uf][mode]));
      return valid.length?valid.reduce((s,p)=>s+t.estados[p.uf][mode],0)/valid.length:null;
    }),mode==='completo'?'#817681':'#30847b',mode==='sem_capital');
    const root=svg('svg',{viewBox:'0 0 960 420',role:'img','aria-label':'Evolução mensal das famílias beneficiárias por 10 mil habitantes, com população fixa de 2026'});
    const max=Math.max(1,...series.flatMap(s=>s.values).filter(Number.isFinite))*1.08,x=i=>68+i*870/Math.max(1,points.length-1),y=v=>360-v/max*330;
    for(let i=0;i<=4;i++){const v=max*i/4,line=svg('line',{x1:68,x2:938,y1:y(v),y2:y(v),stroke:'#e2dfe3'}),text=svg('text',{x:58,y:y(v)+4,'text-anchor':'end','font-size':13});text.textContent=fmt(v,0);root.append(line,text);}
    for(const [i,t] of points.entries())if(i===0||i===points.length-1||t.competencia.endsWith('01')){const text=svg('text',{x:x(i),y:390,'text-anchor':'middle','font-size':13});text.textContent=t.competencia.slice(4)+'/'+t.competencia.slice(0,4);root.append(text);}
    const layers=[];
    for(const s of series){
      const layer=svg('g');let d='',previous=false;
      s.values.forEach((v,i)=>{if(!Number.isFinite(v)){previous=false;return;}d+=`${previous?'L':'M'}${x(i)},${y(v)} `;previous=true;});
      layer.append(svg('path',{d,fill:'none',stroke:s.color,'stroke-width':s.name==='Média dos polos'?3:2,'stroke-dasharray':s.dash?'7 5':'none'}));
      s.values.forEach((v,i)=>{if(!Number.isFinite(v))return;const circle=svg('circle',{cx:x(i),cy:y(v),r:3,fill:s.color});const title=svg('title');title.textContent=`${s.name} · ${points[i].competencia.slice(4)}/${points[i].competencia.slice(0,4)}: ${fmt(v)} famílias / 10 mil hab.`;circle.append(title);layer.append(circle);});
      root.append(layer);layers.push({s,layer});
    }
    $('bf-history-chart').replaceChildren(root);
    const legend=$('bf-history-legend');legend.replaceChildren();
    for(const s of series){const button=el('button',s.name);button.type='button';button.style.borderLeft=`4px solid ${s.color}`;
      const highlight=()=>layers.forEach(item=>item.layer.style.opacity=item.s===s||(s.uf&&item.s.uf===s.uf&&(item.s.dash||item.s.name.includes('estado completo')))?1:.12);
      const reset=()=>layers.forEach(item=>item.layer.style.opacity=1);
      button.addEventListener('mouseenter',highlight);button.addEventListener('focus',highlight);button.addEventListener('mouseleave',reset);button.addEventListener('blur',reset);legend.append(button);
    }
    const first=series.find(s=>s.name==='Média dos polos')||series[0],a=first.values[0],b=first.values.at(-1);
    $('bf-history-reading').textContent=`${points.length} competências disponíveis. ${first.name}: ${fmt(a)} no início e ${fmt(b)} no final, diferença de ${fmt(Number.isFinite(a)&&Number.isFinite(b)?b-a:null)} famílias por 10 mil habitantes. Passe o mouse sobre os pontos para ver os valores e sobre a legenda para destacar um polo e suas referências estaduais.`;
    const initial=points[0],final=points.at(-1);
    const counts=['completo','sem_capital'].map(mode=>{
      const pairs=data.polos.map(p=>{const start=initial.polos.find(r=>r.codigo_ibge===p.codigo_ibge)?.por_10mil,end=final.polos.find(r=>r.codigo_ibge===p.codigo_ibge)?.por_10mil,sa=initial.estados[p.uf][mode],sb=final.estados[p.uf][mode];return {own:{level:end,change:Number.isFinite(start)&&Number.isFinite(end)?end-start:null},state:{level:sb,change:Number.isFinite(sa)&&Number.isFinite(sb)?sb-sa:null}};});
      return `${mode==='completo'?'Estado completo':'Estado sem capital'}: no último mês, ${referenceText(pairs,'level')} Na variação entre o primeiro e o último mês, ${referenceText(pairs,'change')}`;
    });
    $('bf-history-reading').textContent+=' Entre os 14 polos e as respectivas referências: '+counts.join(' ');
  };
  select.addEventListener('change',render);render();
}
async function initMap(data){
  try{
    if(!globalThis.maplibregl)throw new Error('MapLibre indisponível');
    const [boundaries,polos]=await Promise.all(['../public/data/municipios-br.geojson','../public/data/analise-economica/polos-mapa.geojson'].map(async path=>{
      const r=await fetch(new URL(path,import.meta.url));if(!r.ok)throw new Error('Cartografia indisponível');return r.json();
    }));
    const records=new Map(data.municipios.map(r=>[r.codigo_ibge,r]));
    const mapped=new Set();
    for(const feature of boundaries.features){const code=String(feature.properties.codarea);feature.properties={...feature.properties,...records.get(code)};mapped.add(code);}
    const missing=data.municipios.filter(r=>r.por_10mil!==null&&!mapped.has(r.codigo_ibge));
    const points={type:'FeatureCollection',features:polos.features.map(f=>({type:'Feature',geometry:{type:'Point',coordinates:f.properties.posicao_aproximada},properties:{codigo_ibge:f.properties.codigo_ibge}}))};
    const map=new maplibregl.Map({container:'bf-map',center:[-52,-15],zoom:3,minZoom:2,maxZoom:12,scrollZoom:false,attributionControl:false,
      style:{version:8,sources:{municipios:{type:'geojson',data:boundaries},polos:{type:'geojson',data:polos},pontos:{type:'geojson',data:points}},layers:[
        {id:'bf-fundo',type:'background',paint:{'background-color':'#f5f2f4'}},
        {id:'bf-areas',type:'fill',source:'municipios',paint:{'fill-color':['case',['==',['get','por_10mil'],null],'#d8d5d9',['step',['get','por_10mil'],'#fff2da',250,'#f7ce95',500,'#e99c6f',1000,'#b35a63',2000,'#722b49']]}},
        {id:'bf-limites',type:'line',source:'municipios',paint:{'line-color':'#ffffff','line-width':.25}},
        {id:'bf-polos',type:'line',source:'polos',paint:{'line-color':'#086dba','line-width':2.5}},
        {id:'bf-pontos',type:'circle',source:'pontos',paint:{'circle-color':'#086dba','circle-radius':5,'circle-stroke-color':'#fff','circle-stroke-width':1.4}},
      ]}});
    map.addControl(new maplibregl.NavigationControl({showCompass:false}));
    map.addControl(new maplibregl.AttributionControl({compact:true,customAttribution:'IBGE · MDS — Bolsa Família'}));
    globalThis.__bfMap=map;
    const bounds=new maplibregl.LngLatBounds();points.features.forEach(f=>bounds.extend(f.geometry.coordinates));
    $('bf-map-brasil').addEventListener('click',()=>map.fitBounds([[-74,-34],[-34,6]],{padding:25,duration:0}));
    $('bf-map-polos').addEventListener('click',()=>map.fitBounds(bounds,{padding:50,maxZoom:6,duration:0}));
    let popup;
    const show=(code,coordinates)=>{
      const r=records.get(code);if(!r)return;
      const box=el('div');box.append(el('strong',`${r.municipio} · ${r.uf}`),el('p',`${fmt(r.por_10mil)} famílias beneficiárias por 10 mil habitantes`),el('p',`${fmt(r.familias,0)} famílias · ${fmt(r.populacao,0)} habitantes (${data.ano_populacao})`));
      if(r.polo)box.append(el('p','Um dos 14 polos vinícolas selecionados'));
      if(data.estados[r.uf])box.append(el('p',`Estado: ${fmt(data.estados[r.uf].completo.por_10mil)} · Sem capital: ${fmt(data.estados[r.uf].sem_capital.por_10mil)} famílias por 10 mil habitantes`));
      popup?.remove();popup=new maplibregl.Popup({maxWidth:'340px'}).setLngLat(coordinates).setDOMContent(box).addTo(map);
      $('bf-map-status').textContent=box.textContent;
    };
    map.on('click','bf-areas',e=>{if(e.features.length)show(e.features[0].properties.codigo_ibge,e.lngLat);});
    map.on('click','bf-pontos',e=>{if(e.features.length)show(e.features[0].properties.codigo_ibge,e.lngLat);});
    for(const layer of ['bf-areas','bf-pontos']){map.on('mouseenter',layer,()=>map.getCanvas().style.cursor='pointer');map.on('mouseleave',layer,()=>map.getCanvas().style.cursor='');}
    $('bf-map-status').textContent=`Competência ${data.competencia.slice(4)}/${data.competencia.slice(0,4)} · população ${data.ano_populacao}. Selecione um município para consultar os valores.${missing.length?` ${missing.length} município com dados ainda não tem limite na malha local e não aparece no mapa; sua observação foi preservada.`:''}`;
  }catch(error){$('bf-map-status').textContent='Mapa indisponível. Os valores dos 14 polos estão disponíveis no gráfico e na tabela.';console.warn(error);}
}
async function init(){
  if(!$('bf-map'))return;
  try{
    const r=await fetch(new URL('../public/data/analise-economica/bolsa-familia-territorios.json',import.meta.url));if(!r.ok)throw new Error('Valores indisponíveis');
    const data=await r.json();comparison(data);history(data);
    if('IntersectionObserver' in window){const observer=new IntersectionObserver(entries=>{if(entries.some(e=>e.isIntersecting)){observer.disconnect();initMap(data);}},{rootMargin:'250px'});observer.observe($('bf-map'));}else initMap(data);
  }catch(error){$('bf-map-status').textContent='Visualizações indisponíveis. Consulte a tabela de valores.';console.warn(error);}
}
init();
