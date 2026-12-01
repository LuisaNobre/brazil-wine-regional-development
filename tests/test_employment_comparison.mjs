import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {averagePair,comparisonSummary} from '../site/src/components/employment-comparison.mjs';

test('média simples dá igual peso aos polos e usa referências pareadas',()=>{
  const pairs=[{own:{jovens_ate29_pct:10,vinculos:100},state:{jovens_ate29_pct:20,vinculos:1000}},
    {own:{jovens_ate29_pct:50,vinculos:1},state:{jovens_ate29_pct:40,vinculos:2000}},
    {own:{jovens_ate29_pct:null},state:{jovens_ate29_pct:90}}];
  const result=averagePair(pairs);
  assert.equal(result.own.jovens_ate29_pct,30);
  assert.equal(result.state.jovens_ate29_pct,30);
  assert.equal(result.own.jovens_ate29_pct_n,2);
  const summary=comparisonSummary(pairs,'jovens_ate29_pct',5);
  assert.equal(summary.above,1);assert.equal(summary.high,1);assert.equal(summary.low,1);
  assert.equal(summary.aboveGroup,1);assert.equal(summary.meanDelta,0);
});

test('zero é válido; ausências não se tornam zero; não calcula média de medianas',()=>{
  const result=averagePair([{own:{jovens_ate29_pct:0,idades:[{faixa:'x',remuneracao_media:null,remuneracao_mediana:100}]},state:{jovens_ate29_pct:0,idades:[{faixa:'x',remuneracao_media:200,remuneracao_mediana:200}]}}]);
  assert.equal(result.own.jovens_ate29_pct,0);
  assert.equal(result.own.idades[0].remuneracao_media,null);
  assert.equal(result.state.idades[0].remuneracao_media,null);
  assert.equal(result.own.idades[0].remuneracao_mediana,null);
  assert.equal(averagePair([]).own.jovens_ate29_pct,null);
});

test('dados reais: cinco atividades e duas referências, com suporte comum e limites coerentes',()=>{
  for(const suffix of ['', '-sem-capitais']){
    const data=JSON.parse(readFileSync(new URL(`../site/public/data/analise-economica/perfis-emprego-2025${suffix}.json`,import.meta.url),'utf8'));
    assert.equal(data.municipios.length,14);
    for(const activity of data.atividades){
      const pairs=data.municipios.map(p=>({label:p.municipio,own:p.atividades[activity.id],state:data.estados[p.uf].atividades[activity.id]}));
      const result=averagePair(pairs),summary=comparisonSummary(pairs,'jovens_ate29_pct',5);
      assert.equal(result.own.jovens_ate29_pct_n,summary.n);
      assert.ok(summary.high<=summary.above);
      assert.ok(result.own.jovens_ate29_pct>=0&&result.own.jovens_ate29_pct<=100);
      assert.ok(Math.abs(result.own.idades.reduce((sum,r)=>sum+r.percentual,0)-100)<1e-8);
      assert.ok(Math.abs(result.own.portes.reduce((sum,r)=>sum+r.percentual,0)-100)<1e-8);
      for(const row of result.own.idades)assert.equal(row.remuneracao_mediana,null);
    }
  }
});

test('perfis renderizam todos os polos, média e seleção individual para cinco atividades',async()=>{
  class Element{
    constructor(tag='div',text=''){this.tag=tag;this.textContent=text;this.children=[];this.value='';this.listeners={};this.style={};this.classList={add(){},toggle(){}};}
    append(...items){this.children.push(...items);}
    prepend(...items){this.children.unshift(...items);}
    replaceChildren(...items){this.children=[...items];}
    setAttribute(){}
    addEventListener(event,fn){this.listeners[event]=fn;}
    querySelectorAll(tag){return this.children.filter(c=>c.tag===tag);}
    get firstChild(){return this.children[0];}
    get lastElementChild(){return this.children.at(-1);}
    set innerHTML(value){this.html=value;this.children=[];}
  }
  const nodes=new Map(),get=id=>{if(!nodes.has(id))nodes.set(id,new Element());return nodes.get(id);};
  get('profiles-activity').value='vinho';
  globalThis.document={getElementById:get,createElement:tag=>new Element(tag),querySelectorAll:()=>[]};
  globalThis.Option=class extends Element{constructor(text,value){super('option',text);this.value=value;}};
  globalThis.location={search:'',href:'http://localhost/'};
  globalThis.window={addEventListener(){}};
  const realFetch=globalThis.fetch;
  globalThis.fetch=async url=>({ok:true,json:async()=>JSON.parse(readFileSync(url,'utf8'))});
  try{
    await import('../site/src/employment-profiles.js');
    await new Promise(resolve=>setImmediate(resolve));
    assert.equal(get('profiles-error').textContent,'');
    assert.equal(get('profiles-city').value,'all');
    for(const group of ['uva','vinho','alojamento','alimentacao','agencias']){
      get('profiles-activity').value=group;
      get('profiles-age-filter').value='all';
      get('profiles-city').value='all';get('profiles-city').listeners.change();
      assert.equal(get('profiles-size-bars').children.length,28);
      assert.equal(get('profiles-age-bars').children.length,28);
      assert.equal(get('profiles-wage-chart').children.length,84);
      assert.equal(get('profiles-wage-table').children.length,84);
      assert.equal(get('profiles-young-chart').children.length,15);
      get('profiles-city').value='mean';get('profiles-city').listeners.change();
      assert.equal(get('profiles-size-bars').children.length,2);
      assert.equal(get('profiles-young-chart').children.length,1);
      assert.equal(get('profiles-wage-table').children.length,6);
      for(const mode of ['all','mean','4308201'])for(const band of ['0','1','2','3','4','5']){
        get('profiles-city').value=mode;get('profiles-age-filter').value=band;get('profiles-age-filter').listeners.change();
        const count=mode==='all'?14:1;
        assert.equal(get('profiles-age-table').children.length,count);
        assert.equal(get('profiles-wage-table').children.length,count);
        assert.equal(get('profiles-wage-chart').children.length,count);
        assert.equal(get('profiles-age-bars').children.length,mode==='all'?28:2);
        assert.equal(get('profiles-age-bars').children[0].children[1].children.length<=1,true);
        assert.ok(get('profiles-age-filter-note').textContent.includes('100%'));
      }
      get('profiles-age-filter').value='all';get('profiles-age-filter').listeners.change();
      assert.equal(get('profiles-wage-table').children.length,6);
      get('profiles-city').value='4308201';get('profiles-city').listeners.change();
      assert.equal(get('profiles-age-bars').children.length,2);
      assert.equal(get('profiles-wage-table').children.length,6);
    }
  }finally{globalThis.fetch=realFetch;}
});
