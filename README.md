# Vinhos, turismo e desenvolvimento no Rio Grande do Sul

Projeto de análise territorial com processamento em Python e apresentação em site estático, preparado para GitHub Pages. O site tem quatro páginas com navegação direta e fontes identificadas:

- `site/index.html` — **Análise econômica**: relatório sobre concentração territorial e maturidade cadastral dos polos vinícolas, com tabelas, gráficos e dados municipais agregados.
- `site/receita.html` — **Receita Federal**: CNPJs ativos com CNAE de fabricação de vinho; mapa de pontos, início de atividade e distribuição municipal. Não recebe nomes ou atividades do SIPEAGRO.
- `site/sipeagro.html` — **SIPEAGRO**: universo próprio da planilha do MAPA, com categorias, múltiplas atividades por CNPJ, mapa municipal e tabela. Não depende do CNAE ou da situação cadastral da Receita.
- `site/municipios.html` — **Municípios e desenvolvimento**: comparação territorial das contagens escolhidas com turismo, Idese e emprego formal; mapa, dispersão e tabela, sempre com fonte e período.

## Organização

```text
config/analysis.json      Parâmetros científicos e caminhos do pipeline
 dados/                  Bases originais existentes (locais, fora do Git)
src/vinhos_rs/
  ingestion/             Leitura e padronização de cada fonte
  geography/             Correspondências municipais, geometrias e qualidade espacial
  indicators/            Indicadores de vinho, turismo e desenvolvimento
  analysis/              Comparações, séries e modelos estatísticos
  export/                Dados agregados e geometrias para o navegador
  cli.py                 Comandos reproduzíveis
notebooks/               Exploração e narrativa da pesquisa
artifacts/               Inventário, intermediários e resultados locais
site/                    HTML, CSS e JavaScript para GitHub Pages
  public/data/           Somente dados aprovados para publicação
  src/                   Interface, filtros, mapas e gráficos
  content/               Textos analíticos e metodologia
 docs/                   Arquitetura, método e contrato de dados
.github/workflows/       Publicação manual no GitHub Pages
```

## Começar

No PowerShell, na raiz do projeto:

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[research]"
.\.venv\Scripts\vinhos-rs inventory
```

O inventário também funciona sem instalar dependências:

```powershell
python src/vinhos_rs/cli.py inventory
python -m http.server 8000 --directory site
```

Abra http://localhost:8000 para explorar o mapa. Os dados públicos já estão em `site/public/data/`; servir a pasta não exige instalar os pacotes analíticos.

## Arquitetura escolhida

Python para processar os arquivos locais; DuckDB para consultar as referências Parquet do CNEFE. Frontend estático com módulos JavaScript e MapLibre GL JS 5.6.1, distribuído localmente em `site/vendor/`. Gráficos usam SVG e HTML/CSS, sem dependências externas adicionais. As quatro páginas usam links relativos compatíveis com subdiretórios do GitHub Pages. Não há servidor Python em produção.

Filtros de ano, município, região, setor e normalização serão recalculados no navegador a partir de agregados. Mudanças de classificação CNAE, novas fontes e modelos estatísticos exigirão reexecutar o pipeline Python. O estado dos filtros poderá ser compartilhado pela URL.

## Publicação futura

Envie o código para um repositório, habilite Pages com GitHub Actions e execute manualmente o workflow `Publicar dashboard`. Ele publica apenas `site/`. As bases brutas e `artifacts/` ficam fora da publicação. Antes de executar, revisar os arquivos de `site/public/data/`.

## Página inicial de análise econômica

O relatório em `site/index.html` está pronto para servir como HTML estático, inclusive sem JavaScript. A consulta da Receita Federal permanece em `site/receita.html`. O menu das quatro páginas permite alternar entre o relatório e as consultas existentes.

Para atualizar somente a apresentação dos resultados de idade já definidos:

```powershell
python -X utf8 src/vinhos_rs/export/economic_home.py
```

O exportador reutiliza os cálculos de `analise_idade_vinicolas.py` sobre `artifacts/processed/vinicolas_sipeagro_cnpj.parquet`. Não lê bases brutas, não faz downloads e não executa outros processadores. O modelo editorial está em `site/content/analise-economica.template.html`; novos blocos podem ser acrescentados nesse modelo. O estilo da página está em `site/src/economic-report.css`.

Somente estatísticas por município são exportadas em CSV e JSON para `site/public/data/analise-economica/`. A referência das idades é 2025; a extração cadastral é novembro de 2026. As contagens do Anuário e da análise têm critérios diferentes. O site não depende da execução do Python em produção.

## Próximas etapas

1. Confirmar datas de referência das extrações CNPJ, SIPEAGRO e RAIS e unidades monetárias do turismo.
2. Revisar localidades ambíguas do SIPEAGRO e a precisão dos pontos aproximados por CEP.
3. Avaliar comparabilidade temporal, diferenças de porte municipal e estratégia de inferência antes de atribuir impactos causais.

Veja `docs/methodology.md` e `docs/data-contract.md`.

## Análise do cadastro CNPJ

A primeira rotina analítica está em `src/vinhos_rs/ingestion/cnpj.py`. Ela lê os arquivos de estabelecimentos em fluxo, seleciona o RS e produz agregados locais por município, situação cadastral e CNAE. Metodologia e limites estão em `docs/cnpj.md`.

```powershell
python -X utf8 src/vinhos_rs/ingestion/cnpj.py
python -X utf8 src/vinhos_rs/analysis/cnpj_report.py
```

O segundo comando gera `docs/cnpj-diagnostico.md` após a conclusão do primeiro. Resultados detalhados ficam em `artifacts/cnpj/`, fora do Git e da publicação.

## Atualizar as páginas de consulta

Para apenas visualizar os dados já preparados, execute `python visualizar_mapa.py`. O comando abre o navegador e serve o site em uma porta local disponível. Use Ctrl+C no terminal para encerrar.

```powershell
python -X utf8 src/vinhos_rs/ingestion/wine_establishments.py
python -X utf8 src/vinhos_rs/geography/wine_map.py
python -X utf8 src/vinhos_rs/export/sipeagro_page.py
python -X utf8 src/vinhos_rs/ingestion/rais_municipal.py
python -X utf8 src/vinhos_rs/export/municipal_page.py
python -m http.server 8000 --directory site
```

As rotinas da Receita e do SIPEAGRO são independentes. A exportação municipal usa apenas contagens agregadas de cada cadastro, acrescidas das bases DEE-RS, Idese e RAIS. A geografia usa referências IBGE e CNEFE/IPEA; os primeiros downloads exigem internet. A agregação RAIS percorre o arquivo local e mantém somente totais municipais. Nenhum microdado de trabalhador é publicado.

Cada página tem seus próprios filtros, estado na URL e CSV identificado pela fonte. O seletor territorial permite uma ou várias UFs ou Brasil inteiro, preserva a escolha nos links entre páginas e começa no RS. A Receita contém 1.996 CNPJs ativos no Brasil (916 no RS). O SIPEAGRO oferece 9.985 CNPJs no país, dos quais 3.655 na categoria VINHO (755 no RS). A comparação territorial cobre 5.571 unidades municipais da referência IBGE. Turismo e Idese têm cobertura somente no RS; emprego cobre PR, SC e RS. Fora dessas coberturas, os indicadores ficam ausentes, nunca recebem zero. Veja `docs/paginas.md` e `docs/mapa-fabricantes.md`.

O cruzamento individual por CNPJ realizado anteriormente continua disponível como auditoria separada em `docs/sipeagro-cruzamento.md` e `artifacts/sipeagro/`. Ele não alimenta as páginas cadastrais.

## Consolidação nacional SIPEAGRO e Receita — fontes de novembro de 2026

```powershell
python -X utf8 process_vinicolas.py
```

O comando usa somente as fontes e referências IBGE locais. Exige as dez partes da Receita (0–9), atualiza os caches do SIPEAGRO com a data de concessão e inclui PF por registro MAPA e PJ por CNPJ completo. A Receita é percorrida uma vez, sem filtro prévio de CNAE ou situação para localizar o SIPEAGRO. Partes inalteradas são reutilizadas por assinatura, com SHA-256 registrado na primeira leitura completa.

Saídas em `outputs.processed` de `config/analysis.json`, atualmente `artifacts/processed/`:

- `vinicolas_sipeagro_cnpj.parquet`: definição principal (legislação de vinhos + categoria VINHO + PRODUTOR OU ELABORADOR na mesma linha) **ou** Cantina na categoria VINHO; as duas indicadoras são independentes. Uma linha por CNPJ/PJ ou registro MAPA/PF.
- `estabelecimentos_cnaes_vinho_uva.parquet`: todos os estabelecimentos com 1112700 ou 0132600 como CNAE principal/secundário, em qualquer situação cadastral. Estabelecimentos no exterior permanecem sinalizados, sem município brasileiro.
- Dicionários JSON por base e `vinicolas_validacao.json` / `.html`, com contagens por UF, identificadores, datas, concessões antigas, múltiplas localidades e divergências territoriais.

Datas de concessão e de início cadastral permanecem separadas. A primeira concessão de produção considera somente as linhas da definição principal; não comprova início efetivo da produção. Conflitos municipais e distritos ambíguos ficam sem código final, com candidatos e códigos de cada fonte preservados. `codigo_ibge_presente_pib` verifica a presença do código em `pib_municipios.parquet`, sem criar indicadores econômicos ou estoques históricos.

Os agregados gerais anteriores ficam em `artifacts/legados_anteriores_consolidacao/`; `artifacts/atualizacao_fontes.json` identifica resultados atuais e históricos. As páginas e os dados em `site/` **não são alterados** por esse processamento. Os números do dashboard descritos acima correspondem à sua publicação anterior, não à nova consolidação. Os produtos locais incluem dados cadastrais PF e não devem ser copiados integralmente para arquivos públicos.

## Caracterização municipal e integração ao PIB

```powershell
python -X utf8 process_painel_economico.py
```

O script lê somente os três Parquets processados: PIB, SIPEAGRO enriquecido e estabelecimentos por CNAE. Grava `caracterizacao_vitivinicola_municipal.parquet`, `painel_economico_municipal.parquet`, os respectivos dicionários JSON e `painel_economico_validacao.html` / `.json` na pasta de processados.

A classificação principal combina a presença de produtor de vinho pela definição SIPEAGRO (PJ/PF, sem filtro de situação da Receita) com cultivo de uva por CNPJ ativo, principal ou secundário. Há classificações alternativas por CNAE de fabricação de vinho ativo, em todas as situações e apenas principal ativo. As contagens por papel são separadas, e os totais por atividade e entre fontes usam identificadores distintos para evitar sobreposição. Datas sem observação permanecem nulas; zero em uma contagem significa nenhuma unidade identificada com território elegível.

As características cadastrais da extração de 2026 são repetidas por município no painel histórico, com referência explícita e `caracterizacao_historica_observada = false`. Não se trata de exposição anual observada. A primeira concessão específica de produção e o início cadastral mais antigo com CNAE de vinho permanecem separados. O script valida a preservação integral das 122.466 linhas e dos valores e tipos originais do PIB. Para futuras publicações do PIB, o total esperado pode ser informado com `--expected-pib-rows`. Nenhuma taxa de crescimento ou alteração do dashboard é realizada.

## Análise exploratória do crescimento nominal

```powershell
python -X utf8 analise_crescimento_economico.py --min-grupo 10 --processos-graficos 3
```

Requer DuckDB e Matplotlib, já previstos nas dependências do projeto e de pesquisa. Nesta máquina, o lançador também reconhece dependências locais em `artifacts/analise_crescimento_economico/deps/`. O script lê apenas `painel_economico_municipal.parquet` e grava tabelas CSV/Parquet, figuras PNG/SVG, relatório HTML, metodologia, resumo de terminal e JSONs agregados em `artifacts/analise_crescimento_economico/`.

São comparados Brasil, RS, MG e SP, pelas classificações A (presença de produtores), B (quatro grupos vinho/uva) e C (intensidade 0, 1, 2–5, 6–10 e >10). Taxas são calculadas por município, com extremos válidos, antes das estatísticas não ponderadas. Os índices também são normalizados por município antes de calcular médias e medianas. VABs encerram em 2021. Participações setoriais usam VAB total como denominador, e suas variações são expressas em pontos percentuais.

Zeros iniciais não geram taxas. Valores negativos são preservados e sinalizados; CAGR exige base positiva e final não negativo. Valores extremos, identificados por Tukey em amostras com pelo menos quatro municípios, permanecem nas estatísticas e gráficos. O limiar de grupo pequeno é configurável e não exclui grupos. Sinais de descontinuidade territorial são exportados, sem presumir que códigos contínuos garantam limites constantes.

Os gráficos são renderizados em processos independentes (`--processos-graficos 1` para execução sequencial), com cache validado por dados, código, parâmetros, versões gráficas e hashes dos arquivos. Os JSONs em `agregados/` são preparados para reutilização futura, mas nada é copiado para `site/`. A análise é nominal, retrospectiva e descritiva, usando classificação de novembro de 2026; não estima efeitos causais nem crescimento real.
