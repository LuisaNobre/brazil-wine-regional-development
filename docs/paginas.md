# Páginas e separação das fontes

## Receita Federal — index.html

### Cobertura nacional e seleção inicial

As três páginas começam no Rio Grande do Sul e permitem uma ou várias UFs ou o Brasil inteiro. A seleção é registrada na URL (`uf=RS&uf=SC`, `uf=*`) e transmitida nos links de navegação. Limpar filtros restaura RS. Os filtros municipais oferecem somente municípios das UFs escolhidas; tabelas e CSVs identificam a UF. Mapas reenquadram o território escolhido, inclusive quando não há estabelecimentos.

O recorte nacional da Receita contém 1.996 CNPJs ativos e 1.872 pontos aproximados. Registros de estabelecimentos no exterior (UF EX) foram excluídos. Os números de RS descritos abaixo continuam válidos para a seleção inicial. O SIPEAGRO contém 9.985 CNPJs de pessoas jurídicas do país; 3.655 têm categoria VINHO e 48 não tiveram município resolvido. A correspondência de nomes e distritos é restrita à UF para impedir associação de localidades homônimas em estados diferentes. A grafia Brasópolis da Receita é relacionada explicitamente a Brazópolis/MG.

A referência IBGE nacional contém 5.571 unidades municipais. São usadas malhas de qualidade mínima para reduzir transferência, preservando a malha intermediária do RS. O georreferenciamento usa CEP, nome municipal e UF, com validação na geometria correspondente. A consulta CNEFE é nacional e não exige geocodificação em tempo real no navegador.

Turismo DEE-RS e Idese continuam disponíveis apenas no RS. A RAIS disponível é o arquivo Sul: foram agregados os municípios de PR, SC e RS, totalizando 10.162.352 vínculos ativos, dos quais 4.595 no CNAE de vinho. As cifras de RS abaixo são subconjuntos. Outros estados ficam sem indicador RAIS, em vez de receber zero. A nota de cobertura e a contagem de municípios sem valor acompanham qualquer escolha territorial. Não foram obtidas novas bases de indicadores para preencher outros estados.

O cadastro apresentado é exclusivamente o da Receita: 916 CNPJs ativos (02), no RS, com CNAE 1112700 principal ou secundário. Há 879 pontos aproximados por CEP e 37 CNPJs sem ponto. Os nomes são os nomes fantasia da própria Receita; os 546 não preenchidos usam um identificador com o CNPJ. Nenhuma razão social ou atividade é incorporada do SIPEAGRO.

O mapa, a lista e o gráfico por ano de início respondem aos filtros de município, CNAE principal/secundário, matriz/filial, localização e busca. A data de referência da extração é desconhecida. As referências IBGE, CNEFE/IPEA e o complemento de CEP servem apenas à localização, sem alterar os dados cadastrais.

## SIPEAGRO — sipeagro.html

A página usa o universo próprio do arquivo SIPEAGRO: 1.326 CNPJs de pessoas jurídicas do RS; a seleção inicial contém 755 com categoria VINHO, sem exigir CNAE de vinho ou situação ativa na Receita. Na categoria VINHO há 107 com Cantina, 540 com Produtor/elaborador e outras atividades, com sobreposições. O filtro permite qualquer uma (OU) ou todas (E).

As atividades são preservadas por categoria, conforme as mesmas linhas da planilha. Um produtor de cerveja que importa vinho não é classificado como produtor de vinho por combinar linhas diferentes. A lista é deduplicada por CNPJ completo. Cada registro pode ter vários códigos de registro, categorias e atividades.

O mapa é municipal, não de instalações: o arquivo não tem endereço ou coordenadas. A relação com municípios utiliza somente a lista de municípios e distritos do IBGE, sem resolver ambiguidades pelo cadastro da Receita. São 13 CNPJs sem município resolvido no universo completo e oito na categoria VINHO; eles permanecem na consulta, mas não são atribuídos artificialmente a municípios. A variante Tuiuti/Tuiuty é tratada explicitamente.

Não há coluna de situação, validade ou início de registro na planilha. A criação do XLSX não comprova a data de referência do cadastro. Pessoas físicas ficam fora desta consulta por CNPJ e não têm CPF exportado.

## Municípios e desenvolvimento — municipios.html

A integração é territorial, por código IBGE de sete dígitos. Cada município é uma observação; não há cruzamento de microdados de trabalhadores com CNPJ individual. A base de contagem do eixo X é escolhida explicitamente: Cantinas no SIPEAGRO, produtores/elaboradores de vinho no SIPEAGRO, qualquer atividade da categoria VINHO no SIPEAGRO ou CNAE de fabricação de vinho na Receita.

As contagens do SIPEAGRO consideram somente localidades resolvidas. A contagem da Receita soma os 916 cadastros, incluindo aqueles sem coordenada de endereço, pois todos têm município relacionado. Os retratos cadastrais não mudam ao selecionar o ano de um indicador e não são tratados como estoque histórico de vinícolas.

### Turismo

Os 14 arquivos em DEE-RS têm conteúdo idêntico, comprovado por SHA-256. Foi usada uma cópia da série, com 6.958 observações únicas de município/ano, 497 municípios em cada ano de 2010 a 2023. Treze arquivos idênticos foram ignorados. Também há verificação de conflito entre registros com a mesma chave municipal/ano.

O indicador padrão é PESO_VA_TOTAL, participação das atividades turísticas no VA municipal, em %. Também está disponível VA_ATIVIDADE_TURISTICA como valor da base. Unidade monetária e tratamento de preços não foram confirmados no CSV, portanto não se atribui automaticamente moeda ou correção inflacionária. Esses indicadores não são número de visitantes.

### Desenvolvimento

A base Idese contém níveis territoriais diferentes. Foram selecionadas apenas linhas TIPO_UNID = Municipio, com os códigos Idese, Bloco_Renda, Bloco_Educacao, Bloco_Saude e Pop, nos anos 2022, 2023 e 2024. Os indicadores não são somados entre municípios.

O arquivo PNUD disponível possui Brasil, UFs e regiões metropolitanas/RIDEs em 2012–2021, sem nível municipal. Por isso não foi distribuído ou repetido entre municípios.

### Emprego formal

O arquivo RAIS foi lido em fluxo, selecionando o município do estabelecimento (Município - Código) no RS e Ind Vínculo Ativo 31/12 - Código igual a 1. São 3.366.474 registros de vínculos ativos no RS, dos quais 3.545 têm CNAE 1112700. Não são pessoas únicas, e não é possível atribuí-los individualmente aos CNPJs das páginas cadastrais.

Registros anonimizados com os mesmos atributos podem corresponder a vínculos distintos, portanto não foram deduplicados por igualdade de linha. Nenhum microdado de trabalhador é exportado. O nome da pasta RAIS/2025 não confirma o ano de referência; a interface mantém essa referência como não confirmada e não cria uma série por ano.

### Interpretação

O mapa, gráfico de dispersão e tabela respondem à base de contagem, indicador, período, grupo com/sem registros e busca municipal/Corede. A escala logarítmica do eixo X é opcional e usa log(1 + contagem), preservando municípios com zero. Os valores e contagens originais aparecem na consulta e no CSV.

São relações descritivas entre fontes com referências temporais diferentes ou desconhecidas. Diferenças de população, porte, estrutura econômica e outros fatores não foram controladas. A visualização não demonstra impacto causal do vinho sobre turismo, emprego ou desenvolvimento.

## Reprodução

```powershell
python -X utf8 src/vinhos_rs/ingestion/wine_establishments.py
python -X utf8 src/vinhos_rs/geography/wine_map.py
python -X utf8 src/vinhos_rs/export/sipeagro_page.py
python -X utf8 src/vinhos_rs/ingestion/rais_municipal.py
python -X utf8 src/vinhos_rs/export/municipal_page.py
python visualizar_mapa.py
```

As páginas são HTML estático no mesmo diretório e usam links relativos, compatíveis com GitHub Pages em subdiretório. Os scripts e dados de cada página são carregados apenas na página correspondente. O cruzamento individual Receita × SIPEAGRO anterior permanece em arquivos de auditoria e não alimenta as páginas cadastrais.
