"""Vínculos territoriais auditáveis usando exclusivamente referências locais."""
from collections import defaultdict
import json
from ..ingestion.sipeagro import normalize

# Variantes documentadas; não há aproximação genérica por similaridade.
ALIASES={('MG','BRASOPOLIS'):'BRAZOPOLIS',('RS','TUIUTI'):'TUIUTY',
    ('MT','SANTOANTONIODOLEVERGER'):'SANTOANTONIODELEVERGER',
    ('PE','BELEMDESAOFRANCISCO'):'BELEMDOSAOFRANCISCO'}

class Territory:
    def __init__(self,root):
        folder=root/'artifacts/geography'
        municipalities=json.loads((folder/'municipios_ibge_br.json').read_text(encoding='utf-8'))
        districts=json.loads((folder/'distritos_ibge_br.json').read_text(encoding='utf-8'))
        self.cities=defaultdict(set);self.districts=defaultdict(set);self.names={};self.ufs={}
        for m in municipalities:
            area=m.get('microrregiao')
            uf=area['mesorregiao']['UF']['sigla'] if area else m['regiao-imediata']['regiao-intermediaria']['UF']['sigla']
            code=str(m['id']);self.names[code]=m['nome'];self.ufs[code]=uf
            self.cities[(uf,normalize(m['nome']))].add(code)
        for d in districts:
            code=str(d['municipio']['id'])
            if code in self.ufs:self.districts[(self.ufs[code],normalize(d['nome']))].add(code)

    def resolve(self,uf,name):
        if uf=='EX':return {'uf':uf,'nome_original':name,'codigo_ibge':None,'candidatos':[],'metodo':'exterior'}
        key=normalize(name);alias=(uf,key) in ALIASES
        key=ALIASES.get((uf,key),key)
        candidates=self.cities.get((uf,key),set())
        method='municipio_nome_uf'
        if not candidates:candidates=self.districts.get((uf,key),set());method='distrito_nome_uf'
        if alias:method+=':alias_documentado'
        codes=sorted(candidates)
        return {'uf':uf,'nome_original':name,'codigo_ibge':codes[0] if len(codes)==1 else None,
            'candidatos':codes,'metodo':method if len(codes)==1 else 'ambiguo' if codes else 'nao_relacionado'}


def reconcile(sipeagro_matches,receita_match=None):
    """Divergência confirmada ou ambiguidade preserva código final nulo."""
    codes=sorted({r['codigo_ibge'] for r in sipeagro_matches if r['codigo_ibge']})
    multiple=len(codes)>1
    ambiguous=multiple or any(r['metodo']=='ambiguo' for r in sipeagro_matches)
    unresolved=any(not r['codigo_ibge'] for r in sipeagro_matches)
    sip=codes[0] if len(codes)==1 and not unresolved else None
    rec=receita_match['codigo_ibge'] if receita_match else None
    uf_sip={r['uf'] for r in sipeagro_matches if r.get('uf')}
    uf_divergent=bool(receita_match and receita_match.get('uf') and uf_sip and uf_sip!={receita_match['uf']})
    divergent=uf_divergent or bool(sip and rec and sip!=rec)
    if divergent:return None,'divergente_entre_fontes',True,ambiguous
    if ambiguous:return None,'sipeagro_ambiguo_ou_multimunicipal',False,True
    if sip and rec:return sip,'concordante',False,False
    if sip:return sip,'somente_sipeagro_resolvido',False,False
    if rec:return rec,'somente_receita_resolvido',False,False
    return None,'sem_municipio_resolvido',False,False
