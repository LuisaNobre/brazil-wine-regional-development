# Arquitetura

Fluxo: dados originais → ingestão → Parquet intermediário → integração municipal → indicadores e análises → exportação agregada → site estático.

Usar DuckDB para projeção de colunas e filtros antes de materializar bases grandes. Preservar arquivos originais. Geometrias em WGS84 no site; operações de distância e área devem usar projeção métrica apropriada, documentada por operação.

MapLibre renderizará camadas vetoriais com GPU. Começar com GeoJSON municipal simplificado; migrar para tiles vetoriais se medições de tamanho e fluidez justificarem. Carregar dados por tema/período, evitar microdados no navegador e usar Web Workers se os cálculos bloquearem a interface. Definir orçamento de tamanho e medir em celular antes de publicar.

ECharts terá séries temporais, rankings, dispersões e composição setorial vinculados aos mesmos filtros do mapa. Cada visual deverá informar unidade, período, fonte, ausências e método. Textos editoriais devem distinguir resultados fixos de trechos atualizados pelos filtros.

Usar URLs relativas para funcionar em GitHub Pages sob /nome-do-repositorio/. Sem chaves privadas no frontend. Documentar provedores, licenças e atribuição de mapas; não escolher um basemap antes de avaliar suas condições de uso.
