import {fmt} from './ui.mjs';
const ns='http://www.w3.org/2000/svg';
function node(tag,attrs={},text){const el=document.createElementNS(ns,tag);for(const [key,value] of Object.entries(attrs))el.setAttribute(key,value);if(text!=null)el.textContent=text;return el;}
const tick=value=>Math.abs(value)>=10000?new Intl.NumberFormat('pt-BR',{notation:'compact',maximumFractionDigits:1}).format(value):fmt(value,3);
export function renderScatter(container,rows,{log,unit,selected,onSelect,onReadout}){
 container.replaceChildren();const data=rows.filter(r=>Number.isFinite(r.valor));
 if(!data.length){container.textContent='Nenhum município com indicador disponível nos filtros atuais.';return;}
 const width=760,height=440,left=84,right=24,top=30,bottom=76;
 const maxX=Math.max(1,...data.map(r=>r.contagem)),rawMaxY=Math.max(1e-6,...data.map(r=>r.valor));
 const mag=10**Math.floor(Math.log10(rawMaxY/4)),step=[1,2,5,10].map(n=>n*mag).find(n=>n>=rawMaxY/4),maxY=Math.ceil(rawMaxY/step)*step;
 const scaleX=value=>left+(width-left-right)*(log?Math.log1p(value)/Math.log1p(maxX):value/maxX),scaleY=value=>top+(height-top-bottom)*(1-value/maxY);
 const svg=node('svg',{viewBox:`0 0 ${width} ${height}`,class:'scatter',role:'group','aria-label':'Gráfico de dispersão: municípios, contagem de registros e indicador municipal'});
 for(let y=0;y<=maxY+step/100;y+=step){const py=scaleY(y);svg.append(node('line',{x1:left,x2:width-right,y1:py,y2:py,class:'grid'}),node('text',{x:left-12,y:py+5,'text-anchor':'end'},tick(y)));}
 const xTicks=log?[0,1,2,5,10,20,50,100,200,500,1000].filter(n=>n<=maxX):[...new Set(Array.from({length:6},(_,i)=>Math.round(maxX*i/5)))];
 for(const x of xTicks){const px=scaleX(x);svg.append(node('text',{x:px,y:height-bottom+25,'text-anchor':'middle'},tick(x)));}
 svg.append(node('text',{x:left,y:17},`Indicador municipal (${unit})`),node('text',{x:left+(width-left-right)/2,y:height-16,'text-anchor':'middle'},log?'Contagem de CNPJs · escala log de 1 + contagem':'Contagem de CNPJs'));
 for(const r of data){const label=`${r.municipio} · ${r.uf}: ${fmt(r.contagem)} CNPJs; ${fmt(r.valor,3)} ${unit}`;
  const circle=node('circle',{cx:scaleX(r.contagem),cy:scaleY(r.valor),r:r.codigo_ibge===selected?7:4.5,tabindex:0,role:'button','aria-label':label,class:r.codigo_ibge===selected?'selected':''});circle.append(node('title',{},label));
  circle.addEventListener('pointerenter',()=>onReadout(label));circle.addEventListener('focus',()=>onReadout(label));circle.addEventListener('click',()=>onSelect(r.codigo_ibge));circle.addEventListener('keydown',event=>{if(event.key==='Enter'||event.key===' '){event.preventDefault();onSelect(r.codigo_ibge);}});svg.append(circle);
 }
 container.append(svg);
}
