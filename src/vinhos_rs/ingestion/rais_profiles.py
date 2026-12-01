"""Leitura adicional, em fluxo, dos campos de idade e porte da RAIS 2025.

O histograma conjunto permanece local. Não identifica estabelecimentos distintos.
"""
import json
from pathlib import Path
import sys

import duckdb

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from vinhos_rs.ingestion import rais_2025 as base

ROOT = Path(__file__).resolve().parents[3]
WORK = ROOT / "artifacts/rais_2025/perfis"
VERSION = 1


def aggregate(path, region, target, con):
    spec = base.layout(path)
    age = next(h for h in spec["headers"] if base.normalized(h) == "idade")
    size = next(h for h in spec["headers"] if base.normalized(h) == "tamanho estabelecimento - codigo")
    q, lit = base.quote, base.literal
    columns = ",".join(lit(h) + ":'VARCHAR'" for h in spec["headers"])
    con.execute(f"CREATE OR REPLACE VIEW entrada_perfis AS SELECT * FROM read_csv({lit(path)}, columns={{{columns}}}, header=true, auto_detect=false, delim={lit(spec['separator'])}, quote='\"', escape='\"', encoding={lit(spec['encoding'])}, strict_mode=true)")
    clean = lambda name: f"regexp_replace(trim(coalesce({q(name)},'')), '[^0-9]', '', 'g')" if name else "''"
    raw_pay = f"replace(trim({q(spec['pay'])}), ' ', '')"
    pay = f"try_cast(CASE WHEN contains({raw_pay},',') THEN replace(replace({raw_pay},'.',''),',','.') ELSE {raw_pay} END AS DOUBLE)"
    prefixes = {"SUL": ["42", "43"], "SP": ["35"], "ES": ["32"]}[region]
    source = f"""
      WITH campos AS (
        SELECT left({clean(spec['municipality'])},6) AS codigo_municipio_6,
          CASE WHEN length({clean(spec['subclass'])}) BETWEEN 6 AND 7 THEN lpad({clean(spec['subclass'])},7,'0') END AS subclasse,
          CASE WHEN length({clean(spec['class'])}) BETWEEN 4 AND 5 THEN lpad({clean(spec['class'])},5,'0') END AS classe,
          try_cast(trim({q(age)}) AS DOUBLE) AS idade_original,
          try_cast(trim({q(size)}) AS INTEGER) AS porte_original,{pay} AS pagamento
        FROM entrada_perfis
        WHERE try_cast(trim({q(spec['active'])}) AS INTEGER)=1
          AND left({clean(spec['municipality'])},2) IN ({','.join(lit(p) for p in prefixes)})
      ), grupos AS (
        SELECT *, CASE
          WHEN subclasse='0132600' OR (subclasse IS NULL AND classe='01326') THEN 'uva'
          WHEN subclasse='1112700' OR (subclasse IS NULL AND classe='11127') THEN 'vinho'
          WHEN left(coalesce(left(subclasse,5),classe),2)='55' THEN 'alojamento'
          WHEN left(coalesce(left(subclasse,5),classe),2)='56' THEN 'alimentacao'
          WHEN left(coalesce(left(subclasse,5),classe),2)='79' THEN 'agencias' END AS atividade
        FROM campos
      ), normal AS (
        SELECT codigo_municipio_6,atividade,
          CASE WHEN isfinite(idade_original) AND idade_original BETWEEN 14 AND 100 AND floor(idade_original)=idade_original THEN idade_original::INTEGER END AS idade,
          CASE WHEN porte_original=2 THEN 0 WHEN porte_original IN (3,4) THEN 1
               WHEN porte_original=5 THEN 2 WHEN porte_original=6 THEN 3
               WHEN porte_original BETWEEN 7 AND 10 THEN 4 END AS porte,
          CASE WHEN isfinite(pagamento) AND pagamento>0 THEN pagamento END AS remuneracao
        FROM grupos WHERE atividade IS NOT NULL
      )
      SELECT CASE left(codigo_municipio_6,2) WHEN '42' THEN 'SC' WHEN '43' THEN 'RS' WHEN '35' THEN 'SP' WHEN '32' THEN 'ES' END AS uf,
        codigo_municipio_6,atividade,idade,porte,remuneracao,count(*)::BIGINT AS vinculos
      FROM normal GROUP BY codigo_municipio_6,atividade,idade,porte,remuneracao
    """
    temporary = target.with_suffix(".partial.parquet")
    con.execute(f"COPY ({source}) TO {lit(temporary)} (FORMAT PARQUET,COMPRESSION ZSTD)")
    temporary.replace(target)


def main():
    WORK.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    con.execute("SET memory_limit='768MB'")
    con.execute("SET threads=2")
    con.execute(f"SET temp_directory={base.literal(WORK / 'temporario')}")
    caches = []
    for region, source in base.sources().items():
        if source is None:
            raise ValueError(f"Fonte {region} indisponível para a análise complementar.")
        signature = {"origem": base.signature(source), "versao_perfis": VERSION}
        target = WORK / f"perfis_{region}.parquet"
        marker = target.with_suffix(".json")
        if target.exists() and marker.exists() and json.loads(marker.read_text(encoding="utf-8")) == signature:
            print(f"{region}: perfis em cache reutilizados.", flush=True)
        else:
            plain = base.extract(source, region, signature["origem"])
            print(f"{region}: agregando idade, porte e remuneração das cinco atividades.", flush=True)
            aggregate(plain, region, target, con)
            if base.signature(source) != signature["origem"]:
                target.unlink(missing_ok=True)
                raise ValueError("Fonte alterada durante a leitura.")
            marker.write_text(json.dumps(signature, ensure_ascii=False, indent=2), encoding="utf-8")
        caches.append(str(target))
        n = con.execute(f"SELECT sum(vinculos) FROM read_parquet({base.literal(target)})").fetchone()[0]
        print(f"{region}: {n:,} vínculos das atividades selecionadas.", flush=True)
    output = ROOT / "artifacts/processed/rais_2025_perfis_histograma.parquet"
    temporary = output.with_suffix(".partial.parquet")
    con.read_parquet(caches).create_view("perfis")
    con.execute(f"COPY perfis TO {base.literal(temporary)} (FORMAT PARQUET,COMPRESSION ZSTD)")
    temporary.replace(output)
    con.close()


if __name__ == "__main__":
    main()
