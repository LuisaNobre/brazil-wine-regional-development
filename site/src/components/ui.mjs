export const fmt=(value,digits=0)=>new Intl.NumberFormat('pt-BR',{maximumFractionDigits:digits}).format(value);
export const normalize=value=>String(value??'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase();
export function el(tag,text,className){const node=document.createElement(tag);if(text!=null)node.textContent=text;if(className)node.className=className;return node;}
export async function fetchJson(path){const response=await fetch(new URL(path,document.baseURI));if(!response.ok)throw new Error(`${path}: HTTP ${response.status}`);return response.json();}
export function csvDownload(rows,columns,filename){
 const quote=value=>{let s=Array.isArray(value)?value.join(' | '):String(value??'');if(/^[=+@\t\r]/.test(s))s="'"+s;return '"'+s.replaceAll('"','""')+'"';};
 const text=[columns.map(quote).join(';'),...rows.map(row=>columns.map(c=>quote(row[c])).join(';'))].join('\r\n');
 const url=URL.createObjectURL(new Blob(['\uFEFF'+text],{type:'text/csv;charset=utf-8'}));const a=el('a');a.href=url;a.download=filename;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
export function renderBars(container,rows,onClick){
 container.replaceChildren();const max=Math.max(1,...rows.map(r=>r.count));
 for(const row of rows){const button=el(onClick?'button':'div',null,'activity-bar');if(onClick){button.type='button';button.onclick=()=>onClick(row);}
  const label=el('span',row.name),track=el('span',null,'activity-track'),bar=el('span');bar.style.width=`${100*row.count/max}%`;track.append(bar);button.append(label,track,el('strong',fmt(row.count)));container.append(button);}
}
export function showError(error){const box=document.getElementById('page-error');if(box){box.hidden=false;box.textContent='Não foi possível carregar os dados desta página. '+error.message;}console.error(error);}
