"""Localiza na Receita os CNPJs do SIPEAGRO com categoria VINHO, sem filtro CNAE."""
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


def run(root=Path.cwd()):
    # Reaproveita o levantamento nacional atualizado e suas dez assinaturas;
    # não há nova leitura dos CSVs quando os caches ainda são válidos.
    from vinhos_rs.ingestion.sipeagro import consolidate
    from vinhos_rs.ingestion.receita_national import run as national_run
    national_profiles=consolidate(root,uf=None)
    sipeagro=consolidate(root,uf='RS')['perfis']
    wanted={c for c,p in sipeagro.items() if p['categoria_vinho']}
    source=national_run(root,set(national_profiles['perfis']))
    with (root/'dados/receita_cnpj/municipios.csv').open(encoding='utf-8-sig',newline='') as stream:
        import csv
        municipalities=dict(csv.reader(stream,delimiter=';'))
    records={r['cnpj']:{**r,'municipio':municipalities.get(r['municipio_receita'])}
             for r in source['records'] if r['cnpj'] in wanted}
    missing=sorted(wanted-records.keys())
    active={c for c,r in records.items() if r['situacao_codigo']=='02' and r['uf']=='RS'}
    has_wine=lambda r:r['cnae_principal']=='1112700' or '1112700' in r['cnaes_secundarios']
    summary={'sipeagro_pj_rs_categoria_vinho':len(wanted),'localizados_receita':len(records),
        'nao_localizados_receita':len(missing),'duplicatas_identicas':0,
        'situacoes_receita':dict(Counter(r['situacao_codigo'] for r in records.values())),
        'ativos_rs':len(active),'ativos_rs_com_cnae_vinho':sum(has_wine(records[c]) for c in active),
        'ativos_rs_sem_cnae_vinho':sum(not has_wine(records[c]) for c in active),
        'ufs_receita':dict(Counter(r['uf'] for r in records.values())),
        'nota':'Auditoria legada do RS, atualizada com as dez partes de novembro de 2026. Não inclui PF; a base nacional completa está em artifacts/processed.'}
    result={'gerado_em_utc':datetime.now(timezone.utc).isoformat(),'resumo':summary,
        'por_cnpj':records,'cnpjs_nao_localizados':missing}
    (root/'artifacts/sipeagro/receita_categoria_vinho.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(summary,ensure_ascii=False,indent=2),flush=True)
    return result


if __name__ == '__main__':
    run()
