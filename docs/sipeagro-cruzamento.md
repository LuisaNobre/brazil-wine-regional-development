> RELATÓRIO HISTÓRICO: os números abaixo se referem às fontes anteriores. A consolidação atual está em `artifacts/processed/vinicolas_validacao.html`; o dashboard não foi atualizado nesta etapa.

# Cruzamento Receita Federal × SIPEAGRO

O cruzamento identifica atividades informadas no SIPEAGRO por CNPJ completo. Não representa certificação de visitação, produção atual ou validade vigente do registro.

## Fonte e unidade de contagem

Planilha local: `dados/SIPEAGRO/8925928b-4a08-45ca-90f2-aadb2f9b4859.xlsx`; 147.438 linhas nacionais, 12.930 linhas do RS. O cruzamento do mapa usa somente UF = RS no SIPEAGRO. São 1.326 CNPJs válidos e distintos de pessoas jurídicas nesse recorte, considerando todas as bebidas.

O subconjunto com categoria **VINHO**, na legislação de vinhos e derivados, contém **755 CNPJs** no RS. Desses, 540 têm atividade **PRODUTOR OU ELABORADOR**.

A mesma pessoa jurídica aparece em várias linhas por categoria, atividade e registro. A coluna “Qtd. de estabelecimentos” não foi somada. As linhas foram consolidadas por CNPJ; repetições idênticas são removidas. Os dígitos verificadores dos CNPJs foram conferidos. Pessoas físicas são excluídas desta vinculação por CNPJ, sem exportação de CPF.

## Resultado nos 916 CNPJs ativos do mapa

Cada atividade é uma informação independente por CNPJ. Não se escolhe uma atividade prioritária nem se retiram cantinas que também sejam produtoras. As contagens abaixo se referem às linhas de categoria VINHO; um CNPJ pode aparecer em várias linhas da tabela.

| Atividade no SIPEAGRO, categoria VINHO | CNPJs distintos |
| --- | ---: |
| PRODUTOR OU ELABORADOR | 483 |
| ENGARRAFADOR OU ENVASADOR | 403 |
| ACONDICIONADOR | 236 |
| CANTINA | 92 |
| EXPORTADOR | 83 |
| PADRONIZADOR (STANDARDIZER) | 75 |
| IMPORTADOR | 58 |
| ATACADISTA | 28 |
| POSTO DE VINIFICAÇÃO | 12 |

São **556 correspondências exatas** com qualquer categoria SIPEAGRO e **504 com categoria VINHO**. A seleção de produção/vinificação reúne 488 CNPJs: produtor/elaborador, cantina ou posto de vinificação.

Para marcar produção de vinho, categoria VINHO, legislação de vinhos e a atividade precisam ocorrer na mesma linha. Um importador de vinho que também produz cerveja não é classificado como produtor de vinho por combinar linhas independentes.

Há 92 CNPJs com CANTINA, 483 com PRODUTOR OU ELABORADOR e 87 com ambas. A soma das atividades não representa estabelecimentos distintos.

O filtro permite marcar várias atividades: qualquer uma (união/OU) ou todas as selecionadas (interseção/E). O resultado combinado conta cada CNPJ completo uma única vez. As contagens individuais consideram os demais filtros, antes de aplicar a combinação de atividades. O escopo pode ser Categoria VINHO ou Todas as categorias de produto; os nomes da coluna Atividade são preservados sem juntar termos semelhantes automaticamente.

O vínculo pelos oito primeiros dígitos identifica apenas outra unidade da mesma empresa. Ele não confirma registro da matriz ou filial consultada e não transfere nome, categoria ou atividade ao CNPJ sem correspondência exata. Ausência na planilha não permite classificar um estabelecimento como “não vinícola”.

## Auditoria além do filtro CNAE original

Os 755 CNPJs do SIPEAGRO com categoria VINHO foram procurados nos dez arquivos nacionais da Receita, sem exigir o CNAE 1112700. Foram localizados **702**, sem duplicatas, e **53 não foram localizados** nos arquivos disponíveis.

Entre os localizados há **688 ativos no RS**: 504 já estão no mapa e **184 não declaram o CNAE de fabricação de vinho**, nem principal nem secundário.

Entre os ativos no RS fora do filtro CNAE, 15 têm produtor/elaborador, 1 têm cantina e 0 têm posto de vinificação, com possíveis sobreposições. Esses CNPJs estão na auditoria, mas não foram adicionados automaticamente ao mapa: o universo de 916 foi preservado para manter explícita a seleção original.

Situações cadastrais encontradas na Receita (código: quantidade): {'02': 689, '08': 12, '04': 1}. UFs encontradas: {'RS': 701, 'AM': 1}. Essa informação não determina a situação vigente do registro SIPEAGRO. “Não localizado” é ausência de correspondência nos arquivos locais e não comprova inexistência.

## Localidades e nomes

A coluna Município do SIPEAGRO também contém distritos. **41 diferenças de nome** foram reconhecidas como distritos compatíveis com o município da Receita pela lista do IBGE. Permanecem **6 diferenças não equivalidas**, sinalizadas para revisão. A variante Tuiuti foi relacionada a Tuiuty exclusivamente dentro de Bento Gonçalves; não há aproximação genérica de nomes.

Os endereços e pontos do mapa continuam sendo os da Receita, sem substituir o município por um distrito. CNPJs coincidentes não garantem que as bases descrevam o mesmo endereço no tempo, pois as datas de referência são desconhecidas.

A razão social do SIPEAGRO foi usada como nome de exibição em 333 registros que não tinham nome fantasia na Receita. A fonte do nome aparece nos detalhes. Isso somente acontece com correspondência de CNPJ completo e razão social única.

## Datas, situação e limitações

A planilha tem 12 colunas: região, UF, município, pessoa física/jurídica, CPF/CNPJ, razão social, código de registro, atividade, legislação, classificação, categoria e quantidade de estabelecimentos. **Não há coluna de situação, validade ou data de concessão do registro**.

Os metadados internos do XLSX indicam criação em `2026-11-10T18:18:37` e modificação em `2026-11-10T18:18:37`. São datas do arquivo, não confirmação da data de referência do cadastro. A base Receita também permanece sem data de referência confirmada. Logo, nenhum dos cruzamentos deve ser descrito como situação regulatória atual comprovada.

## Reproduzir

```powershell
python -X utf8 src/vinhos_rs/ingestion/sipeagro.py
python -X utf8 src/vinhos_rs/analysis/sipeagro_receita.py
python -X utf8 src/vinhos_rs/analysis/sipeagro_report.py
python -X utf8 src/vinhos_rs/geography/wine_map.py
```

Saídas locais em `artifacts/sipeagro/`: consolidação por CNPJ, cruzamento do universo do mapa, auditoria de todos os CNPJs da categoria VINHO e `cruzamento-mapa.csv`. O mapa e seu gráfico anual respondem às atividades selecionadas e à regra de combinação. CNPJs fora do universo original ficam apenas na auditoria.

Fontes: [catálogo SIPEAGRO/MAPA](https://dados.agricultura.gov.br/dataset/sipeagro), [distritos do RS/IBGE](https://servicodados.ibge.gov.br/api/v1/localidades/estados/43/distritos), [leiaute da Receita Federal](https://www.gov.br/receitafederal/dados/cnpj-metadados.pdf).
