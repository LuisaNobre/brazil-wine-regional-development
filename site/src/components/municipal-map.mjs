import {el,fmt} from './ui.mjs';
import {fitTerritory,ufPrefixes} from './territory.mjs';

export function municipalMap(containerId,boundaries,names,onSelect){
 let ready=false,current=new Map(),selected=null,max=1,unit='',popup,ufs=['RS'];
 const collection={...boundaries,features:boundaries.features.map(f=>({...f,id:String(f.properties.codarea)}))};
 const box=document.getElementById(containerId);
 if(!globalThis.maplibregl){box.textContent='Mapa indisponível. Os dados continuam na tabela.';return {update(){},select(){},territory(){}};}
 let map;
 try{map=new maplibregl.Map({container:containerId,center:[-53.2,-30],zoom:6,maxZoom:14,minZoom:2,attributionControl:false,
  style:{version:8,sources:{streets:{type:'raster',tiles:['https://tile.openstreetmap.org/{z}/{x}/{y}.png'],tileSize:256,attribution:'© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'},municipios:{type:'geojson',data:collection}},layers:[{id:'paper',type:'background',paint:{'background-color':'#e7ebe4'}},{id:'streets',source:'streets',type:'raster',paint:{'raster-saturation':-.8,'raster-opacity':.65}},{id:'municipal-fill',source:'municipios',type:'fill',paint:{'fill-color':'#f0e9ec','fill-opacity':.82}},{id:'municipal-outline',source:'municipios',type:'line',paint:{'line-color':'#8f9b8f','line-width':.7}}]}});
 }catch(error){box.textContent='Mapa indisponível neste navegador. Consulte a tabela.';console.warn(error);return {update(){},select(){},territory(){}};}
 map.addControl(new maplibregl.NavigationControl({showCompass:false}),'top-right');map.addControl(new maplibregl.ScaleControl({unit:'metric'}));
 map.addControl(new maplibregl.AttributionControl({compact:true,customAttribution:'Malha municipal: IBGE'}));
 function paint(){if(!ready)return;
  const ids=collection.features.filter(f=>ufs.includes('*')||ufs.some(uf=>String(f.id).startsWith(ufPrefixes[uf]))).map(f=>f.id);
  for(const layer of ['municipal-fill','municipal-outline'])map.setFilter(layer,['in',['get','codarea'],['literal',ids]]);
  for(const feature of collection.features){const id=feature.id;map.setFeatureState({source:'municipios',id},{value:current.has(id)?current.get(id):null,selected:id===selected});}
  map.setPaintProperty('municipal-fill','fill-color',['case',['==',['feature-state','value'],null],'#d4dad1',['interpolate',['linear'],['coalesce',['feature-state','value'],0],0,'#f5edf0',Math.max(1,max)*.4,'#bc7f98',Math.max(1,max),'#722b49']]);
  map.setPaintProperty('municipal-outline','line-width',['case',['boolean',['feature-state','selected'],false],3,.65]);
 }
 map.on('load',()=>{ready=true;paint();fitTerritory(map,boundaries,ufs);});
 map.on('mousemove','municipal-fill',event=>{map.getCanvas().style.cursor='pointer';const code=String(event.features[0].id),value=current.get(code);if(!popup)popup=new maplibregl.Popup({closeButton:false,closeOnClick:false});const content=el('div');content.append(el('strong',names.get(code)||code),el('p',value==null?'Sem valor disponível':`${fmt(value,3)} ${unit}`));popup.setLngLat(event.lngLat).setDOMContent(content).addTo(map);});
 map.on('mouseleave','municipal-fill',()=>{map.getCanvas().style.cursor='';popup?.remove();popup=null;});
 map.on('click','municipal-fill',event=>{onSelect?.(String(event.features[0].id));});
 return {territory(value){ufs=value;paint();if(ready)fitTerritory(map,boundaries,ufs);},update(values,label){current=new Map(values);max=Math.max(1,...[...current.values()].filter(v=>Number.isFinite(v)));unit=label||'';paint();},select(code){selected=code;paint();},getMap:()=>map};
}
