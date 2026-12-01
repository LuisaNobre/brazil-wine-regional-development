import duckdb
import pandas as pd
import numpy as np

# 1. Importar a base existente
df = duckdb.read_parquet(
    "artifacts/processed/painel_economico_municipal.parquet"
).df()

df = df[df["sigla_uf"].isin(["RS", "MG", "SP"])].copy()

# 2. Características econômicas iniciais
base = df[df["ano"] == 2002].copy()

base["populacao"] = base["pib"] / base["pib_per_capita"]

base = base[
    (base["populacao"] > 0)
    & (base["pib_per_capita"] > 0)
    & (base["vab_total"] > 0)
].copy()

base["log_pop"] = np.log(base["populacao"])
base["log_pib_pc"] = np.log(base["pib_per_capita"])

base["share_agro"] = base["vab_agropecuaria"] / base["vab_total"]
base["share_ind"] = base["vab_industria"] / base["vab_total"]
base["share_serv"] = (
    base["vab_servicos_exceto_administracao_publica"]
    / base["vab_total"]
)

variaveis = [
    "log_pop",
    "log_pib_pc",
    "share_agro",
    "share_ind",
    "share_serv"
]

base = base.dropna(subset=variaveis)

# 3. Selecionar municípios comparáveis
pares = []

for uf in ["RS", "MG", "SP"]:

    b = base[base["sigla_uf"] == uf].copy()

    tratados = b[b["n_produtores_vinho_sipeagro"] > 0]

    controles = b[
        (b["n_produtores_vinho_sipeagro"] == 0)
        & (b["n_fabricacao_vinho_cnpj_ativos"] == 0)
    ]

    desvio = b[variaveis].std().replace(0, 1)

    for _, municipio in tratados.iterrows():

        diferencas = (
            controles[variaveis]
            - municipio[variaveis].astype(float)
        ) / desvio

        distancias = np.sqrt(
            (diferencas ** 2).sum(axis=1)
        )

        # Até três municípios mais próximos
        # Distância máxima preliminar de 1,5
        melhores = distancias[
            distancias <= 1.5
        ].nsmallest(3)

        for idx, distancia in melhores.items():
            pares.append({
                "uf": uf,
                "tratado": municipio["codigo_ibge"],
                "controle": controles.loc[idx, "codigo_ibge"],
                "distancia": distancia
            })

pares = pd.DataFrame(pares)

# 4. Calcular o crescimento econômico
indicadores = {
    "pib": 2023,
    "pib_per_capita": 2023,
    "vab_agropecuaria": 2021,
    "vab_industria": 2021,
    "vab_servicos_exceto_administracao_publica": 2021
}

resultados = []

for indicador, ano_final in indicadores.items():

    valores = df.pivot(
        index="codigo_ibge",
        columns="ano",
        values=indicador
    )

    crescimento = (
        valores[ano_final] / valores[2002] - 1
    ) * 100

    crescimento = crescimento.where(
        (valores[2002] > 0)
        & (valores[ano_final] >= 0)
    )

    p = pares.copy()

    p["crescimento_tratado"] = p["tratado"].map(crescimento)
    p["crescimento_controle"] = p["controle"].map(crescimento)

    p = p.dropna(
        subset=["crescimento_tratado", "crescimento_controle"]
    )

    # Cada município produtor recebe o mesmo peso
    p = p.groupby(["uf", "tratado"], as_index=False).agg(
        com_vinho=("crescimento_tratado", "first"),
        sem_vinho=("crescimento_controle", "mean")
    )

    for uf, g in p.groupby("uf"):

        resultados.append({
            "UF": uf,
            "indicador": indicador,
            "periodo": f"2002-{ano_final}",
            "n_produtores": len(g),
            "media_com": g["com_vinho"].mean(),
            "media_sem": g["sem_vinho"].mean(),
            "diferenca_pp": (
                g["com_vinho"] - g["sem_vinho"]
            ).mean(),
            "mediana_com": g["com_vinho"].median(),
            "mediana_sem": g["sem_vinho"].median()
        })

# 5. Apresentar resultados
resultado = pd.DataFrame(resultados)

print("\nMUNICIPIOS PAREADOS:")
print(pares.groupby("uf")["tratado"].nunique())

print("\nRESULTADOS ECONOMICOS:")
print(resultado.round(2).to_string(index=False))