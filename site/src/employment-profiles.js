import {getBenchmark,benchmarkLabel} from './state/benchmark.mjs';
import {averagePair,comparisonSummary} from './components/employment-comparison.mjs';
import {referenceText} from './components/reference-counts.mjs';
const $=id=>document.getElementById(id);
const fmt=(v,d=1)=>Number.isFinite(v)?new Intl.NumberFormat('pt-BR',{minimumFractionDigits:d,maximumFractionDigits:d}).format(v):'—';
const el=(tag,text,cls)=>{const x=document.createElement(tag);if(text!=null)x.textContent=text;if(cls)x.className=cls;return x;};
const colors=['#722b49','#9f5577','#cfa4b9','#426e67','#2c534e','#806b38'];

function stacks(target,legend,own,state,labels,name,reference,colorIndices=labels.map((_,i)=>i)){
  $(legend).replaceChildren(...labels.map((label,i)=>{const item=el('span');const swatch=el('i');swatch.style.background=colors[colorIndices[i]];item.append(swatch,el('span',label));return item;}));
  const box=$(target);box.replaceChildren();
  for(const [title,rows] of (Array.isArray(name)?name:[[name,own],[reference,state]])){
    const line=el('div',null,'profiles-stack-row');line.append(el('strong',title));
    const valid=rows.some(r=>r.percentual!==null);
    if(!valid){line.append(el('span','Sem vínculos com informação válida','profiles-empty'));box.append(line);continue;}
    const track=el('div',null,'profiles-stack');track.setAttribute('role','img');track.setAttribute('aria-label',title+': '+rows.map(r=>r.faixa+' '+fmt(r.percentual)+'%').join('; '));
    rows.forEach((r,i)=>{if(r.percentual<=0)return;const color=colorIndices[i];const part=el('span',r.percentual>=9?fmt(r.percentual)+'%':null);part.style.width=r.percentual+'%';part.style.background=colors[color];if(color===2){part.style.color='#302c31';part.style.textShadow='none';}part.title=`${r.faixa}: ${r.vinculos} vínculos (${fmt(r.percentual)}%)`;track.append(part);});
    line.append(track);box.append(line);
  }
}
function distributions(target,own,state,average=false){
  $(target).replaceChildren(...own.map((r,i)=>{const row=el('tr');const heading=el('th',r.faixa);heading.scope='row';row.append(heading);for(const value of [fmt(r.vinculos,average?1:0),fmt(r.percentual,2),fmt(state[i].vinculos,average?1:0),fmt(state[i].percentual,2)])row.append(el('td',value,'numeric'));return row;}));
}
function comparative(target,rows,metric,money=false){
  const box=$(target);box.replaceChildren();
  const max=money?Math.max(1,...rows.flatMap(r=>[r.own[metric],r.state[metric]]).filter(Number.isFinite)):100;
  for(const item of rows){
    const row=el('div',null,'employment-bar-row');row.append(el('strong',item.label));const pair=el('div',null,'employment-bar-pair');
    for(const [kind,record] of [['municipal',item.own],['state',item.state]]){
      const value=record[metric],line=el('div',null,`employment-bar-line ${kind}`),track=el('span',null,'employment-bar-track');
      if(Number.isFinite(value)){const bar=el('i');bar.style.width=100*value/max+'%';track.append(bar);}
      const valid=record.remuneracoes_validas;
      const text=value!==null?(money?'R$ ':'')+fmt(value,money?2:1)+(money?'':'%'):money?(valid>0&&valid<5?'Não divulgado (n<5)':'Sem remuneração válida'):'Sem idade válida';
      line.append(el('span',kind==='municipal'?'Município':item.uf,'employment-bar-label'),track,el('span',text,'employment-bar-value'));pair.append(line);
    }
    row.append(pair);box.append(row);
  }
}

async function init(){
  if(!$('profiles-city'))return;
  const city=$('profiles-city'),activity=$('profiles-activity'),age=$('profiles-age-filter');city.disabled=true;activity.disabled=true;age.disabled=true;
  try{
    const read=async suffix=>{const r=await fetch(new URL(`../public/data/analise-economica/perfis-emprego-2025${suffix}.json`,import.meta.url));if(!r.ok)throw new Error('Perfis indisponíveis');return r.json();};
    const [full,excluded]=await Promise.all([read(''),read('-sem-capitais')]);const variants={completo:full,sem_capital:excluded};
    city.prepend(new Option('Todos os 14 municípios','all'),new Option('Média dos 14 municípios','mean'));
    city.value='all';
    age.replaceChildren(new Option('Todas as faixas etárias','all'),...full.faixas_etarias.map((label,i)=>new Option(label,String(i))));
    age.value='all';
    const render=()=>{
      const data=variants[getBenchmark()],group=activity.value;
      const ageIndex=age.value==='all'?null:Number(age.value),ageLabel=ageIndex===null?'jovens de até 29 anos':data.faixas_etarias[ageIndex].toLowerCase();
      const ageRecord=record=>ageIndex===null?record:{...record,jovens_ate29_pct:record.idades[ageIndex].percentual};
      const pairs=data.municipios.map(r=>({label:`${r.municipio} · ${r.uf}`,uf:r.uf,place:r,own:ageRecord(r.atividades[group]),state:ageRecord(data.estados[r.uf].atividades[group])}));
      const all=city.value==='all',averaged=city.value==='mean',aggregate=all||averaged;
      const selected=pairs.find(p=>p.place.codigo_ibge===city.value);
      const {own,state}=aggregate?averagePair(pairs):selected;
      const place=aggregate?{municipio:'Média dos 14 municípios',uf:'Referência'}:selected.place;
      const reference=aggregate?'Média das referências estaduais':getBenchmark()==='sem_capital'?`${place.uf} sem ${data.referencia.capitais[place.uf].nome}`:`Estado · ${place.uf}`;
      for(const [id,key] of [['profiles-size-reading','porte'],['profiles-age-reading','idade'],['profiles-wage-reading','remuneracao']])$(id).innerHTML=ageIndex!==null&&key!=='porte'?'':data.interpretacoes[group][key];
      for(const label of document.querySelectorAll('[data-profiles-reference-label]'))label.textContent=benchmarkLabel();
      stacks('profiles-size-bars','profiles-size-legend',own.portes,state.portes,data.faixas_porte,place.municipio,reference);
      distributions('profiles-size-table',own.portes,state.portes,averaged);
      $('profiles-size-coverage').textContent=`Porte válido: ${own.porte_valido} de ${own.vinculos} vínculos municipais e ${state.porte_valido} de ${state.vinculos} na referência. Portes ignorados ou inconsistentes ficam fora da distribuição.`;
      stacks('profiles-age-bars','profiles-age-legend',own.idades,state.idades,data.faixas_etarias,place.municipio,reference);
      distributions('profiles-age-table',own.idades,state.idades,averaged);
      $('profiles-age-coverage').textContent=`Idade válida: ${own.idades_validas} de ${own.vinculos} vínculos municipais e ${state.idades_validas} de ${state.vinculos} na referência.`;
      $('profiles-age-summary').textContent=`Idade média: ${place.municipio}, ${fmt(own.idade_media)} anos; ${reference}, ${fmt(state.idade_media)} anos. Jovens de até 29 anos: ${fmt(own.jovens_ate29_pct)}% e ${fmt(state.jovens_ate29_pct)}%, respectivamente.`;
      const meanProfile=averagePair(pairs);
      comparative('profiles-young-chart',averaged?[{label:`Média dos 14 municípios (n=${meanProfile.own.jovens_ate29_pct_n})`,uf:'Média UF',...meanProfile}]:[...pairs.map(p=>({...p,label:`${p.label} (n=${p.own.idades_validas})`})),{label:`Média dos 14 municípios (n=${meanProfile.own.jovens_ate29_pct_n})`,uf:'Média UF',...meanProfile}],'jovens_ate29_pct');
      if(all){
        for(const [target,legend,list,labels] of [['profiles-size-bars','profiles-size-legend','portes',data.faixas_porte],['profiles-age-bars','profiles-age-legend','idades',data.faixas_etarias]]){
          stacks(target,legend,null,null,labels,pairs.flatMap(p=>[[p.label,p.own[list]],[`${p.uf} · ${benchmarkLabel()}`,p.state[list]]]),reference);
        }
      }
      for(const id of ['profiles-size-bars','profiles-age-bars'])$(id).classList.toggle('profiles-overview',all);
      comparative('profiles-wage-chart',(all?pairs:[{label:place.municipio,uf:place.uf,own,state}]).flatMap(p=>p.own.idades.map((r,i)=>({label:`${p.label} · ${r.faixa}`,uf:p.uf,own:r,state:p.state.idades[i]}))),'remuneracao_media',true);
      $('profiles-wage-table').replaceChildren(...own.idades.map((r,i)=>{
        const s=state.idades[i],row=el('tr');const heading=el('th',r.faixa);heading.scope='row';row.append(heading);
        const cells=[fmt(r.remuneracoes_validas,averaged?1:0),fmt(r.remuneracao_media,2),fmt(r.remuneracao_mediana,2),fmt(s.remuneracoes_validas,averaged?1:0),fmt(s.remuneracao_media,2),fmt(r.diferenca_pct,1)];
        for(const value of cells)row.append(el('td',value,'numeric'));
        const notes=[];if(r.remuneracao_suprimida||s.remuneracao_suprimida)notes.push('Remuneração não divulgada (n<5)');if(r.poucas_observacoes||s.poucas_observacoes){notes.push('Poucas observações (5–19)');row.classList.add('profiles-small-sample');}
        row.append(el('td',notes.join('; ')||((r.remuneracoes_validas===0)?'Sem remuneração municipal válida':'—')));return row;
      }));
      const name=data.atividades.find(g=>g.id===group).nome;
      // Keep all municipal detail visible in overview; the aggregate has no invented median.
      for(const [id,list] of [['profiles-size-table','portes'],['profiles-age-table','idades']]){
        if(all){
          const body=$(id);body.replaceChildren();
          for(const p of pairs)for(const [i,r] of p.own[list].entries()){
            const row=el('tr');row.append(el('th',`${p.label} · ${r.faixa}`));
            for(const v of [fmt(r.vinculos,0),fmt(r.percentual,2),fmt(p.state[list][i].vinculos,0),fmt(p.state[list][i].percentual,2)])row.append(el('td',v,'numeric'));
            body.append(row);
          }
        }
      }
      if(all){
        const body=$('profiles-wage-table');body.replaceChildren();
        for(const p of pairs)for(const [i,r] of p.own.idades.entries()){
          const s=p.state.idades[i],row=el('tr');row.append(el('th',`${p.label} · ${r.faixa}`));
          for(const v of [fmt(r.remuneracoes_validas,0),fmt(r.remuneracao_media,2),fmt(r.remuneracao_mediana,2),fmt(s.remuneracoes_validas,0),fmt(s.remuneracao_media,2),fmt(r.diferenca_pct,1)])row.append(el('td',v,'numeric'));
          row.append(el('td',r.remuneracao_suprimida||s.remuneracao_suprimida?'Remuneração não divulgada (n<5)':r.poucas_observacoes||s.poucas_observacoes?'Poucas observações (5–19)':'—'));body.append(row);
        }
      }
      const summary=comparisonSummary(pairs,'jovens_ate29_pct',5);
      const text=summary.n?`Em ${name.toLowerCase()}, ${summary.above} dos ${summary.n} polos com idade válida têm participação de ${ageLabel} maior que a respectiva referência estadual. ${summary.high} ficam pelo menos 5 pontos percentuais acima e ${summary.low} pelo menos 5 pontos abaixo. A média simples dos polos é ${fmt(summary.groupMean)}%; ${summary.aboveGroup} municípios ficam acima dela. A diferença média em relação às referências estaduais é ${fmt(summary.meanDelta)} pontos percentuais.`:'Não há municípios com idade válida para esta comparação.';
      $('profiles-age-reading').append(el('p',text));
      $('profiles-age-reading').append(el('p',`Participação de ${ageLabel}, em relação ao respectivo ${benchmarkLabel().toLowerCase()}: ${referenceText(pairs,'jovens_ate29_pct')}`));
      const bandIndices=ageIndex===null?data.faixas_etarias.map((_,i)=>i):[ageIndex];
      const bandCounts=metric=>bandIndices.map(i=>`${data.faixas_etarias[i]}: ${referenceText(pairs.map(p=>({own:{v:p.own.idades[i][metric]},state:{v:p.state.idades[i][metric]}})),'v')}`).join(' ');
      $('profiles-age-reading').append(el('p',`Distribuição etária frente ao respectivo ${benchmarkLabel().toLowerCase()}: ${bandCounts('percentual')}`));
      $('profiles-wage-reading').append(el('p',`Remuneração média por faixa, frente ao respectivo ${benchmarkLabel().toLowerCase()}: ${bandCounts('remuneracao_media')} Valores suprimidos não entram nas comparações.`));
      const smallPairs=pairs.map(p=>({...p,own:{share:p.own.porte_valido>0?p.own.portes.slice(0,2).reduce((sum,r)=>sum+r.percentual,0):null},state:{share:p.state.porte_valido>0?p.state.portes.slice(0,2).reduce((sum,r)=>sum+r.percentual,0):null}}));
      const small=comparisonSummary(smallPairs,'share',5);
      $('profiles-size-reading').append(el('p',`${small.above} de ${small.n} polos com porte válido têm maior participação de vínculos em estabelecimentos de até 19 empregados que a referência estadual. ${small.high} ficam pelo menos 5 pontos percentuais acima e ${small.low} pelo menos 5 pontos abaixo. A média dos polos é ${fmt(small.groupMean)}%; ${small.aboveGroup} municípios superam essa média. Isso descreve a distribuição dos empregos, não a quantidade de empresas.`));
      $('profiles-size-reading').append(el('p',`Participação dos vínculos por porte, em relação ao respectivo ${benchmarkLabel().toLowerCase()}: ${data.faixas_porte.map((label,i)=>`${label}: ${referenceText(pairs.map(p=>({own:{v:p.own.portes[i].percentual},state:{v:p.state.portes[i].percentual}})),'v')}`).join(' ')}`));
      if(summary.largest)$('profiles-age-reading').append(el('p',`A maior diferença é de ${summary.largest.label}: ${fmt(summary.largest.own.jovens_ate29_pct)}% dos vínculos são de ${ageLabel}, frente a ${fmt(summary.largest.state.jovens_ate29_pct)}% na referência (${fmt(summary.largest.delta)} pontos percentuais). O corte de 5 pontos é apenas descritivo, sem teste de significância.`));
      if(aggregate){
        const note='Médias simples entre municípios, sem ponderação pelo número de vínculos. Cada UF entra uma vez por polo que representa. Valores ausentes ou suprimidos não entram na média; cada comparação usa os mesmos municípios dos dois lados. Medianas não são agregadas.';
        $('profiles-size-coverage').textContent=note;
        $('profiles-age-coverage').textContent=`${note} Participação de ${ageLabel}: ${own.jovens_ate29_pct_n} de 14 municípios válidos.`;
        $('profiles-age-summary').textContent=text;
        if(averaged){
          $('profiles-wage-table').querySelectorAll('tr').forEach((row,i)=>{
            const r=own.idades[i],s=state.idades[i];row.children[6].textContent=fmt(Number.isFinite(r.remuneracao_media)&&s.remuneracao_media>0?100*(r.remuneracao_media/s.remuneracao_media-1):null,1);
            row.lastElementChild.textContent=`Média de ${r.remuneracao_media_n} de 14 municípios; mediana não agregada`;
          });
          for(const [id,list] of [['profiles-size-table','portes'],['profiles-age-table','idades']])$(id).querySelectorAll('tr').forEach((row,i)=>{row.firstChild.textContent+=` (n=${own[list][i].percentual_n}/14)`;});
        }
      }
      for(const prefix of ['size','age','wage'])$('profiles-'+prefix+'-caption').textContent=`${place.municipio} · ${name} · ${benchmarkLabel().toLowerCase()}`;
      if(all)for(const prefix of ['size','age','wage'])$('profiles-'+prefix+'-caption').textContent=`Todos os 14 municípios · ${name} · ${benchmarkLabel().toLowerCase()}`;
      $('profiles-share-title').textContent=`Participação de ${ageLabel} nos 14 polos`;
      $('profiles-age-filter-note').textContent=ageIndex===null?'Todas as faixas estão visíveis. O indicador sintético destaca jovens de até 29 anos.':'A participação da faixa selecionada mantém como denominador todos os vínculos com idade válida; não é recalculada para 100%. O perfil por porte não muda com este filtro.';
      if(ageIndex!==null){
        const filter=rows=>[rows[ageIndex]];
        stacks('profiles-age-bars','profiles-age-legend',filter(own.idades),filter(state.idades),[data.faixas_etarias[ageIndex]],all?pairs.flatMap(p=>[[p.label,filter(p.own.idades)],[`${p.uf} · ${benchmarkLabel()}`,filter(p.state.idades)]]):place.municipio,reference,[ageIndex]);
        for(const id of ['profiles-age-table','profiles-wage-table','profiles-wage-chart']){
          const box=$(id);box.replaceChildren(...Array.from(box.children).filter((_,i)=>i%data.faixas_etarias.length===ageIndex));
        }
        $('profiles-age-summary').textContent=text;
        for(const prefix of ['age','wage'])$('profiles-'+prefix+'-caption').textContent+=` · ${data.faixas_etarias[ageIndex]}`;
      }
      $('profiles-data-download').href=new URL(`../public/data/analise-economica/perfis-emprego-2025${getBenchmark()==='sem_capital'?'-sem-capitais':''}.json`,import.meta.url).href;
    };
    city.addEventListener('change',render);activity.addEventListener('change',render);age.addEventListener('change',render);window.addEventListener('benchmarkchange',render);
    render();city.disabled=false;activity.disabled=false;age.disabled=false;
  }catch(error){$('profiles-error').hidden=false;$('profiles-error').textContent='Os perfis complementares estão indisponíveis. As análises anteriores permanecem disponíveis.';console.warn(error);}
}
init();
