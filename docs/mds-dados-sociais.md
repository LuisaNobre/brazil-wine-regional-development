# Dados sociais municipais — MI Social/MDS

## Situação da coleta em 30/11/2026

**Nenhuma observação municipal obtida. Cobertura temporal não verificável.** O teste pequeno, para Recife (`codigo_ibge=261160`), competência `202508`, solicitou apenas os totais de pessoas e famílias cadastradas. O POST retornou **HTTP 401**. O GET retornou HTTP 200, mas redirecionou para `https://www.gov.br/mds/pt-br/avisos`, com conteúdo HTML, sem JSON de dados. A execução completa foi interrompida na verificação inicial. Não foi gerado Parquet vazio nem usada outra fonte como substituição.

As evidências estão em `dados/CadastroUnicoMDS/MI_Social/`: corpos originais imutáveis por hash em `originais/`, URL, método, parâmetros, horário UTC, status e destino final em `requisicoes/`, e estado da última execução em `metadados/ultima_execucao.json`. O horário UTC pode corresponder ao dia seguinte à data local de extração. O arquivo XLSX já existente na pasta CadastroUnicoMDS foi preservado; não foi incorporado como série histórica.

## Fontes e implementação consultadas

- [Conceitos da API](https://strategicprojects.github.io/misocial/articles/api-concepts.html) e [introdução ao misocialr](https://strategicprojects.github.io/misocial/articles/getting-started.html).
- [Implementação R](https://github.com/StrategicProjects/misocial/tree/main/misocialr/R), especialmente `utils.R`, `dados.R` e `periodos.R`; [dicionário do pacote](https://github.com/StrategicProjects/misocial/blob/main/misocialr/inst/extdata/dictionary.csv). Cópias consultadas preservadas em `metadados/fontes/`. O dicionário é curado pelo pacote, não um catálogo oficial exaustivo do MDS.
- Endpoint: `https://aplicacoes.mds.gov.br/sagi/servicos/misocial`. Serviço Solr, POST com formulário URL-encoded; GET usado como diagnóstico. Não foi identificada exigência documentada de credencial pública; HTTP 401 não comprova, isoladamente, que seja necessário obter um token.
- Parâmetros: `q=*:*`, `wt=json`, filtros repetidos `fq`, seleção restrita `fl`, `rows=10000`, `sort=id asc` e `cursorMark`. Metadados de competência: `rows=0`, `facet=true`, `facet.field=anomes_s`, `facet.limit=-1`, `facet.mincount=1`, filtro `campo:[* TO *]`. Consulta nacional sem filtro geográfico. Descoberta de meses com valores não zero adiciona `AND -campo:0`.

## Indicadores e identificadores

Todos os identificadores abaixo estão confirmados **no dicionário do pacote**, não na resposta atual da API. A unidade é contagem de famílias ou pessoas, conforme indicado; são estoques cadastrais ou de beneficiários, não somas de entradas mensais.

| Conceito no extrator | Identificador original | Unidade / definição |
|---|---|---|
| cadunico_familias_total | cadun_qtd_familias_cadastradas_i | Famílias cadastradas |
| cadunico_pessoas_total | cadun_qtd_pessoas_cadastradas_i | Pessoas cadastradas |
| cadunico_familias_pobreza | cadun_qtd_familias_cadastradas_pobreza_pbf_i | Famílias na faixa administrativa de pobreza do PBF |
| cadunico_pessoas_pobreza | cadun_qtd_pessoas_cadastradas_pobreza_pbf_i | Pessoas na mesma faixa |
| cadunico_familias_baixa_renda | cadun_qtd_familias_cadastradas_baixa_renda_i | Famílias acima da linha de pobreza até meio salário mínimo por pessoa |
| cadunico_pessoas_baixa_renda | cadun_qtd_pessoas_cadastradas_baixa_renda_i | Pessoas na mesma faixa |
| bolsa_familia_familias | qtd_familias_beneficiarias_bolsa_familia_i | Famílias beneficiárias do PBF |
| bolsa_familia_pessoas | qtd_pessoas_beneficiarias_bolsa_familia_i | Pessoas beneficiárias do PBF |

**Nove identificadores pendentes:** `cadunico_familias_extrema_pobreza`, `cadunico_pessoas_extrema_pobreza`, `ivcad`, `nc`, `dpi`, `dca`, `tqa`, `dr`, `ch`. Ausentes do dicionário consultado; com a API indisponível, não foi possível verificar existência, aliases ou cobertura histórica. Não se conclui que sejam inexistentes no MDS. Campos de extrema pobreza de beneficiários do PBF não substituem extrema pobreza de todo o Cadastro Único. Não se substitui IVCAD por IDF.

O mapa opcional de campos aceita somente esses 17 conceitos. Deve conter identificadores documentados, por exemplo um objeto JSON relacionando conceito a campo original. **Não preencher por suposição.** Campos não mapeados não são consultados. Após recuperação do serviço, a extração padrão cobre os oito campos conhecidos; a conclusão dos 17 depende da confirmação dos nove restantes.

## Definições de renda e comparabilidade

A pobreza cadastral é uma classificação administrativa de renda familiar mensal por pessoa. Não equivale às linhas internacionais de pobreza nem ao conjunto da população municipal. O limite de meio salário mínimo varia com o salário mínimo da competência.

A [descrição do MDS das faixas atuais](https://www.gov.br/mds/pt-br/noticias-e-conteudos/desenvolvimento-social/noticias-desenvolvimento-social/desde-2023-mais-de-14-milhoes-de-pessoas-sairam-da-pobreza/) distingue pobreza, até R$ 218, e baixa renda, acima de R$ 218 até meio salário mínimo. **Essas duas faixas são mutuamente exclusivas**; a categoria abrangente “até meio salário mínimo” inclui ambas e não é outro nome para a faixa exclusiva de baixa renda. A expressão genérica “famílias de baixa renda”, usada para o público do Cadastro Único, pode ter esse sentido abrangente.

Historicamente, a separação entre extrema pobreza e pobreza também exige consultar o limite inferior da faixa: pobreza exclusiva exclui extrema pobreza; pobreza acumulada a inclui. Não somar esses recortes sem conhecer a definição de cada campo. A [ficha metodológica IN217 do MDS](https://wiki-sagi.mds.gov.br/en/home/DS/Cad/I/IN217) registra mudanças das faixas e a descontinuação da faixa específica de extrema pobreza em março de 2023, quando passou a ser utilizada uma faixa única de pobreza. O acesso direto à ficha retornou 403 nesta consulta; a informação sobre a descontinuação estava disponível no índice de busca. A correspondência mensal completa entre limites históricos e cada variável **permanece pendente de validação**, não foi aplicada aos dados.

Como referências legais das mudanças, o [Decreto 10.852/2021](https://www2.camara.leg.br/legin/fed/decret/2021/decreto-10852-8-novembro-2021-791943-norma-pe.html) regulamenta o Auxílio Brasil e a [MP 1.164/2023](https://www2.camara.leg.br/legin/fed/medpro/2023/medidaprovisoria-1164-2-marco-2023-793816-exposicaodemotivos-167300-pe.html) recria o Bolsa Família. Não atribuir retroativamente o limite atual de R$ 218 a toda a série. A tabela completa de vigência histórica não foi confirmada nesta extração interrompida.

## Transição entre programas

O [MDS documenta](https://www.gov.br/mds/pt-br/noticias-e-conteudos/Noticias/2023/nota-de-esclarecimento-4) a entrada do Auxílio Brasil em novembro de 2021 e a substituição pelo Bolsa Família em março de 2023. Novembro/2021–fevereiro/2023 requer atenção específica. O extrator não combina silenciosamente programas nem baixa campos adicionais do Auxílio Brasil. Sem resposta válida, não se sabe se os campos históricos selecionados cobrem esse intervalo, apresentam lacunas ou foram retrospectivamente preenchidos. Qualquer ausência permanece ausência; zero nacional no intervalo deve ser investigado, não interpretado automaticamente como inexistência de beneficiários.

## IVCAD e população de referência

O [IVCAD do MDS](https://www.gov.br/mds/pt-br/orgaos/SAGICAD/dados-e-ferramentas-informacionais/ivcad/ivcad) sintetiza seis dimensões: necessidade de cuidados (NC), desenvolvimento na primeira infância (DPI), desenvolvimento de crianças e adolescentes (DCA), trabalho e qualificação de adultos (TQA), disponibilidade de recursos (DR) e condições habitacionais (CH). São índices adimensionais, não percentuais de população pobre.

O [Observatório do Cadastro Único](https://paineis.mds.gov.br/public/extensions/observatorio-do-cadastro-unico/index.html) informa que o cálculo considera famílias beneficiárias do PBF e, entre as não beneficiárias, aquelas com cadastro atualizado em até dois anos e renda por pessoa de até meio salário mínimo. Não representa todas as famílias residentes no município. O acesso direto ao painel retornou 403; essa descrição estava indexada na busca. Não foi possível confirmar pelo endpoint MI Social o universo efetivamente utilizado em cada competência, a agregação municipal, as datas históricas disponíveis ou a estabilidade metodológica. Não se calculou IVCAD a partir de outras variáveis.

## Organização, processamento e atualização

Script independente: `download_dados_sociais.py`. Requer Python e a dependência `duckdb` já declarada no projeto. Todos os caminhos são resolvidos a partir do diretório do script, sem caminhos absolutos fixados no código.

```powershell
python download_dados_sociais.py --test-only
python download_dados_sociais.py
python download_dados_sociais.py --refresh
python download_dados_sociais.py --max-age-days 7
# Somente depois de confirmar identificadores adicionais:
python download_dados_sociais.py --field-map config/campos_mds_confirmados.json --refresh
```

O último caminho é um exemplo de configuração a fornecer, não um arquivo já existente. O script retorna código 1 em falha, registra a evidência e preserva qualquer base processada anterior. A opção `--test-only` também valida o formato Solr da resposta; HTML com HTTP 200 é falha.

As consultas bem-sucedidas ficam em cache por 30 dias, identificadas por método e parâmetros, com validação SHA-256 do corpo. Dentro desse prazo não se repete download. Depois do prazo ou com `--refresh`, as consultas são refeitas para detectar novas competências e revisões antigas; os corpos idênticos são armazenados uma única vez. Não há garantia de descoberta imediata de revisões durante a validade do cache. Não há suporte comprovado a ETag/Last-Modified no serviço; não se presume atualização por data de arquivo.

Quando houver acesso, o script descobre todas as competências dos campos selecionados, usa lotes nacionais anuais e paginação por cursor, preservando os JSON recebidos. Verifica quantidade total e ausência de documentos repetidos em cada lote. Uma execução interrompida pode reaproveitar páginas completas em cache; alterações na contagem durante a paginação interrompem a coleta. Nenhuma base parcial substitui a base final.

Produto previsto após coleta válida: `artifacts/processed/mds_social_municipal.parquet`, formato longo com `codigo_ibge_original`, `codigo_ibge` (texto de sete dígitos), `municipio`, `uf`, `competencia` (YYYYMM), `indicador`, `variavel_original`, `valor`, `status_publicacao`, `extraido_em`. A estrutura mensal é a documentada pelo cliente; não se interpola nem se agrega a periodicidade. A competência é preservada, não substituída pelo dia do download. O código de seis dígitos da API é associado ao cadastro IBGE local existente; conversões não encontradas ficam nulas, preservando o código original. Mudanças municipais históricas ainda podem exigir revisão territorial.

Valores ausentes não geram zeros artificiais ou linhas imputadas. Zeros originais são preservados. Facetas nacionais identificam competências sem nenhum valor não zero, sinalizadas como `sem_valor_nacional_nao_zero`; isso **não comprova** publicação ou ausência de política pública. Competências futuras recebem `competencia_futura_nao_validada`. Não usar esses estados como observações históricas validadas. A disponibilidade de publicação requer conferência adicional; não há inferência automática de uma data oficial de publicação. Valores não escalares, negativos ou não finitos e duplicatas município–competência–indicador interrompem a consolidação.

O arquivo `metadados/ultima_execucao.json` registra, após sucesso, contagens e cobertura por indicador e municípios sem conversão; `metadados/cobertura_api.json` preserva as facetas consultadas. São registros operacionais de extração, sem análise. Não se alteram o HTML, as demais bases nem seus processadores. A documentação presente é o único documento Markdown desta coleta.

## Cobertura efetivamente obtida

| Família de indicadores | Solicitados | Mapeados no pacote | Observações obtidas | Cobertura verificada |
|---|---:|---:|---:|---|
| Cadastro Único | 8 | 6 | 0 | Não verificável |
| Bolsa Família | 2 | 2 | 0 | Não verificável |
| IVCAD e dimensões | 7 | 0 | 0 | Não verificável |

O bloqueio de acesso impede cumprir a obtenção nacional histórica nesta execução. A coleta não está concluída: será necessário repetir o comando quando o serviço voltar e confirmar os identificadores pendentes. Não foi realizado qualquer cálculo de pobreza, análise econômica ou visualização.
