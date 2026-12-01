import test from 'node:test';
import assert from 'node:assert/strict';
import {filterFeatures, summarize} from '../site/src/state/filters.mjs';
const features = [
  {geometry:{type:'Point',coordinates:[-51,-29]},properties:{codigo_ibge:'4302105',municipio:'Bento Gonçalves',nome:'Vinícola São João',cnpj:'00000001000101',cep:'95700000',papel_vinho:'principal',matriz_filial:'Matriz',precisao:'cep_logradouro'}},
  {geometry:null,properties:{codigo_ibge:'4308201',municipio:'Flores da Cunha',nome:'Vinho',cnpj:'00000002000102',cep:'95270000',papel_vinho:'secundario',matriz_filial:'Filial',precisao:'cep_nao_localizado'}},
];
test('busca sem acentos, CNPJ formatado e filtros combinados',()=>{
  assert.equal(filterFeatures(features,{q:'vinicola sao joao'}).length,1);
  assert.equal(filterFeatures(features,{q:'00.000.001/0001-01'}).length,1);
  assert.equal(filterFeatures(features,{municipio:'4308201',atividade:'principal'}).length,0);
  assert.equal(filterFeatures(features,{localizacao:'pendente'})[0].properties.municipio,'Flores da Cunha');
});
test('registros sem ponto permanecem nos totais e no ranking',()=>{
  const result=summarize(features);
  assert.equal(result.total,2);assert.equal(result.mapped,1);assert.equal(result.pending,1);assert.equal(result.cities,2);assert.equal(result.primary,1);
});

