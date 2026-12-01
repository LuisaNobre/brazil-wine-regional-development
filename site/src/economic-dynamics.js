import {renderDynamicsChart} from './components/dynamics-chart.mjs';
import {getBenchmark,benchmarkLabel} from './state/benchmark.mjs';
import {referenceText} from './components/reference-counts.mjs';

async function init() {
  const select=document.getElementById('dynamics-city');
  if(!select)return;
  select.disabled=true;
  try {
    const read=async suffix=>{
      const response=await fetch(new URL(`../public/data/analise-economica/dinamismo-polos${suffix}.json`,import.meta.url));
      if(!response.ok)throw new Error('Dados indisponíveis');
      return response.json();
    };
    const [full,withoutCapital]=await Promise.all([read(''),read('-sem-capitais')]);
    const datasets={completo:full,sem_capital:withoutCapital};
    const timeline=await fetch(new URL('../public/data/analise-economica/trajetoria-cadastral-polos.json',import.meta.url))
      .then(response=>response.ok?response.json():null).catch(()=>null);
    const update=()=>{
      const payload=datasets[getBenchmark()];
      const fragments=payload.apresentacao;
      for(const [id,key] of [['pc-table-body','pc_table'],['services-table-body','services_table'],['pc-reading','pc_reading'],['services-reading','services_reading'],['pc-findings','pc_findings']]){
        const node=document.getElementById(id);if(node&&fragments)node.innerHTML=fragments[key];
      }
      for(const prefix of ['pc','services']){
        const caption=document.getElementById(prefix+'-table-caption');
        if(!caption.dataset.originalText)caption.dataset.originalText=caption.textContent;
        caption.textContent=caption.dataset.originalText+' · '+benchmarkLabel().toLowerCase();
      }
      const append=(id,text)=>{const p=document.createElement('p');p.textContent=text;document.getElementById(id)?.append(p);};
      for(const [indicator,id,label] of [['pib_per_capita','pc-reading','Crescimento nominal do PIB per capita, 2002–2023'],['servicos','services-reading','Crescimento nominal dos serviços, 2002–2021']]){
        const pairs=payload.municipios.map(r=>({own:{v:r.indicadores[indicator].crescimento_municipal_pct},state:{v:r.indicadores[indicator].crescimento_estadual_pct}}));
        append(id,`${label}, em relação ao respectivo ${benchmarkLabel().toLowerCase()}: ${referenceText(pairs,'v')}`);
      }
      const levels=payload.municipios.map(r=>({own:{v:r.serie.find(p=>p.ano===2023)?.pib_per_capita},state:{v:payload.estados[r.uf].find(p=>p.ano===2023)?.pib_per_capita}}));
      append('pc-findings',`PIB per capita em 2023, comparado ao respectivo ${benchmarkLabel().toLowerCase()}: ${referenceText(levels,'v')}`);
      const city=payload.municipios.find(r=>r.codigo_ibge===select.value) || null;
      renderDynamicsChart({payload,municipality:city,indicator:'pib_per_capita',prefix:'pc',end:2023,timeline});
      renderDynamicsChart({payload,municipality:city,indicator:'servicos',prefix:'services',end:2021,timeline});
      for(const row of document.querySelectorAll('#dinamismo tr[data-municipio]')) row.classList.toggle('dynamics-highlight',row.dataset.municipio===city?.codigo_ibge);
    };
    select.addEventListener('change',update);update();select.disabled=false;
    window.addEventListener('benchmarkchange',update);
    if('ResizeObserver' in window){
      let previousWidth=document.getElementById('dinamismo').clientWidth;
      new ResizeObserver(entries=>{
        const width=Math.round(entries[0].contentRect.width);
        if(width!==previousWidth){previousWidth=width;update();}
      }).observe(document.getElementById('dinamismo'));
    }
  } catch(error) {
    for(const prefix of ['pc','services']) {
      document.getElementById(prefix+'-chart').textContent='Gráfico indisponível. Consulte os resultados na tabela abaixo.';
      document.getElementById(prefix+'-year').disabled=true;
    }
    console.warn('Não foi possível carregar as trajetórias econômicas.',error);
  }
}
init();
