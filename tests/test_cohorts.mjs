import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {activityYear, openingCohorts} from '../site/src/state/cohorts.mjs';
import {filterFeatures} from '../site/src/state/filters.mjs';

const feature = (cnpj, date, extra = {}) => ({geometry: null, properties: {
  cnpj, inicio_atividade: date, situacao_codigo: '02', ...extra,
}});

test('cada CNPJ completo conta uma vez; matriz e filial distintas não são duplicatas', () => {
  const matrix = feature('00000001000101', '20000115', {matriz_filial: 'Matriz'});
  const branch = feature('00000001000282', '20020415', {matriz_filial: 'Filial'});
  const result = openingCohorts([matrix, matrix, {...matrix, properties: {...matrix.properties, cnpj: '00.000.001/0001-01'}}, branch]);
  assert.equal(result.uniqueCount, 2);
  assert.equal(result.duplicates, 2);
  assert.deepEqual(result.series, [{year:2000,count:1},{year:2001,count:0},{year:2002,count:1}]);
});

test('datas inválidas e registros não ativos não entram nas barras', () => {
  const result = openingCohorts([
    feature('00000001000101','20000229'),
    feature('00000002000102','20010229'),
    feature('00000003000103','00000000'),
    feature('00000004000104','19991231',{situacao_codigo:'08'}),
  ]);
  assert.equal(result.uniqueCount, 3);
  assert.equal(result.counted, 1);
  assert.equal(result.missingDates, 2);
  assert.equal(activityYear('19000229'), null);
  assert.equal(activityYear('20000431'), null);
  assert.equal(activityYear(20000101), null);
  assert.equal(activityYear(null), null);
});

test('duplicatas com datas conflitantes interrompem a contagem', () => {
  assert.throws(() => openingCohorts([feature('00000001000101','20000101'),feature('00000001000101','20010101')]), /conflitantes/);
});

test('recorte vazio não inventa anos ou observações', () => {
  const result = openingCohorts([]);
  assert.deepEqual(result.series, []);
  assert.equal(result.counted, 0);
  assert.equal(result.minYear, null);
});

test('base real: barras reconciliam os 916 CNPJs e os filtros de matriz/filial', () => {
  const data = JSON.parse(readFileSync(new URL('../site/public/data/fabricantes.geojson', import.meta.url), 'utf8')).features.filter(f=>f.properties.uf==='RS');
  const result = openingCohorts(data);
  assert.equal(result.uniqueCount, 916);
  assert.equal(result.duplicates, 0);
  assert.equal(result.missingDates, 0);
  assert.equal(result.series.reduce((sum,row) => sum+row.count,0), 916);
  assert.equal(result.minYear, 1954);
  assert.equal(result.maxYear, 2023);
  assert.equal(openingCohorts(filterFeatures(data,{unidade:'Matriz'})).counted,814);
  assert.equal(openingCohorts(filterFeatures(data,{unidade:'Filial'})).counted,102);
  assert.equal(openingCohorts(filterFeatures(data,{localizacao:'pendente'})).counted,37);
});
