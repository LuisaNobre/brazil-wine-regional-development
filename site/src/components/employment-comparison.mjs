export const mean=values=>{const valid=values.filter(Number.isFinite);return valid.length?valid.reduce((a,b)=>a+b,0)/valid.length:null;};

// Each municipality has equal weight. References repeat its own UF, not each UF once.
export function averagePair(pairs){
  function average(side){
    const result={};
    for(const key of ['vinculos','idades_validas','porte_valido','idade_media','jovens_ate29_pct','por_mil_habitantes','remuneracao_media','participacao_pct','ql']){
      const valid=pairs.filter(p=>Number.isFinite(p.own[key])&&Number.isFinite(p.state[key]));
      result[key]=mean(valid.map(p=>p[side][key]));
      result[key+'_n']=valid.length;
    }
    for(const list of ['portes','idades']){
      result[list]=(pairs[0]?.own[list]||[]).map((row,i)=>{
        const item={faixa:row.faixa,remuneracao_mediana:null};
        for(const key of ['vinculos','percentual','remuneracoes_validas','remuneracao_media']){
          const valid=pairs.filter(p=>Number.isFinite(p.own[list][i][key])&&Number.isFinite(p.state[list][i][key]));
          item[key]=mean(valid.map(p=>p[side][list][i][key]));
          item[key+'_n']=valid.length;
        }
        item.poucas_observacoes=pairs.some(p=>p[side][list][i].poucas_observacoes);
        return item;
      });
    }
    return result;
  }
  return {own:average('own'),state:average('state')};
}

export function comparisonSummary(pairs,metric,threshold){
  const valid=pairs.filter(p=>Number.isFinite(p.own[metric])&&Number.isFinite(p.state[metric]));
  const deltas=valid.map(p=>({...p,delta:p.own[metric]-p.state[metric]}));
  const groupMean=mean(valid.map(p=>p.own[metric]));
  return {n:valid.length,above:deltas.filter(p=>p.delta>0).length,
    aboveGroup:valid.filter(p=>p.own[metric]>groupMean).length,groupMean,
    high:deltas.filter(p=>p.delta>=threshold).length,low:deltas.filter(p=>p.delta<=-threshold).length,
    meanDelta:mean(deltas.map(p=>p.delta)),largest:deltas.sort((a,b)=>b.delta-a.delta)[0]};
}
