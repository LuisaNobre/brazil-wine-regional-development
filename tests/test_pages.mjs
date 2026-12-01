import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {filterSipeagro} from '../site/src/state/sipeagro-state.mjs';
import {comparisonRows} from '../site/src/state/municipal-state.mjs';
const read=name=>JSON.parse(readFileSync(new URL('../site/public/data/'+name,import.meta.url),'utf8'));

test('universo nacional mantém CNPJs únicos, UFs e cobertura real de indicadores',()=>{
 const receita=read('fabricantes.geojson').features,sip=read('sipeagro.json').records,mun=read('municipios-indicadores.json').records;
 assert.equal(receita.length,1996);assert.equal(new Set(receita.map(f=>f.properties.cnpj)).size,1996);
 assert.equal(sip.length,9985);assert.equal(new Set(sip.map(r=>r.cnpj)).size,9985);
 assert.equal(filterSipeagro(sip,{ufs:['*'],categoria:'VINHO'}).length,3655);
 assert.equal(mun.length,5571);assert.equal(mun.reduce((n,r)=>n+r.receita_vinho,0),1996);
 assert.ok(receita.every(f=>f.properties.uf!=='EX'&&f.properties.codigo_ibge));
 assert.ok(mun.filter(r=>r.uf!=='RS').every(r=>!r.valores.idese&&!r.valores.turismo_peso));
 assert.ok(mun.filter(r=>!['RS','SC','PR'].includes(r.uf)).every(r=>!r.valores.emprego_total));
 assert.equal(mun.reduce((n,r)=>n+(r.valores.emprego_total?.arquivo||0),0),10162352);
});

test('Receita possui somente seus nomes e atributos cadastrais',()=>{
 const data=read('fabricantes.geojson').features.filter(f=>f.properties.uf==='RS');
 assert.equal(data.length,916);
 assert.equal(new Set(data.map(f=>f.properties.cnpj)).size,916);
 assert.ok(data.every(f=>!Object.keys(f.properties).some(k=>k.startsWith('sipeagro'))));
 assert.ok(data.every(f=>!f.properties.nome_fonte.includes('SIPEAGRO')));
 assert.equal(read('mapa-metadata.json').fonte_principal,'Receita Federal');
});

test('SIPEAGRO tem universo próprio e todas as atividades de cada CNPJ',()=>{
 const data=read('sipeagro.json');data.records=data.records.filter(r=>r.uf==='RS');assert.equal(data.records.length,1326);
 assert.equal(new Set(data.records.map(r=>r.cnpj)).size,1326);
 const wine=filterSipeagro(data.records,{categoria:'VINHO'});assert.equal(wine.length,755);
 assert.equal(filterSipeagro(data.records,{categoria:'VINHO',atividades:['CANTINA']}).length,107);
 assert.equal(filterSipeagro(data.records,{categoria:'VINHO',atividades:['PRODUTOR OU ELABORADOR']}).length,540);
 const either=filterSipeagro(data.records,{categoria:'VINHO',atividades:['CANTINA','PRODUTOR OU ELABORADOR']});
 const both=filterSipeagro(data.records,{categoria:'VINHO',atividades:['CANTINA','PRODUTOR OU ELABORADOR'],modo:'todas'});
 assert.equal(either.length,107+540-both.length);
 assert.equal(new Set(either.map(r=>r.cnpj)).size,either.length);
 assert.ok(data.records.every(r=>!('cnae_principal' in r)&&!('inicio_atividade' in r)&&r.situacao_registro===null));
});

test('atividade só pertence à categoria da mesma linha de origem',()=>{
 const rows=[{nome:'Teste',cnpj:'00000001000101',municipio:'Porto Alegre',localidades_originais:['Porto Alegre'],categorias:['VINHO','CERVEJA'],atividades:['IMPORTADOR','PRODUTOR OU FABRICANTE'],atividades_por_categoria:{VINHO:['IMPORTADOR'],CERVEJA:['PRODUTOR OU FABRICANTE']}}];
 assert.equal(filterSipeagro(rows,{categoria:'VINHO',atividades:['PRODUTOR OU FABRICANTE']}).length,0);
 assert.equal(filterSipeagro(rows,{categoria:'CERVEJA',atividades:['PRODUTOR OU FABRICANTE']}).length,1);
 assert.equal(filterSipeagro(rows,{categoria:'*',atividades:['IMPORTADOR','PRODUTOR OU FABRICANTE'],modo:'todas'}).length,1);
});

test('comparação municipal preserva períodos, ausências e unidade municipal',()=>{
 const data=read('municipios-indicadores.json');data.records=data.records.filter(r=>r.uf==='RS');assert.equal(data.records.length,497);
 assert.equal(new Set(data.records.map(r=>r.codigo_ibge)).size,497);
 assert.equal(data.metadata.qualidade.turismo_arquivos_identicos_ignorados,13);
 assert.equal(data.metadata.qualidade.turismo_linhas_unicas,497*14);
 assert.equal(data.metadata.pnud.incluido,false);
 assert.equal(data.metadata.rais.ano_referencia,null);
 assert.equal(data.records.reduce((n,r)=>n+r.receita_vinho,0),916);
 const state={base:'sipeagro_cantina',indicador:'turismo_peso',ano:'2023'};
 const all=comparisonRows(data.records,state);assert.equal(all.length,497);assert.ok(all.every(r=>r.valor!==null));
 const yes=comparisonRows(data.records,{...state,grupo:'com'}),no=comparisonRows(data.records,{...state,grupo:'sem'});
 assert.equal(yes.length+no.length,497);
 assert.ok(data.records.every(r=>r.valores.emprego_vinho.arquivo<=r.valores.emprego_total.arquivo));
});
