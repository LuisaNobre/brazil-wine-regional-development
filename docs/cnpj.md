# Cadastro de estabelecimentos — primeira análise

## Fontes e leitura

O [leiaute oficial da Receita Federal](https://www.gov.br/receitafederal/dados/cnpj-metadados.pdf) define a ordem dos 30 campos de estabelecimentos e os dois campos da tabela de municípios. Os CSVs locais foram amostrados e correspondem a essas dimensões, sem cabeçalho e separados por ponto e vírgula. A leitura completa verifica o número de campos de cada registro.

Cópia consultada: `docs/sources/cnpj-metadados.pdf`; origem, data de consulta e hash SHA-256 registrados no JSON ao lado. A ordem dos campos implementada está em `docs/cnpj-layout.json`.

Os estabelecimentos usam Latin-1 nas amostras com caracteres acentuados; a tabela municipal é lida em UTF-8. Resultados e documentação são gravados em UTF-8. Códigos são preservados como texto, incluindo os zeros à esquerda. O script também aceita o nome alternativo `estalecimento*.csv`, se presente.

## Recorte e indicadores

- Recorte territorial: campo UF igual a RS.
- Situação ativa: código `02`. Os demais códigos são preservados no diagnóstico.
- Unidade: registros de estabelecimentos, incluindo matrizes e filiais. Não equivale a empresas distintas, propriedades rurais ou atrações turísticas. A duplicidade de CNPJ entre arquivos ainda não foi verificada.
- Atividade principal e atividades secundárias são analisadas separadamente. No recorte temático, um registro com o CNAE nas duas posições conta uma vez, como principal.
- Recorte temático inicial: fabricação de vinho (`1112700`). Cultivo de uva (`0132600`) ficará para uma etapa posterior; inclui destinos diferentes da vinificação. O código de fabricação é um enquadramento cadastral, sem comprovação de produção efetiva ou visitação.
- Município usa o código da Receita e a descrição da tabela local. Não é código IBGE; a correspondência com a malha geográfica fica para a próxima etapa.

As descrições CNAE devem ser conferidas na [estrutura oficial da CONCLA/IBGE](https://concla.ibge.gov.br/images/concla/documentacao/EstruturaDetalhadaCNAE_CNAEFiscal2_Atualizada.pdf). Comércio de bebidas, hospedagem, gastronomia e outros setores não entram automaticamente como enoturismo.

## Limites temporais e espaciais

A data de referência da extração não está identificada nos arquivos disponíveis. A data de geração do diagnóstico não representa a data da base. Agrupar pela data de início de atividade produz coortes dos registros presentes nesse retrato cadastral; não permite reconstruir o estoque de estabelecimentos ativos em cada ano.

Não existem coordenadas no leiaute. Endereços e CEP podem apoiar geocodificação posterior, com avaliação de cobertura e precisão. Um ponto no centro do município não deve ser apresentado como localização do estabelecimento.

Não há informação de emprego, renda, faturamento ou número de visitantes nesses arquivos de estabelecimentos. Capital social, porte e razão social pertencem à tabela de empresas, que não está na pasta atual. Essas medidas não serão inferidas a partir dos estabelecimentos.

## Executar

Sem dependências externas, na raiz do projeto:

```powershell
python -X utf8 src/vinhos_rs/ingestion/cnpj.py
```

A leitura percorre todos os arquivos nacionais de estabelecimentos em fluxo e mantém somente contagens agregadas em memória. O progresso por arquivo fica em `artifacts/cnpj/progress.json`.

Saídas dessa rotina: diagnóstico agregado, distribuição por UF, municípios e situações, CNAEs principais e secundários, coortes de abertura e recorte de fabricação de vinho por município. A rotina separada de extração para o mapa preserva CNPJ e endereço cadastral dos estabelecimentos do recorte; veja `docs/mapa-fabricantes.md`. Nenhum contato telefônico ou e-mail é exportado. Não há publicação automática.
