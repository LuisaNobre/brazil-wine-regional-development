import test from 'node:test';
import assert from 'node:assert/strict';
import {parseTerritory,inTerritory,territoryQuery} from '../site/src/state/territory.mjs';
import {filterFeatures} from '../site/src/state/filters.mjs';
import {filterSipeagro} from '../site/src/state/sipeagro-state.mjs';
import {comparisonRows} from '../site/src/state/municipal-state.mjs';
test('RS padrão, UFs múltiplas, Brasil e parâmetros inválidos',()=>{
 assert.deepEqual(parseTerritory(new URLSearchParams()),['RS']);
 assert.deepEqual(parseTerritory(new URLSearchParams('uf=SC&uf=RS&uf=RS&uf=ZZ')),['SC','RS']);
 assert.deepEqual(parseTerritory(new URLSearchParams('uf=*')),['*']);
 assert.deepEqual(parseTerritory(new URLSearchParams('uf=ZZ')),['RS']);
 assert.deepEqual(parseTerritory(territoryQuery(new URLSearchParams(),['PR','SP'])),['PR','SP']);
 assert.equal(inTerritory({uf:'SC'},['RS']),false);
 assert.equal(inTerritory({uf:'SC'},['*']),true);
});
test('as três fontes respeitam a mesma seleção territorial',()=>{
 const records=['RS','SC','SP'].map((uf,i)=>({uf,cnpj:String(i),nome:uf,municipio:uf,cep:'',codigo_ibge:String(i),localidades_originais:[],categorias:['VINHO'],atividades:[],atividades_por_categoria:{VINHO:[]},valores:{idese:{2024:.8}},receita_vinho:1}));
 const features=records.map(properties=>({properties,geometry:null}));
 for(const [ufs,expected] of [[['RS'],1],[['RS','SC'],2],[['*'],3]]){
  assert.equal(filterFeatures(features,{ufs}).length,expected);
  assert.equal(filterSipeagro(records,{ufs,categoria:'VINHO'}).length,expected);
  assert.equal(comparisonRows(records,{ufs,base:'receita_vinho',indicador:'idese',ano:'2024'}).length,expected);
 }
});
