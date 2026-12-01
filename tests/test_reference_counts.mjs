import test from 'node:test';
import assert from 'node:assert/strict';
import {referenceCounts,referenceText} from '../site/src/components/reference-counts.mjs';

test('acima, abaixo e empate somam o número válido; zero participa e ausências não',()=>{
 const pairs=[{own:{v:3},state:{v:2}},{own:{v:0},state:{v:2}},{own:{v:0},state:{v:0}},{own:{v:null},state:{v:2}},{own:{v:2},state:{v:undefined}}];
 assert.deepEqual(referenceCounts(pairs,'v'),{above:1,below:1,equal:1,n:3,missing:2});
 assert.match(referenceText(pairs,'v'),/1 acima, 1 abaixo, 1 empatado/);
 assert.match(referenceText(pairs,'v'),/2 sem comparação válida/);
 assert.match(referenceText([{own:{v:null},state:{v:0}}],'v'),/Nenhum dos 1 municípios/);
});
