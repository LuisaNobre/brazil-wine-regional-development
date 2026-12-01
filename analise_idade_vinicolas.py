import duckdb
import pandas as pd

df = duckdb.read_parquet(
    "artifacts/processed/vinicolas_sipeagro_cnpj.parquet"
).df()

# Municípios selecionados pelo Anuário do Vinho 2026
municipios = pd.DataFrame([
    ("RS", "Flores da Cunha", 114),
    ("RS", "Bento Gonçalves", 66),
    ("RS", "Caxias do Sul", 63),
    ("RS", "Garibaldi", 46),
    ("RS", "Farroupilha", 24),
    ("RS", "Monte Belo do Sul", 24),
    ("RS", "Nova Pádua", 22),
    ("SC", "Pinheiro Preto", 21),
    ("RS", "Antônio Prado", 13),
    ("RS", "São Marcos", 11),
    ("RS", "Nova Roma do Sul", 11),
    ("SP", "Jundiaí", 11),
    ("ES", "Santa Teresa", 10),
    ("SP", "São Roque", 10)
], columns=["uf", "municipio_ibge", "n_anuario"])

# Selecionar produtores de vinho
df = df[df["vinicola_definicao_principal"] == True].copy()

df = df.merge(
    municipios,
    on=["uf", "municipio_ibge"],
    how="inner"
)

# Converter datas
df["ano_cnpj"] = pd.to_datetime(
    df["data_inicio_atividade"], errors="coerce"
).dt.year

df["ano_mapa"] = pd.to_datetime(
    df["primeira_data_concessao_producao_vinho"],
    errors="coerce"
).dt.year

# Excluir concessões posteriores a 2025
df = df[df["ano_mapa"] <= 2025].copy()

# Calcular idade em anos de calendário
df["idade_cnpj"] = 2025 - df["ano_cnpj"]
df["idade_mapa"] = 2025 - df["ano_mapa"]

df.loc[df["idade_cnpj"] < 0, "idade_cnpj"] = None

# Estatísticas por município
resultado = df.groupby(
    ["uf", "municipio_ibge"]
).agg(
    n_vinicolas=("id_estabelecimento", "nunique"),
    n_com_cnpj=("idade_cnpj", "count"),
    primeira_abertura=("ano_cnpj", "min"),
    primeiro_registro_mapa=("ano_mapa", "min"),
    idade_media_cnpj=("idade_cnpj", "mean"),
    idade_mediana_cnpj=("idade_cnpj", "median"),
    idade_media_mapa=("idade_mapa", "mean"),
    idade_mediana_mapa=("idade_mapa", "median"),
    pct_mais_20_anos=("idade_mapa",
                     lambda x: (x > 20).mean() * 100),
    pct_menos_10_anos=("idade_mapa",
                      lambda x: (x < 10).mean() * 100)
).reset_index()

resultado = municipios.merge(
    resultado,
    on=["uf", "municipio_ibge"],
    how="left"
)

print(resultado.round(1).to_string(index=False))