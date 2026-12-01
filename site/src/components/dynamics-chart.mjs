const ns='http://www.w3.org/2000/svg';
const fmt=value=>new Intl.NumberFormat('pt-BR',{maximumFractionDigits:1,minimumFractionDigits:1}).format(value);
const colors=['#722b49','#267a75','#be5727','#4466a5','#8c6b21','#80609c','#ad4357','#437f46','#4e72a1','#ab651f','#8d3b82','#456c52','#99751b','#6660a8'];
function node(tag,attrs={},text){
  const element=document.createElementNS(ns,tag);
  for(const [key,value] of Object.entries(attrs))element.setAttribute(key,value);
  if(text!=null)element.textContent=text;
  return element;
}

function registrations(container,place,timeline,year){
  container.hidden=!place;
  if(!place)return;
  const current=timeline?.municipios.find(r=>r.codigo_ibge===place.codigo_ibge);
  const annual=current?.serie.find(r=>r.ano===year);
  container.replaceChildren();
  if(!annual){container.textContent='Contagens cadastrais indisponíveis para este ano.';return;}
  const heading=document.createElement('p');heading.className='registration-heading';
  heading.textContent=`${place.municipio} · registros do cadastro atual com data até o fim de ${year}`;
  const cards=document.createElement('div');cards.className='registration-cards';
  for(const [label,value,total] of [
    ['Abertura cadastral no CNPJ',annual.abertura_cnpj_ate_ano,current.datas_cnpj_validas],
    ['Concessão de produção de vinho no MAPA',annual.concessao_mapa_ate_ano,current.total_recorte],
  ]){
    const card=document.createElement('div'),title=document.createElement('span'),count=document.createElement('strong'),note=document.createElement('small');
    title.textContent=label;count.textContent=String(value);note.textContent=`de ${total} registros com data válida no recorte`;
    card.append(title,count,note);cards.append(card);
  }
  const note=document.createElement('p');note.className='registration-note';
  note.textContent=`${current.sem_data_cnpj_valida} registro(s) sem data CNPJ válida. Datas contadas separadamente; não é uma estimativa de vinícolas em funcionamento naquele ano.`;
  container.append(heading,cards,note);
}

export function renderDynamicsChart({payload,municipality,indicator,prefix,end,timeline}){
  const container=document.getElementById(prefix+'-chart');
  const legend=document.getElementById(prefix+'-legend');
  const slider=document.getElementById(prefix+'-year');
  const readout=document.getElementById(prefix+'-readout');
  const registrationBox=document.getElementById(prefix+'-registrations');
  const title=document.getElementById(prefix+'-chart-title');
  const overview=!municipality;
  const cadastral=municipality?timeline?.municipios.find(r=>r.codigo_ibge===municipality.codigo_ibge):null;
  const dualAxis=Boolean(cadastral);
  const ufKeys=Object.keys(payload.estados).sort();
  const withoutCapital=payload.referencia?.id==='sem_capital';
  const stateName=uf=>withoutCapital?`${uf} sem ${payload.referencia.capitais[uf].nome}`:`Estado · ${uf}`;
  title.textContent=`${indicator==='pib_per_capita'?'PIB per capita':'Serviços'} · ${overview?`${payload.municipios.length} municípios e ${ufKeys.length} estados${withoutCapital?' sem as capitais':''}`:`${municipality.municipio} e ${stateName(municipality.uf)}`}`;
  const series=overview?[
    ...payload.municipios.map((r,i)=>({id:r.codigo_ibge,name:`${r.municipio} · ${r.uf}`,data:r.serie,color:colors[i%colors.length],state:false})),
    ...ufKeys.map((uf,i)=>({id:uf,name:stateName(uf),data:payload.estados[uf],color:['#25252a','#553b49','#384e53','#71603c'][i],state:true})),
  ]:[
    {id:municipality.codigo_ibge,name:municipality.municipio,data:municipality.serie,color:'#722b49',state:false},
    {id:municipality.uf,name:stateName(municipality.uf),data:payload.estados[municipality.uf],color:'#625d69',state:true},
  ];
  if(dualAxis)series.push({id:'concessoes-mapa',name:'Concessões MAPA · eixo direito',data:cadastral.serie,color:'#1f786e',count:true,state:false});
  const field=indicator+'_indice';
  const width=Math.max(300,Math.min(900,container.clientWidth||900)),compact=width<550;
  const height=compact?340:420,left=compact?54:74,right=dualAxis?(compact?48:66):24,top=42,bottom=52;
  const values=series.filter(s=>!s.count).flatMap(s=>s.data.filter(r=>r.ano<=end).map(r=>r[field])).filter(Number.isFinite);
  const rawMax=Math.max(100,...values),magnitude=10**Math.floor(Math.log10(rawMax/5));
  const step=[1,2,2.5,5,10].map(n=>n*magnitude).find(n=>n>=rawMax/5),max=Math.ceil(rawMax/step)*step;
  const x=year=>left+(year-2002)/(end-2002)*(width-left-right);
  const y=value=>top+(1-value/max)*(height-top-bottom);
  const rawCountMax=dualAxis?Math.max(1,...cadastral.serie.filter(r=>r.ano<=end).map(r=>r.concessao_mapa_ate_ano)):1;
  const countMagnitude=10**Math.floor(Math.log10(rawCountMax/4));
  const countStep=Math.max(1,[1,2,5,10].map(n=>n*countMagnitude).find(n=>n>=rawCountMax/4));
  const countMax=Math.ceil(rawCountMax/countStep)*countStep;
  const yCount=value=>top+(1-value/countMax)*(height-top-bottom);
  const valueOf=(s,row)=>row?.[s.count?'concessao_mapa_ate_ano':field];
  const scale=(s,value)=>s.count?yCount(value):y(value);
  const svg=node('svg',{viewBox:`0 0 ${width} ${height}`,role:'img','aria-label':`${title.textContent}. Município e estado no eixo esquerdo, índice base 100 em 2002.${dualAxis?' Concessões de produção de vinho no MAPA acumuladas no eixo direito, em número de estabelecimentos.':''} Consulte os valores pelo controle de ano e pela legenda.`});
  svg.append(node('title',{},title.textContent));
  svg.append(node('text',{x:left,y:18,class:'dynamics-axis-title'},'Índice (2002 = 100)'));
  if(dualAxis){
    svg.append(node('text',{x:width-right,y:18,'text-anchor':'end',class:'dynamics-count-axis'},'Nº MAPA'));
    svg.append(node('line',{x1:width-right,x2:width-right,y1:top,y2:height-bottom,class:'dynamics-count-axis-line'}));
    for(let tick=0;tick<=countMax;tick+=countStep){
      svg.append(node('line',{x1:width-right,x2:width-right+5,y1:yCount(tick),y2:yCount(tick),class:'dynamics-count-axis-line'}));
      svg.append(node('text',{x:width-right+9,y:yCount(tick)+5,class:'dynamics-count-axis'},String(tick)));
    }
  }
  for(let tick=0;tick<=max+step/100;tick+=step){
    svg.append(node('line',{x1:left,x2:width-right,y1:y(tick),y2:y(tick),class:'dynamics-grid'}));
    svg.append(node('text',{x:left-12,y:y(tick)+5,'text-anchor':'end'},new Intl.NumberFormat('pt-BR').format(tick)));
  }
  for(const year of compact?[2002,2010,end]:[2002,2006,2010,2014,2018,end])svg.append(node('text',{x:x(year),y:height-23,'text-anchor':'middle'},String(year)));
  svg.append(node('line',{x1:left,x2:width-right,y1:y(100),y2:y(100),class:'dynamics-base'}));
  const cursor=node('line',{y1:top,y2:height-bottom,class:'dynamics-cursor'});
  const hidden=new Set(),paths=new Map(),dots=new Map(),labels=new Map();
  const path=s=>{
    let started=false;
    return s.data.filter(r=>r.ano<=end).map(r=>{
      const value=valueOf(s,r);
      if(!Number.isFinite(value)){started=false;return '';}
      const command=started?(s.count?'H':'L'):'M';
      const segment=started&&s.count?`${command}${x(r.ano)} V${scale(s,value)}`:`${command}${x(r.ano)},${scale(s,value)}`;
      started=true;return segment;
    }).join(' ');
  };
  let emphasizedId=null;
  const emphasize=id=>{
    emphasizedId=overview?id:null;
    const uf=payload.municipios.find(r=>r.codigo_ibge===emphasizedId)?.uf;
    const pair=new Set([emphasizedId,uf].filter(Boolean));
    for(const s of series){
      const highlighted=pair.has(s.id);
      const opacity=highlighted?'1':hidden.has(s.id)?'0':emphasizedId?'.12':'1';
      paths.get(s.id).style.opacity=opacity;
      paths.get(s.id).style.strokeWidth=highlighted?'4':s.state?'2.8':overview?'2':'3';
      if(dots.has(s.id))dots.get(s.id).style.opacity=opacity;
      if(labels.has(s.id))labels.get(s.id).parentElement.style.background=highlighted?'#f7f2f5':'';
    }
  };
  legend.replaceChildren();
  for(const s of series){
    const curve=node('path',{d:path(s),class:`dynamics-line ${s.count?'mapa-line':s.state?'state-line':'municipal-line'}`,'data-serie':s.id,'data-axis':s.count?'right':'left'});
    curve.style.stroke=s.color;curve.style.strokeWidth=s.state?'2.8':overview?'2':'3';
    curve.append(node('title',{},s.name));
    curve.addEventListener('pointerenter',()=>emphasize(s.id));curve.addEventListener('pointerleave',()=>emphasize(null));
    paths.set(s.id,curve);svg.append(curve);
    const dot=node('circle',{r:overview?3:5,class:'dynamics-series-dot','data-serie':s.id});dot.style.fill=s.color;dots.set(s.id,dot);
    dot.addEventListener('pointerenter',()=>emphasize(s.id));dot.addEventListener('pointerleave',()=>emphasize(null));
    const button=document.createElement(overview?'button':'div');button.className='dynamics-series-key';
    if(overview){button.type='button';button.setAttribute('aria-pressed','true');button.setAttribute('aria-label',`${s.name}: mostrar ou ocultar curva`);}
    const swatch=document.createElement('i');swatch.style.borderColor=s.color;if(s.state)swatch.style.borderTopStyle='dashed';
    const name=document.createElement('span');name.textContent=s.name;
    const value=document.createElement('b');value.className='series-value';labels.set(s.id,value);
    button.append(swatch,name,value);
    button.addEventListener('pointerenter',()=>emphasize(s.id));button.addEventListener('pointerleave',()=>emphasize(null));
    button.addEventListener('focus',()=>emphasize(s.id));button.addEventListener('blur',()=>emphasize(null));
    button.addEventListener('click',()=>{
      if(!overview)return;
      if(hidden.has(s.id))hidden.delete(s.id);else hidden.add(s.id);
      button.setAttribute('aria-pressed',String(!hidden.has(s.id)));
      paths.get(s.id).style.pointerEvents=hidden.has(s.id)?'none':'';
      update(Number(slider.value));emphasize(null);
    });
    legend.append(button);
  }
  svg.append(cursor,...dots.values());
  const update=year=>{
    slider.value=String(year);cursor.setAttribute('x1',x(year));cursor.setAttribute('x2',x(year));
    for(const s of series){
      const record=s.data.find(r=>r.ano===year),value=valueOf(s,record),valid=Number.isFinite(value);
      const dot=dots.get(s.id);dot.style.display=valid&&!hidden.has(s.id)?'':'none';
      if(valid){dot.setAttribute('cx',x(year));dot.setAttribute('cy',scale(s,value));}
      labels.get(s.id).textContent=valid?(s.count?String(value):fmt(value)):'—';
      paths.get(s.id).style.opacity=hidden.has(s.id)?'0':'1';
    }
    readout.textContent=`${year} · ${overview?'Índices na legenda (2002 = 100). Escolha um município para incluir a linha de concessões MAPA.':dualAxis?'Município e estado: índice no eixo esquerdo. Concessões MAPA: quantidade no eixo direito.':'Município e estado no eixo esquerdo. Contagem MAPA indisponível.'}`;
    slider.setAttribute('aria-valuetext',`${year}. ${series.filter(s=>!hidden.has(s.id)).map(s=>`${s.name}: ${labels.get(s.id).textContent}`).join('; ')}`);
    registrations(registrationBox,municipality,timeline,year);
    emphasize(emphasizedId);
  };
  slider.oninput=()=>update(Number(slider.value));
  svg.addEventListener('pointermove',event=>{
    const rect=svg.getBoundingClientRect(),px=(event.clientX-rect.left)*width/rect.width;
    update(Math.max(2002,Math.min(end,Math.round(2002+(px-left)/(width-left-right)*(end-2002)))));
    const active=event.target.dataset?.serie;if(active)emphasize(active);
  });
  container.replaceChildren(svg);update(Number(slider.value));
}
