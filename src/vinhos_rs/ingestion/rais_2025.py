"""Agregação incremental da RAIS 2025 por município e CNAE, sem microdados públicos."""
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import unicodedata
import zlib

import duckdb

ROOT = Path(__file__).resolve().parents[3]
WORK = ROOT / "artifacts/rais_2025"
PROCESSED = ROOT / "artifacts/processed"
VERSION = 1
REGIONS = {"SUL": ["PR", "SC", "RS"], "SP": ["SP"], "ES": ["ES"]}
PREFIX = {"41": "PR", "42": "SC", "43": "RS", "35": "SP", "32": "ES"}


def normalized(text):
    return "".join(c for c in unicodedata.normalize("NFD", text) if not unicodedata.combining(c)).lower()


def quote(text):
    return '"' + text.replace('"', '""') + '"'


def literal(text):
    return "'" + str(text).replace("'", "''") + "'"


def signature(path):
    stat = path.stat()
    return {"arquivo": path.relative_to(ROOT).as_posix(), "bytes": stat.st_size, "mtime_ns": stat.st_mtime_ns, "versao": VERSION}


def sources():
    result = {}
    for region in REGIONS:
        candidates = [p for p in (ROOT / "dados/RAIS/2025").rglob("*") if p.is_file()
                      and p.suffix.lower() in {".csv", ".txt", ".7z", ".zip"}
                      and re.search(r"(?:^|[^A-Z])" + region + r"(?:[^A-Z]|$)", p.stem.upper())]
        plain = [p for p in candidates if p.suffix.lower() in {".csv", ".txt"}]
        preferred = plain or candidates
        if len(preferred) > 1:
            raise ValueError(f"Mais de uma fonte para {region}: selecione uma versão para evitar dupla contagem.")
        result[region] = preferred[0] if preferred else None
    return result


def archive_ready(path):
    # Uma cópia em andamento pode já ter o tamanho final, mas ainda terminar em zeros.
    with path.open("rb") as stream:
        header = stream.read(32)
        if len(header) != 32 or not header.startswith(b"7z\xbc\xaf'\x1c"):
            raise ValueError("Cabeçalho 7z inválido ou cópia incompleta.")
        offset, length, crc = struct.unpack("<QQI", header[12:32])
        if length > 16 * 1024 * 1024 or offset + length + 32 > path.stat().st_size:
            raise ValueError("Arquivo 7z incompleto.")
        stream.seek(32 + offset)
        if zlib.crc32(stream.read(length)) != crc:
            raise ValueError("Cabeçalho final 7z incompleto; aguardar a conclusão da cópia.")


def extract(path, region, sig):
    if path.suffix.lower() in {".csv", ".txt"}:
        return path
    if path.suffix.lower() == ".7z":
        archive_ready(path)
    import zipfile
    version = hashlib.sha256(json.dumps(sig, sort_keys=True).encode()).hexdigest()[:16]
    folder = WORK / "extraidos" / region / version
    marker = folder / "origem.json"
    if marker.exists() and json.loads(marker.read_text(encoding="utf-8")) == sig:
        files = [p for p in folder.rglob("*") if p.suffix.lower() in {".csv", ".txt"}]
        if len(files) == 1:
            return files[0]
    folder.mkdir(parents=True, exist_ok=True)
    if path.suffix.lower() == ".zip":
        with zipfile.ZipFile(path) as archive:
            for name in archive.namelist():
                if not (folder / name).resolve().is_relative_to(folder.resolve()):
                    raise ValueError("Caminho inválido no arquivo compactado.")
            archive.extractall(folder)
    else:
        executable = shutil.which("7z") or str(Path(os.environ.get("ProgramData", "C:/ProgramData")) / "chocolatey/tools/7z.exe")
        if not Path(executable).exists():
            raise ValueError("Extraia o arquivo 7z localmente antes de executar; extrator não localizado.")
        listing = subprocess.run([executable, "l", "-slt", str(path)], capture_output=True, text=True, errors="replace")
        if listing.returncode:
            raise ValueError("Não foi possível abrir o arquivo 7z; pode estar em cópia.")
        for line in listing.stdout.split("----------")[-1].splitlines():
            if line.startswith("Path = ") and not (folder / line[7:]).resolve().is_relative_to(folder.resolve()):
                raise ValueError("Caminho inválido no arquivo compactado.")
        command = [executable, "x", str(path), "-o" + str(folder), "-y", "-bsp0", "-bso0"]
        completed = subprocess.run(command, capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if completed.returncode:
            raise ValueError("Extração incompleta; a fonte será incorporada quando estiver disponível.")
    files = [p for p in folder.rglob("*") if p.suffix.lower() in {".csv", ".txt"}]
    if len(files) != 1:
        raise ValueError("Esperado um arquivo de vínculos dentro do arquivo compactado.")
    marker.write_text(json.dumps(sig, ensure_ascii=False), encoding="utf-8")
    return files[0]


def layout(path):
    with path.open("rb") as stream:
        sample = stream.read(65536)
    try:
        sample.splitlines()[0].decode("utf-8-sig")
        text = sample.decode("utf-8-sig", errors="replace")
        encoding = "utf-8"
    except UnicodeDecodeError:
        text = sample.decode("latin-1")
        encoding = "latin-1"
    dialect = csv.Sniffer().sniff(text, delimiters=",;\t")
    headers = next(csv.reader([text.splitlines()[0]], dialect))
    def find(*fragments):
        matches = [h for h in headers if all(f in normalized(h) for f in fragments)]
        if len(matches) != 1:
            raise ValueError(f"Coluna não identificada univocamente: {fragments}")
        return matches[0]
    municipality = next((h for h in headers if normalized(h) in {"municipio - codigo", "municipio"}), None)
    if not municipality:
        raise ValueError("Coluna do município do estabelecimento não encontrada.")
    subclass = next((h for h in headers if "cnae 2.0 subclasse" in normalized(h)), None)
    cls = next((h for h in headers if "cnae 2.0 classe" in normalized(h)), None)
    if not (subclass or cls):
        raise ValueError("CNAE 2.0 classe/subclasse indisponível.")
    active = find("ativo", "31/12")
    pay = next((h for h in headers if normalized(h) in {"vl rem media nom", "vl rem media nominal"}), None)
    if not pay:
        raise ValueError("Remuneração média nominal não encontrada.")
    return {"encoding": encoding, "separator": dialect.delimiter, "headers": headers,
            "municipality": municipality, "active": active, "subclass": subclass, "class": cls, "pay": pay}


def aggregate(path, region, target, con):
    spec = layout(path)
    combined_es = region == "ES" and bool({"MG", "RJ"}.intersection(path.stem.upper().split("_")))
    if combined_es:
        spec["selecao_territorial"] = "Somente municípios do ES (prefixo IBGE 32) da fonte conjunta MG/ES/RJ"
    print(f"{region}: {spec['encoding']}, separador {spec['separator']!r}, {len(spec['headers'])} colunas, CNAE {'subclasse' if spec['subclass'] else 'classe'}.", flush=True)
    columns = ",".join(literal(h) + ":'VARCHAR'" for h in spec["headers"])
    con.execute(f"CREATE OR REPLACE VIEW entrada AS SELECT * FROM read_csv({literal(path)}, columns={{{columns}}}, header=true, auto_detect=false, delim={literal(spec['separator'])}, quote='\"', escape='\"', encoding={literal(spec['encoding'])}, strict_mode=true)")
    cleaned = lambda name: f"regexp_replace(trim(coalesce({quote(name)},'')), '[^0-9]', '', 'g')" if name else "''"
    territory_filter = f" AND left({cleaned(spec['municipality'])},2)='32'" if combined_es else ""
    sub = cleaned(spec["subclass"])
    cls = cleaned(spec["class"])
    raw_pay = f"replace(trim({quote(spec['pay'])}), ' ', '')"
    pay = f"try_cast(CASE WHEN contains({raw_pay},',') THEN replace(replace({raw_pay},'.',''),',','.') ELSE {raw_pay} END AS DOUBLE)"
    cases = " ".join(f"WHEN '{prefix}' THEN '{uf}'" for prefix, uf in PREFIX.items())
    fallback = literal(region) if region in {"SP", "ES"} else "NULL"
    source = f"""
      WITH limpo AS (
        SELECT {cleaned(spec['municipality'])} AS codigo_original,
               CASE WHEN length({sub}) BETWEEN 6 AND 7 THEN lpad({sub},7,'0') END AS cnae_subclasse,
               CASE WHEN length({cls}) BETWEEN 4 AND 5 THEN lpad({cls},5,'0') END AS classe_original,
               {pay} AS remuneracao
        FROM entrada WHERE try_cast(trim({quote(spec['active'])}) AS INTEGER)=1{territory_filter}
      ), normal AS (
        SELECT CASE WHEN length(codigo_original) IN (6,7) THEN left(codigo_original,6) END AS codigo_municipio_6,
               CASE left(codigo_original,2) {cases} ELSE {fallback} END AS uf,
               cnae_subclasse, coalesce(left(cnae_subclasse,5),classe_original) AS cnae_classe,
               CASE WHEN isfinite(remuneracao) AND remuneracao>0 THEN remuneracao END AS remuneracao
        FROM limpo
      )
      SELECT {literal(region)} AS fonte_regiao,uf,codigo_municipio_6,cnae_subclasse,cnae_classe,
             count(*)::BIGINT AS vinculos_ativos,count(remuneracao)::BIGINT AS remuneracoes_validas,
             coalesce(sum(remuneracao),0)::DOUBLE AS remuneracao_soma
      FROM normal GROUP BY uf,codigo_municipio_6,cnae_subclasse,cnae_classe
    """
    temporary = target.with_suffix(".partial.parquet")
    con.execute(f"COPY ({source}) TO {literal(temporary)} (FORMAT PARQUET, COMPRESSION ZSTD)")
    allowed = REGIONS[region]
    bad = con.execute(f"SELECT count(*) FROM read_parquet({literal(temporary)}) WHERE uf IS NOT NULL AND uf NOT IN ({','.join(literal(x) for x in allowed)})").fetchone()[0]
    if bad:
        temporary.unlink()
        raise ValueError("A fonte contém estados fora da região esperada; interrompido para evitar sobreposição.")
    temporary.replace(target)
    return {k: v for k, v in spec.items() if k != "headers"}


def main():
    WORK.mkdir(parents=True, exist_ok=True)
    PROCESSED.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    con.execute("SET memory_limit='768MB'")
    con.execute("SET threads=2")
    con.execute(f"SET temp_directory={literal(WORK / 'duckdb_tmp')}")
    manifest = {"ano": 2025, "fontes": {}}
    caches = []
    for region, path in sources().items():
        cache = WORK / f"rais_2025_{region}.parquet"
        meta = cache.with_suffix(".json")
        if not path:
            manifest["fontes"][region] = {"status": "ausente", "ufs": REGIONS[region]}
            continue
        sig = signature(path)
        if cache.exists() and meta.exists() and json.loads(meta.read_text(encoding="utf-8"))["assinatura"] == sig:
            details = json.loads(meta.read_text(encoding="utf-8"))
            print(f"{region}: agregado existente reutilizado.", flush=True)
        else:
            try:
                plain = extract(path, region, sig)
            except (ValueError, OSError) as error:
                print(f"{region}: pendente — {error}", flush=True)
                manifest["fontes"][region] = {"status": "pendente", "ufs": REGIONS[region], "motivo": str(error), "assinatura": sig}
                continue
            details = {"assinatura": sig, "leiaute": aggregate(plain, region, cache, con)}
            if signature(path) != sig:
                cache.unlink(missing_ok=True)
                raise ValueError("A fonte mudou durante a leitura. Aguardar o fim da cópia.")
            meta.write_text(json.dumps(details, ensure_ascii=False, indent=2), encoding="utf-8")
        caches.append(cache)
        totals = con.execute(f"SELECT sum(vinculos_ativos),sum(remuneracoes_validas),sum(vinculos_ativos) FILTER(WHERE uf IS NULL) FROM read_parquet({literal(cache)})").fetchone()
        manifest["fontes"][region] = {"status": "disponivel", "ufs": REGIONS[region], **details, "vinculos_ativos": totals[0], "remuneracoes_validas": totals[1], "sem_uf": totals[2] or 0}
        print(f"{region}: {totals[0]:,} vínculos ativos; {totals[1]:,} remunerações válidas.", flush=True)
    if caches:
        con.read_parquet([str(p) for p in caches]).create_view("agregados")
        target = PROCESSED / "rais_2025_municipio_cnae.parquet"
        temporary = target.with_suffix(".partial.parquet")
        con.execute(f"COPY agregados TO {literal(temporary)} (FORMAT PARQUET, COMPRESSION ZSTD)")
        temporary.replace(target)
    (WORK / "cache_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    con.close()


if __name__ == "__main__":
    main()
