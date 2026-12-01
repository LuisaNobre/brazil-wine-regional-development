export function referenceCounts(pairs,metric){
  const valid=pairs.filter(p=>Number.isFinite(p.own[metric])&&Number.isFinite(p.state[metric]));
  let above=0,below=0,equal=0;
  for(const p of valid){const delta=p.own[metric]-p.state[metric];if(Math.abs(delta)<=1e-9)equal++;else if(delta>0)above++;else below++;}
  return {above,below,equal,n:valid.length,missing:pairs.length-valid.length};
}
export function referenceText(pairs,metric){
  const c=referenceCounts(pairs,metric);
  if(!c.n)return `Nenhum dos ${pairs.length} municípios tem dados válidos para comparação.`;
  return `${c.above} acima, ${c.below} abaixo${c.equal?`, ${c.equal} empatado${c.equal===1?'':'s'}`:''} (n=${c.n}${c.missing?`; ${c.missing} sem comparação válida`:''}).`;
}
