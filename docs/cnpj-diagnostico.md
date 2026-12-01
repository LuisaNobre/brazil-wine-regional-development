> RELATÓRIO HISTÓRICO: os números abaixo se referem às fontes anteriores. A consolidação atual está em `artifacts/processed/vinicolas_validacao.html`; o dashboard não foi atualizado nesta etapa.

# Diagnóstico inicial do CNPJ — Rio Grande do Sul

Leitura completa de 10 arquivos de estabelecimentos.

- Registros nos arquivos nacionais: **56.520.622**.
- Registros no RS: **3.997.602**.
- Registros ativos no RS: **1.515.553**.
- Códigos municipais observados no RS: **497**.

As contagens são de registros, sem verificação de duplicidade de CNPJ entre arquivos. A data de referência da base ainda não foi identificada.

## Situação cadastral no RS

| Código | Situação | Registros |
| --- | --- | ---: |
| 01 | Nula | 6.021 |
| 02 | Ativa | 1.515.553 |
| 03 | Suspensa | 8.499 |
| 04 | Inapta | 508.955 |
| 08 | Baixada | 1.958.574 |

## Fabricação de vinho — CNAE 1112700

Registros ativos: **690** com atividade principal e **226** somente como secundária; **916** no conjunto.

| Município (código Receita) | Principal | Somente secundária | Total |
| --- | ---: | ---: | ---: |
| FLORES DA CUNHA (8661) | 134 | 10 | 144 |
| BENTO GONCALVES (8541) | 81 | 28 | 109 |
| CAXIAS DO SUL (8599) | 80 | 10 | 90 |
| GARIBALDI (8669) | 49 | 5 | 54 |
| FARROUPILHA (8655) | 32 | 6 | 38 |
| MONTE BELO DO SUL (5993) | 25 | 3 | 28 |
| NOVA PADUA (5991) | 25 | 1 | 26 |
| PORTO ALEGRE (8801) | 7 | 17 | 24 |
| ANTONIO PRADO (8515) | 16 | 5 | 21 |
| SAO MARCOS (8883) | 19 | 0 | 19 |
| PINTO BANDEIRA (1160) | 14 | 4 | 18 |
| NOVA ROMA DO SUL (7377) | 8 | 3 | 11 |
| SANTANA DO LIVRAMENTO (8845) | 7 | 3 | 10 |
| VERANOPOLIS (8959) | 8 | 2 | 10 |
| GRAMADO (8681) | 5 | 4 | 9 |
| ROLANTE (8823) | 8 | 1 | 9 |
| COTIPORA (8977) | 8 | 0 | 8 |
| SANTA TEREZA (5995) | 7 | 0 | 7 |
| PELOTAS (8791) | 2 | 5 | 7 |
| ROSARIO DO SUL (8831) | 0 | 7 | 7 |

Os cinco primeiros municípios concentram 47,5% dos registros ativos deste recorte.

## Qualidade e limites

Linhas fora do leiaute: 0.

| Verificação no RS | Registros sinalizados |
| --- | ---: |
| cep_formato_invalido_ou_ausente | 2 |
| logradouro_ausente | 39 |
| numero_ausente_ou_sem_numero | 230.168 |

As verificações de CNPJ e CEP avaliam o formato, não dígitos verificadores ou existência do endereço. Um registro pode ter mais de um problema. Zero ocorrências não garante qualidade integral.

CNAE cadastrado não comprova produção efetiva nem abertura à visitação. O recorte inicial contempla fabricação de vinho; cultivo de uva e comércio de bebidas exigem classificações próprias.

O município é identificado pela tabela da Receita; mapas exigem correspondência validada com o IBGE. Coortes de abertura não representam uma série histórica do estoque ativo. O cadastro, isoladamente, não estima impacto no turismo ou no desenvolvimento.

Metodologia: `docs/cnpj.md`. Leiaute: https://www.gov.br/receitafederal/dados/cnpj-metadados.pdf
