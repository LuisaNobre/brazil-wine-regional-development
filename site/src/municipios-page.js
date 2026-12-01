import {el,fmt,fetchJson,csvDownload,showError} from './components/ui.mjs';
import {municipalMap} from './components/municipal-map.mjs';
import {renderScatter} from './components/scatter.mjs';
import {comparisonRows,bases} from './state/municipal-state.mjs';
import {territoryControl} from './components/territory.mjs';
import {parseTerritory,territoryQuery} from './state/territory.mjs';
const $=id=>document.getElementById(id),params=new URLSearchParams(location.search);
const state={base:params.get('base')||'sipeagro_cantina',indicador:params.get('indicador')||'turismo_peso',ano:params.get('ano'),grupo:params.get('grupo')||'',q:params.get('q')||'',log:params.get('log')!=='0'};
state.ufs=parseTerritory(params);
let all=[],rows=[],metadata,map,selected=null,territory;
function period(){return state.ano==='arquivo'?'Referência não confirmada':state.ano;}
function draw(){renderScatter($('mun-scatter'),rows,{log:state.log,unit:metadata.indicadores[state.indicador].unidade,selected,onSelect:select,onReadout:text=>$('mun-readout').textContent=text});}
function select(code){selected=code;const r=rows.find(r=>r.codigo_ibge===code);if(!r)return;map?.select(code);draw();const box=$('mun-detail');box.replaceChildren(el('h3',r.municipio+' · '+r.uf));
 const info=[['Base de contagem',bases[state.base]],['CNPJs relacionados',fmt(r.contagem)],['Indicador',metadata.indicadores[state.indicador].nome],['Valor',r.valor==null?'Sem valor disponível':`${fmt(r.valor,3)} ${metadata.indicadores[state.indicador].unidade}`],['Período do indicador',period()],['Corede',r.corede||'Não informado']];const dl=el('dl');for(const [key,value] of info)dl.append(el('dt',key),el('dd',value));box.append(dl,el('p','As contagens cadastrais têm referência temporal não confirmada. A comparação é descritiva e não estima o efeito da atividade sobre o indicador.'));}
function updateYears(){const available=metadata.indicadores[$('mun-indicator').value].anos;$('mun-year').replaceChildren();for(const year of available){const option=el('option',year==='arquivo'?'Referência não confirmada':year);option.value=year;$('mun-year').append(option);}state.ano=available.includes(String(state.ano))?String(state.ano):available.at(-1);$('mun-year').value=state.ano;}
function apply(){state.base=$('mun-base').value;state.indicador=$('mun-indicator').value;state.ano=$('mun-year').value;state.grupo=$('mun-group').value;state.q=$('mun-search').value;state.log=$('mun-log').checked;
 const query=new URLSearchParams();for(const key of ['base','indicador','ano','grupo','q'])if(state[key])query.set(key,state[key]);if(!state.log)query.set('log','0');territoryQuery(query,state.ufs);history.replaceState(null,'',location.pathname+'?'+query);
 rows=comparisonRows(all,state);const valid=rows.filter(r=>r.valor!=null);$('mun-total').textContent=fmt(rows.length);$('mun-pairs').textContent=fmt(valid.length);$('mun-with').textContent=fmt(rows.filter(r=>r.contagem>0).length);$('mun-missing').textContent=fmt(rows.length-valid.length);
 const indicator=metadata.indicadores[state.indicador];$('mun-indicator-note').textContent=`${indicator.nome} · ${indicator.fonte} · período: ${period()} · unidade: ${indicator.unidade}. ${indicator.nota} Cobertura disponível: ${indicator.ufs_disponiveis.join(', ')}. ${valid.length===0?'Nenhum valor disponível para o território e período escolhidos.':''}`;$('mun-map-unit').textContent=indicator.unidade;$('scatter-title').textContent='Atividade ligada ao vinho e '+indicator.nome;
 $('mun-count-label').textContent=bases[state.base];$('mun-value-label').textContent=indicator.nome;draw();map?.update(rows.map(r=>[r.codigo_ibge,r.valor]),indicator.unidade);
 const body=$('mun-table');body.replaceChildren();for(const r of [...rows].sort((a,b)=>(b.valor??-Infinity)-(a.valor??-Infinity)||a.municipio.localeCompare(b.municipio,'pt-BR'))){const tr=el('tr'),name=el('td'),button=el('button',r.municipio+' · '+r.uf);button.type='button';button.onclick=()=>select(r.codigo_ibge);name.append(button);tr.append(name,el('td',r.corede||'—'),el('td',fmt(r.contagem),'number'),el('td',r.valor==null?'Não disponível':fmt(r.valor,3),'number'),el('td',period()));body.append(tr);}
 $('mun-table-note').textContent=`${fmt(rows.length)} municípios; ${fmt(valid.length)} com indicador disponível. Contagem por CNPJ relacionado ao município, sem duplicação por atividade. Dados sem valor permanecem na tabela.`;
 $('mun-detail').replaceChildren();if(selected&&rows.some(r=>r.codigo_ibge===selected))select(selected);else{selected=null;map?.select(null);}
}
async function start(){try{
 const [data,boundaries]=await Promise.all([fetchJson('./public/data/municipios-indicadores.json'),fetchJson('./public/data/municipios-br.geojson')]);all=data.records;metadata=data.metadata;territory=territoryControl(await fetchJson('./public/data/estados.json'),state.ufs,ufs=>{state.ufs=ufs;selected=null;apply();map?.territory(ufs);});
 for(const [key,value] of Object.entries(metadata.indicadores)){const option=el('option',value.nome);option.value=key;$('mun-indicator').append(option);}
 if(!metadata.indicadores[state.indicador])state.indicador='turismo_peso';if(!bases[state.base])state.base='sipeagro_cantina';
 $('mun-base').value=state.base;$('mun-indicator').value=state.indicador;$('mun-group').value=state.grupo;$('mun-search').value=state.q;$('mun-log').checked=state.log;updateYears();
 $('mun-controls').onsubmit=e=>e.preventDefault();for(const id of ['mun-base','mun-year','mun-group','mun-log'])$(id).onchange=apply;$('mun-search').oninput=apply;$('mun-indicator').onchange=()=>{updateYears();apply();};
 $('mun-reset').onclick=()=>{$('mun-base').value='sipeagro_cantina';$('mun-indicator').value='turismo_peso';state.ano=null;updateYears();$('mun-group').value='';$('mun-search').value='';$('mun-log').checked=true;selected=null;territory.reset();};
 $('mun-download').onclick=()=>csvDownload(rows.map(r=>({codigo_ibge:r.codigo_ibge,uf:r.uf,municipio:r.municipio,corede:r.corede,base_contagem:bases[state.base],cnpjs:r.contagem,indicador:metadata.indicadores[state.indicador].nome,fonte_indicador:metadata.indicadores[state.indicador].fonte,periodo_indicador:period(),unidade:metadata.indicadores[state.indicador].unidade,valor:r.valor,referencia_cadastro:'Não confirmada'})),['codigo_ibge','uf','municipio','corede','base_contagem','cnpjs','indicador','fonte_indicador','periodo_indicador','unidade','valor','referencia_cadastro'],'comparacao-municipal.csv');
 map=municipalMap('mun-map',boundaries,new Map(all.map(r=>[r.codigo_ibge,r.municipio+' / '+r.uf])),select);
 $('mun-quality-note').textContent=`Controle de qualidade: ${metadata.qualidade.turismo_arquivos_identicos_ignorados} arquivos de turismo idênticos foram ignorados; a série contém ${fmt(metadata.qualidade.turismo_linhas_unicas)} observações únicas de município/ano. ${metadata.sipeagro_localidades_nao_relacionadas} CNPJs do universo completo SIPEAGRO não tiveram localidade municipal resolvida e não foram distribuídos artificialmente pelo território.`;
 map?.territory(state.ufs);apply();window.__municipalPage={getRows:()=>rows,getState:()=>state,getMap:()=>map};
 }catch(error){showError(error);}}
start();
