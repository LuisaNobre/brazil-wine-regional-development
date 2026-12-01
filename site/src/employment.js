import {getBenchmark,benchmarkLabel} from './state/benchmark.mjs';
import {averagePair,comparisonSummary} from './components/employment-comparison.mjs';
import {referenceText} from './components/reference-counts.mjs';
const $=id=>document.getElementById(id);
const format=(value,digits=1)=>Number.isFinite(value)?new Intl.NumberFormat('pt-BR',{minimumFractionDigits:digits,maximumFractionDigits:digits}).format(value):'—';
const element=(tag,text,cls)=>{const node=document.createElement(tag);if(text!=null)node.textContent=text;if(cls)node.className=cls;return node;};

function bars(payload,activity,metric,target){
  const box=$(target);box.replaceChildren();
  const maximum=Math.max(1,...payload.municipios.flatMap(r=>[r.atividades[activity][metric],payload.estados[r.uf].atividades[activity][metric]]).filter(Number.isFinite));
  const money=metric==='remuneracao_media';
  const pairs=payload.municipios.map(place=>({label:place.municipio,own:place.atividades[activity],state:payload.estados[place.uf].atividades[activity]}));
  const average=averagePair(pairs);
  const places=[...payload.municipios,{municipio:`Média dos 14 polos (n=${average.own[metric+'_n']})`,uf:'Média UF',disponivel:true,atividades:{[activity]:average.own},averageState:average.state}];
  for(const place of places){
    const row=element('div',null,'employment-bar-row');
    const title=element('strong',`${place.municipio} · ${place.uf}`);
    const pair=element('div',null,'employment-bar-pair');
    for(const [kind,data] of [['municipal',place.atividades[activity]],['state',place.averageState||payload.estados[place.uf].atividades[activity]]]){
      const value=data[metric];
      const line=element('div',null,`employment-bar-line ${kind}`);
      const label=element('span',kind==='municipal'?'Município':place.uf+(payload.referencia?.id==='sem_capital'?'*':''),'employment-bar-label');
      if(kind==='state')label.title=place.averageState?'Média simples das referências dos polos válidos':payload.referencia?.id==='sem_capital'?`${place.uf} sem ${payload.referencia.capitais[place.uf].nome}`:`Estado completo · ${place.uf}`;
      const track=element('span',null,'employment-bar-track');
      if(Number.isFinite(value)){
        const fill=element('i');fill.style.width=`${100*value/maximum}%`;track.append(fill);
      }
      let description=Number.isFinite(value)?(money?'R$ ':'')+format(value,money?2:2):!place.disponivel?'Sem informação':data.vinculos===0?'Sem vínculos':'Sem remuneração válida';
      const number=element('span',description,'employment-bar-value');
      if(money&&data.remuneracoes_validas!=null)number.title=`${data.remuneracoes_validas} vínculos com remuneração válida`;
      line.append(label,track,number);pair.append(line);
    }
    row.append(title,pair);box.append(row);
  }
}

async function init(){
  const select=$('employment-activity');if(!select)return;select.disabled=true;
  try{
    const read=async suffix=>{
      const response=await fetch(new URL(`../public/data/analise-economica/emprego-vitivinicola-2025${suffix}.json`,import.meta.url));
      if(!response.ok)throw new Error('Dados de emprego indisponíveis');
      return response.json();
    };
    const [full,withoutCapital]=await Promise.all([read(''),read('-sem-capitais')]);
    const datasets={completo:full,sem_capital:withoutCapital};
    let payload=datasets[getBenchmark()],sort='municipio',ascending=true;
    const fields=['vinculos','estado_vinculos','por_mil_habitantes','estado_por_mil_habitantes','remuneracao_media','estado_remuneracao_media','participacao_pct','estado_participacao_pct','ql','ano_populacao'];
    function table(){
      const activity=select.value;
      const records=payload.municipios.map(place=>{
        const result={...place,...place.atividades[activity]};
        for(const [key,value] of Object.entries(payload.estados[place.uf].atividades[activity]))result['estado_'+key]=value;
        return result;
      });
      records.sort((a,b)=>{
        const av=a[sort],bv=b[sort];if(av==null&&bv==null)return a.municipio.localeCompare(b.municipio,'pt-BR');
        if(av==null)return 1;if(bv==null)return -1;
        return (typeof av==='string'?av.localeCompare(bv,'pt-BR'):av-bv)*(ascending?1:-1);
      });
      const body=$('employment-table-body');body.replaceChildren();
      for(const r of records){
        const row=element('tr');row.dataset.municipio=r.codigo_ibge;
        const name=element('th',r.municipio);name.scope='row';row.append(name,element('td',r.uf));
        for(const key of fields){
          const value=r[key];const digits=key.includes('vinculos')||key==='ano_populacao'?0:key.includes('remuneracao')?2:2;
          const cell=element('td',format(value,digits),'numeric');
          if(!r.disponivel&&key!=='ano_populacao')cell.title='Informação RAIS ainda não disponível';
          if(key.includes('remuneracao')){const valid=key.startsWith('estado_')?r.estado_remuneracoes_validas:r.remuneracoes_validas;cell.title=valid==null?'Informação indisponível':`${valid} vínculos com remuneração válida`;}
          row.append(cell);
        }
        body.append(row);
      }
      const activityName=payload.atividades.find(g=>g.id===activity).nome;
      $('employment-table-caption').textContent=`${activityName} · ${benchmarkLabel().toLowerCase()} · 2025`;
      $('employment-table-note').textContent=`${activityName}. 14 municípios; ${payload.municipios.filter(r=>r.disponivel).length} com informação RAIS disponível. Referência: ${benchmarkLabel().toLowerCase()}. Ordenação ${ascending?'crescente':'decrescente'}.`;
      for(const header of document.querySelectorAll('#emprego th[data-sort]'))header.setAttribute('aria-sort',header.dataset.sort===sort?(ascending?'ascending':'descending'):'none');
    }
    const render=()=>{
      payload=datasets[getBenchmark()];
      const fragments=payload.apresentacao;
      for(const [id,key] of [['employment-heat-body','heat_rows'],['employment-reading','reading'],['employment-intensity-reading','intensity_reading'],['employment-pay-reading','pay_reading']]){
        if(fragments)$(id).innerHTML=fragments[key];
      }
      $('employment-heat-caption').textContent=`Quociente locacional por município e atividade · ${benchmarkLabel().toLowerCase()} = 1`;
      for(const label of document.querySelectorAll('[data-employment-state-label]'))label.textContent=benchmarkLabel();
      $('employment-data-download').href=new URL(`../public/data/analise-economica/emprego-vitivinicola-2025${getBenchmark()==='sem_capital'?'-sem-capitais':''}.json`,import.meta.url).href;
      const label=payload.atividades.find(g=>g.id===select.value).nome;
      $('employment-intensity-title').textContent=`${label} · vínculos por mil habitantes`;
      $('employment-pay-title').textContent=`${label} · remuneração média mensal nominal`;
      bars(payload,select.value,'por_mil_habitantes','employment-intensity');
      bars(payload,select.value,'remuneracao_media','employment-pay');table();
      const pairs=payload.municipios.map(p=>({label:`${p.municipio} · ${p.uf}`,own:p.atividades[select.value],state:payload.estados[p.uf].atividades[select.value]}));
      for(const [id,metric,unit,threshold] of [['employment-intensity-reading','por_mil_habitantes','vínculos por mil habitantes',5],['employment-pay-reading','remuneracao_media','reais mensais',500]]){
        const summary=comparisonSummary(pairs,metric,threshold);
        $(id).append(element('p',`${label}, comparado ao respectivo ${benchmarkLabel().toLowerCase()}: ${referenceText(pairs,metric)} A média simples dos municípios é ${format(summary.groupMean,2)} ${unit}; ${summary.aboveGroup} ficam acima dessa média. ${summary.high} superam o estado em pelo menos ${threshold} ${unit} e ${summary.low} ficam abaixo por pelo menos esse valor. Esses cortes são descritivos, sem teste de significância.`));
      }
      const specialization=payload.atividades.map(a=>`${a.nome}: ${referenceText(payload.municipios.map(p=>({own:{v:p.atividades[a.id].ql},state:{v:1}})),'v')}`).join(' ');
      $('employment-reading').append(element('p',`Especialização relativa ao ${benchmarkLabel().toLowerCase()} (QL = 1): ${specialization}`));
      $('employment-intensity-reading').append(element('p',`Participação de ${label.toLowerCase()} no emprego formal municipal, comparada à participação no respectivo ${benchmarkLabel().toLowerCase()}: ${referenceText(pairs,'participacao_pct')}`));
    };
    select.addEventListener('change',render);
    window.addEventListener('benchmarkchange',render);
    for(const header of document.querySelectorAll('#emprego th[data-sort]'))header.querySelector('button').addEventListener('click',()=>{
      if(sort===header.dataset.sort)ascending=!ascending;else{sort=header.dataset.sort;ascending=['municipio','uf','ano_populacao'].includes(sort);}table();
    });
    $('employment-sort-reset').addEventListener('click',()=>{sort='municipio';ascending=true;table();});
    render();select.disabled=false;
  }catch(error){$('employment-error').hidden=false;$('employment-error').textContent='Não foi possível carregar os gráficos e a tabela de emprego. O mapa de calor permanece disponível.';console.warn(error);}
}
init();
