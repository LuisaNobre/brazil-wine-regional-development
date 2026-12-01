"""Baixa a estimativa municipal oficial e prepara somente população e códigos."""
from pathlib import Path
import argparse
import datetime as dt
import hashlib
import json
import re
import urllib.parse
import urllib.request
import openpyxl

ROOT=Path(__file__).resolve().parent


def run():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ano',type=int,default=2026)
    parser.add_argument('--refresh',action='store_true')
    args=parser.parse_args()
    folder=ROOT/'dados/IBGE/Estimativas_Populacao'/str(args.ano)
    folder.mkdir(parents=True,exist_ok=True)
    meta_path=folder/'metadados.json'
    if meta_path.exists() and not args.refresh:
        meta=json.loads(meta_path.read_text(encoding='utf-8'));original=folder/meta['arquivo_original']
        if hashlib.sha256(original.read_bytes()).hexdigest()!=meta['sha256']:
            raise ValueError('Arquivo local diverge do hash da fonte.')
    else:
        listing=f'https://ftp.ibge.gov.br/Estimativas_de_Populacao/Estimativas_{args.ano}/'
        with urllib.request.urlopen(listing,timeout=45) as response:
            listing_body=response.read()
            try:
                html=listing_body.decode('utf-8')
            except UnicodeDecodeError:
                html=listing_body.decode('latin-1')
        files=re.findall(r'href="([^"]+\.xlsx)"',html,re.I)
        preferred=sorted({s for s in files if re.fullmatch(f'POP{args.ano}_\\d{{8}}\\.xlsx',s,re.I)})
        if not preferred:
            raise ValueError('Não identificada planilha municipal revisada na listagem oficial.')
        url=urllib.parse.urljoin(listing,preferred[-1])
        with urllib.request.urlopen(url,timeout=60) as response:
            body=response.read()
        original=folder/preferred[-1];original.write_bytes(body)
        meta={'url':url,'ano':args.ano,'data_download_utc':dt.datetime.now(dt.timezone.utc).isoformat(),
              'arquivo_original':original.name,'sha256':hashlib.sha256(body).hexdigest()}
        meta_path.write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding='utf-8')
    workbook=openpyxl.load_workbook(original,read_only=True,data_only=True)
    records={}
    # Layout oficial: UF, COD. UF, COD. MUNIC, NOME, POPULAÇÃO ESTIMADA.
    for sheet in workbook:
        for row in sheet.values:
            if len(row)<5 or not isinstance(row[0],str) or not re.fullmatch('[A-Z]{2}',row[0].strip()):
                continue
            uf,municipal=row[1],row[2]
            try:
                code=f'{int(uf):02d}{int(municipal):05d}'
            except (ValueError,TypeError):
                continue
            value=row[4]
            if isinstance(value,str):
                # Notas de rodapé não compõem a contagem populacional.
                text=re.sub(r'\([^)]*\)','',value).replace('.','').replace(' ','').strip()
                if not text.isdigit():
                    raise ValueError('População não numérica: '+code+' '+str(value))
                value=int(text)
            if not isinstance(value,(int,float)) or value<=0 or int(value)!=value:
                raise ValueError('População inválida: '+code)
            if code in records:
                raise ValueError('Código repetido: '+code)
            records[code]=int(value)
    workbook.close()
    if len(records)<5500:
        raise ValueError('Leitura municipal incompleta: '+str(len(records)))
    out=ROOT/'artifacts/processed'/f'populacao_municipal_ibge_{args.ano}.json'
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps({'ano':args.ano,'fonte':'IBGE — Estimativas da População','url':meta['url'],'municipios':records},ensure_ascii=False,indent=2),encoding='utf-8')
    print('População IBGE',args.ano,':',len(records),'municípios; total',sum(records.values()))


if __name__=='__main__':
    run()
