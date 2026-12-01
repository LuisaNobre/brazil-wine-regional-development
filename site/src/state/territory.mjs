export const stateCodes=['AC','AL','AP','AM','BA','CE','DF','ES','GO','MA','MT','MS','MG','PA','PB','PR','PE','PI','RJ','RN','RS','RO','RR','SC','SP','SE','TO'];
export function parseTerritory(params){const values=[...new Set(params.getAll('uf').flatMap(v=>v.split(',')).map(v=>v.toUpperCase()))];return values.includes('*')?['*']:values.filter(v=>stateCodes.includes(v)).length?values.filter(v=>stateCodes.includes(v)):['RS'];}
export function inTerritory(record,ufs){return !ufs||ufs.includes('*')||ufs.includes(record.uf)||(record.ufs||[]).some(uf=>ufs.includes(uf));}
export function territoryQuery(query,ufs){for(const uf of ufs||['RS'])query.append('uf',uf);return query;}
export function territoryLabel(ufs){return ufs.includes('*')?'Brasil inteiro':ufs.join(', ');}
