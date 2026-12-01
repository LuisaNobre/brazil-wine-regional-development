# Contrato de dados público

As páginas publicam arquivos distintos em `site/public/data/`:

Cobertura nacional: os registros cadastrais e municipais têm UF explícita; `sipeagro.json` contém pessoas jurídicas do país inteiro. O estado territorial é compartilhado pela URL (`uf=RS&uf=SC`, ou `uf=*` para Brasil); sem parâmetro, o padrão é RS. Nos indicadores, `ufs_disponiveis` documenta a cobertura: turismo/Idese somente RS, RAIS somente PR/SC/RS. Fora da cobertura, a chave de valor fica ausente e a interface a converte em null. Dentro da cobertura RAIS, ausência de vínculos no arquivo equivale a zero. Os cadastros com UF EX são excluídos.

- `fabricantes.geojson`: somente dados cadastrais da Receita e referências geográficas, um Feature por CNPJ ativo com CNAE de fabricação de vinho; geometria Point ou null. Nome fantasia quando disponível, CNPJ, endereço, CEP, município, situação, início de atividade, CNAE e precisão da coordenada. Nenhum campo ou nome do SIPEAGRO é incorporado.
- `mapa-metadata.json`: contagens, cobertura, motivos de ausência, fontes, data de geração e data de referência desconhecida da base CNPJ.
- `municipios-br.geojson`: malha simplificada nacional do IBGE; `codarea` identifica o município. Preserva a malha intermediária do RS e usa qualidade mínima nas demais UFs.
- `estados.json`: nomes e siglas das 27 UFs, para o seletor territorial compartilhado.
- `sipeagro.json`: universo próprio de pessoas jurídicas do Brasil na planilha SIPEAGRO; razão social, CNPJ, UF, localidades originais, município relacionado quando não ambíguo, categorias, atividades por categoria e códigos de registro. Não contém CNAE, início de atividade ou situação da Receita. Situação e validade do registro são null. Referências IBGE acompanham os dados para o mapa municipal.
- `municipios-indicadores.json`: um registro por município IBGE, com contagens agregadas separadas de Receita e SIPEAGRO e dicionários de indicadores por período. Metadados identificam fonte, unidade, anos disponíveis, cobertura e exclusões. A referência RAIS é `arquivo`, com ano confirmado null; não é rotulada como 2025 por estar nesse diretório.

As exportações temáticas abaixo permanecem propostas para as próximas etapas:

- `manifest.json`: versão do esquema, data de geração, períodos, indicadores disponíveis, fontes e caminhos.
- `municipios.geojson`: polígonos simplificados, código IBGE como texto e nome; geometria WGS84, procedência e licença documentadas.
- `indicadores-{tema}-{ano}.json`: linhas por código IBGE, ano, indicador, valor, unidade e status de qualidade.
- `dicionario.json`: descrição, fórmula, fonte, denominador, cobertura e limitações por indicador.

Chave de integração: código IBGE municipal de sete dígitos, validado antes da exportação. Valores indisponíveis devem ser null com motivo, nunca zero por conveniência. Incluir flags para supressão e não comparabilidade. Períodos e setores disponíveis devem vir do manifest, sem opções fictícias na interface.

Conforme o escopo solicitado para o mapa de estabelecimentos, CNPJ, nome fantasia e endereço cadastral fazem parte da camada pública. Telefones, e-mails, contatos pessoais e identificadores de trabalhadores não são exportados. As bases nacionais completas permanecem fora do Git e do site.
