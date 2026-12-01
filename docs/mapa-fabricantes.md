# Mapa dos estabelecimentos com fabricação de vinho

## Recorte cadastral

UF RS; CNAE 1112700 principal ou secundário; situação cadastral 02 (ativa). São 916 CNPJs distintos, dos quais 690 têm fabricação de vinho como principal e 226 somente como secundária. Não foram encontradas duplicatas de CNPJ no recorte de vinho, considerando todas as situações dos dez arquivos.

Na seleção ativa há 814 matrizes e 102 filiais, em 166 municípios e 318 CEPs distintos. O CNAE principal pertence à indústria em 799 registros, agricultura em 34, comércio em 52 e outros setores em 31. Há 146 registros que também declaram cultivo de uva como atividade principal ou secundária. As categorias não significam que a produção ou a visitação foram verificadas.

O conjunto ampliado, antes do filtro de situação, tem 1.695 CNPJs distintos: 916 ativos, 693 baixados, 83 inaptos, dois nulos e um suspenso. O mapa apresenta os ativos. A data de referência da extração CNPJ não foi identificada.

O CNAE de fabricação de vinho pertence à seção C, indústria de transformação. Cultivo de uva (0132600) pertence à seção A. A classe 1112700 também inclui outros vinhos de frutas e algumas bebidas fermentadas. O recorte não identifica exclusivamente vinícolas de uva nem estabelecimentos abertos ao turismo.

## Referências geográficas

Fonte principal: [CNEFE 2022 padronizado pelo IPEA, versão v0.4.1](https://github.com/ipea/padronizacao_cnefe/releases/tag/v0.4.1), arquivos `municipio_cep.parquet` e `municipio_logradouro_cep.parquet`. As URLs e hashes SHA-256 estão em `docs/cnefe-fontes.json`. Os dados baixados ficam em `artifacts/geography/ipea/` e não são publicados.

O cruzamento usa CEP exato, município e, quando há correspondência única, o logradouro. A normalização remove acentos e pontuação e expande uma pequena lista explícita de abreviações do tipo de logradouro. Não há casamento aproximado de nomes de ruas. Um logradouro ambíguo volta à referência municipal do CEP. O número do imóvel não é usado.

As coordenadas são centros de endereços de referência; não são coordenadas verificadas dos fabricantes. A dispersão em metros fornecida pelo IPEA descreve os endereços usados no centro agregado, não uma margem de erro da localização da fábrica. Um CEP rural ou geral pode representar uma área muito extensa.

Complemento: nove CEPs com respostas da AwesomeAPI já consultadas e preservadas em `config/cep-complementar.json`, utilizados em 13 cadastros. A consulta inicial foi interrompida ao receber HTTP 429; o fluxo final usa a base local e não repete chamadas de CEP. O complemento é usado somente quando a referência principal não produz uma coordenada aceita.

Os nomes municipais da Receita são normalizados e relacionados a nomes únicos da lista oficial de municípios do RS do IBGE. O código Receita permanece preservado. O código IBGE deriva desse cruzamento, sem conversão numérica direta. Cada ponto aceito deve ter valores finitos, corresponder ao município cadastral e estar dentro da malha municipal simplificada do IBGE. Essa checagem é uma triagem; pontos próximos de limites podem ser rejeitados pela simplificação.

## Cobertura obtida

- 879 cadastros com ponto (96,0% do conjunto).
- 271 com referência de CEP + logradouro; 608 com referência de CEP.
- 866 pontos com referência IPEA/CNEFE e 13 com complemento AwesomeAPI.
- 404 coordenadas distintas; vários cadastros compartilham a mesma coordenada.
- 37 sem ponto: 27 sem correspondência disponível e dez cuja referência principal ficou fora da malha municipal.

Os 37 registros sem ponto permanecem na lista, nos indicadores e no CSV. Não são posicionados no centro do município e não recebem coordenadas fictícias. Nenhum ponto é deslocado para evitar sobreposição. Os agrupamentos no mapa permitem consultar os cadastros coincidentes.

Nomes: 546 registros ativos não têm nome fantasia preenchido na Receita e usam um identificador com o CNPJ. A página da Receita não recebe razão social ou atividade do SIPEAGRO. A tabela de empresas continua necessária para obter a razão social da Receita de forma sistemática para todo o universo.

## Separação das páginas

O mapa desta página usa apenas atributos cadastrais da Receita. A consulta independente do SIPEAGRO está em `site/sipeagro.html`; a comparação de indicadores por município está em `site/municipios.html`. Veja `docs/paginas.md`. O cruzamento individual anterior permanece em arquivos de auditoria, sem alterar os nomes, atividades ou filtros da Receita.

## Interface e execução

O site é estático, com MapLibre GL JS 5.6.1 e licenças em `site/vendor/`. Os pontos são agrupados no navegador, com cores para atividade principal ou secundária. Há busca, filtros, detalhes, CSV e ranking municipal vinculado. O estado dos filtros é preservado na URL.

O mapa de ruas usa imagens OpenStreetMap, com atribuição visível. Pode ser desligado; a malha municipal e os pontos permanecem disponíveis. O frontend não faz geocodificação. Código cadastral 02 é traduzido como ativo no retrato disponível, sem garantia de funcionamento presencial atual.

## Gráfico de início de atividade

O gráfico de barras abaixo do mapa distribui os cadastros ativos pelo ano de `inicio_atividade`. O eixo X mostra anos e o eixo Y mostra CNPJs completos distintos. A agregação é refeita no navegador a cada alteração dos filtros de busca, município, atividade, matriz/filial e localização. Registros sem geometria entram normalmente, exceto quando excluídos pelo filtro de localização escolhido.

Cada CNPJ completo de 14 dígitos conta uma vez. Repetições idênticas são removidas na agregação; datas de início conflitantes para o mesmo CNPJ impedem a exibição do gráfico, para revisão. Matriz e filial com CNPJs completos diferentes contam separadamente, mesmo quando compartilham os oito dígitos básicos. A unidade do gráfico é o estabelecimento cadastrado, não a empresa consolidada por CNPJ básico. O filtro Unidade permite consultar somente matrizes ou filiais.

Na seleção completa, os 916 CNPJs têm datas válidas; a soma das barras é 916. O período observado vai de 1954 a 2023, incluindo os anos intermediários com contagem zero. Não são acrescentados anos posteriores ao último registro observado, pois a data de referência da extração é desconhecida. Datas ausentes ou inválidas ficam fora das barras e são informadas no resumo, caso existam em outra versão da base.

É uma distribuição dos anos de início dos estabelecimentos que estão ativos no retrato disponível. Não é uma série do total histórico de aberturas, do estoque ativo por ano ou do início efetivo da fabricação de vinho: o CNAE observado é o do cadastro disponível, sem histórico de alterações. A data cadastral também pode diferir da fundação histórica do negócio.

As barras têm consulta por cursor e teclado, e os mesmos valores estão disponíveis em tabela. Em telas pequenas o gráfico permite rolagem horizontal. O CSV do recorte inclui `inicio_atividade`, no formato original AAAAMMDD. A visualização usa SVG local, sem novas bibliotecas ou consultas externas.

```powershell
python -X utf8 src/vinhos_rs/ingestion/wine_establishments.py
python -X utf8 src/vinhos_rs/geography/wine_map.py
python -m http.server 8000 --directory site
```

A extração usa cache por arquivo e assinatura de tamanho/data de modificação. Ela preserva registros CSV com quebras de linha em campos entre aspas. Duplicatas idênticas são deduplicadas; CNPJ repetido com conteúdo conflitante interrompe a exportação para revisão.

Para conferir os testes:

```powershell
$env:PYTHONPATH='src'
python -X utf8 -m unittest discover -s tests -v
node --test tests/test_filters.mjs tests/test_cohorts.mjs tests/test_pages.mjs
```

Os testes cobrem leitura multilinha, duplicatas, seleção de CNAE, cruzamento de rua, município divergente, coordenadas inválidas e filtros que mantêm registros sem geometria nos totais. O dashboard também foi verificado em navegador em larguras de desktop e celular.
