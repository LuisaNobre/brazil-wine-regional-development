// Uma escolha compartilhada por todos os indicadores da página, também na URL.
const allowed=new Set(['completo','sem_capital']);
let current=new URLSearchParams(location.search).get('referencia') || 'completo';
if(!allowed.has(current))current='completo';
export const getBenchmark=()=>current;
export const benchmarkLabel=()=>current==='sem_capital'?'Estado sem a capital':'Estado completo';
function synchronize(){
  for(const select of document.querySelectorAll('[data-benchmark-control]'))select.value=current;
  for(const label of document.querySelectorAll('[data-comparison-label]'))label.textContent=benchmarkLabel();
  for(const header of document.querySelectorAll('[data-reference-header]')){
    if(!header.dataset.originalText)header.dataset.originalText=header.textContent;
    header.textContent=header.dataset.originalText+(current==='sem_capital'?' · sem a capital':'');
  }
}
for(const select of document.querySelectorAll('[data-benchmark-control]'))select.addEventListener('change',()=>{
  if(!allowed.has(select.value))return;
  current=select.value;synchronize();
  const url=new URL(location.href);
  if(current==='completo')url.searchParams.delete('referencia');else url.searchParams.set('referencia',current);
  history.replaceState(null,'',url.pathname+url.search+url.hash);
  window.dispatchEvent(new CustomEvent('benchmarkchange',{detail:current}));
});
synchronize();
