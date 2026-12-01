"""Uma leitura das dez partes: todos os CNPJs-alvo OU CNAEs temáticos, sem situação/UF."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from .wine_establishments import csv_candidates, STATUS
from .receita_files import establishment_files
from .sipeagro import valid_cnpj

CNAES={'1112700','0132600'}

def run(root, wanted):
    files=establishment_files(root/'dados/receita_cnpj',require_complete=True)
    out=root/'artifacts/cnpj/nacional_partes';out.mkdir(parents=True,exist_ok=True)
    target_hash=hashlib.sha256('\n'.join(sorted(wanted)).encode()).hexdigest()
    basics={c[:8].encode() for c in wanted};records={};duplicates=0;conflicts=[];sources=[]
    for number,path in enumerate(files):
        signature={'bytes':path.stat().st_size,'mtime_ns':path.stat().st_mtime_ns,
            'targets':target_hash,'cnaes':sorted(CNAES),'schema':1}
        cache=out/f'parte_{number}.json'
        part=json.loads(cache.read_text(encoding='utf-8')) if cache.exists() else {}
        if part.get('signature')!=signature:
            stats={};hasher=hashlib.sha256();selected=[]
            print(f'Lendo parte {number}/9: {path.name} ({path.stat().st_size:,} bytes)...',flush=True)
            for row in csv_candidates(path,basics,[code.encode() for code in sorted(CNAES)],stats,hasher):
                if len(row)!=30:raise ValueError(f'Registro candidato fora do leiaute: {path.name}')
                cnpj=''.join(row[:3]);secondary=sorted({v.strip() for v in row[12].split(',') if v.strip()})
                if cnpj not in wanted and row[11] not in CNAES and not CNAES.intersection(secondary):continue
                selected.append({'cnpj':cnpj,'cnpj_valido':valid_cnpj(cnpj),'nome_fantasia':row[4] or None,
                    'matriz_filial':{'1':'Matriz','2':'Filial'}.get(row[3],row[3]),
                    'situacao_codigo':row[5],'situacao':STATUS.get(row[5],'Desconhecida'),
                    'data_situacao':row[6],'inicio_atividade':row[10],
                    'cnae_principal':row[11],'cnaes_secundarios':secondary,
                    'uf':row[19],'municipio_receita':row[20],
                    'cep':row[18] or None,'tipo_logradouro':row[13] or None,
                    'logradouro':row[14] or None,'numero':row[15] or None,
                    'complemento':row[16] or None,'bairro':row[17] or None})
            part={'signature':signature,'arquivo':path.name,'sha256':hasher.hexdigest(),
                'stats':stats,'records':selected}
            cache.write_text(json.dumps(part,ensure_ascii=False),encoding='utf-8')
        for r in part['records']:
            key=r['cnpj']
            if key in records:
                if records[key]!=r:conflicts.append({'cnpj':key,'arquivo':path.name})
                else:duplicates+=1
            else:records[key]=r
        sources.append({k:v for k,v in part.items() if k!='records'})
        print(f'Parte {number}: {part["stats"]["registros_lidos"]:,} registros examinados; {len(part["records"]):,} selecionados.',flush=True)
    if conflicts:raise ValueError(f'CNPJs conflitantes entre partes: {conflicts[:10]}')
    result={'schema':1,'referencia':'2026-11','gerado_em_utc':datetime.now(timezone.utc).isoformat(),
        'fontes':sources,'duplicatas_identicas_removidas':duplicates,'conflitos':conflicts,
        'records':sorted(records.values(),key=lambda r:r['cnpj'])}
    (root/'artifacts/cnpj/nacional_levantamento.json').write_text(json.dumps(result,ensure_ascii=False),encoding='utf-8')
    return result
