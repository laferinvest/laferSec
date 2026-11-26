"""Consulta localização e telefones cadastrais dos cedentes industriais restantes."""
import concurrent.futures, json, re, threading, time, urllib.request
from pathlib import Path
from datetime import datetime, timezone
ROOT=Path(__file__).resolve().parent/'data'
base={x['cnpj'] for x in json.loads((ROOT/'exports'/'industrias_cvm_set_out.json').read_text(encoding='utf8'))}
old={x['cnpj'] for x in json.loads((ROOT/'telefones_industrias'/'cadastros.json').read_text(encoding='utf8'))}
ids=sorted(base-old)
assert len(ids)==310, (len(ids),len(base),len(old))
cache=ROOT/'cnae_cnpj'; lock=threading.Lock(); next_at=0.0
def lookup(cnpj):
 global next_at
 with lock:
  delay=max(0,next_at-time.monotonic()); next_at=max(next_at,time.monotonic())+.13
 if delay: time.sleep(delay)
 req=urllib.request.Request('https://api.opencnpj.org/'+cnpj,headers={'User-Agent':'Mozilla/5.0 RadarCedentes'})
 for attempt in range(3):
  try:
   with urllib.request.urlopen(req,timeout=30) as res: d=json.loads(res.read())
   if re.sub(r'\D','',str(d.get('cnpj','')))!=cnpj: raise ValueError('cnpj divergente')
   phones=[]
   for t in d.get('telefones',[]) or []:
    digits=re.sub(r'\D','',str(t.get('ddd',''))+str(t.get('numero','')))
    if digits and not t.get('is_fax') and digits not in phones: phones.append(digits)
   return {'cnpj':cnpj,'razao_social':d.get('razao_social'),'cidade':d.get('municipio'),'uf':d.get('uf'),'telefone_cadastro':phones,'cnae_principal':d.get('cnae_principal'),'url':'https://api.opencnpj.org/'+cnpj,'consultado_em':datetime.now(timezone.utc).isoformat()}
  except Exception as e:
   if attempt==2:return {'cnpj':cnpj,'erro':str(e)}
   time.sleep(attempt+1)
with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool: rows=list(pool.map(lookup,ids))
(ROOT/'exports'/'localizacao_telefone_restantes.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf8')
mgsp=[r for r in rows if r.get('uf') in ('MG','SP')]
print(json.dumps({'consultados':len(rows),'mg_sp':len(mgsp),'outros_estados':len(rows)-len(mgsp),'erros':sum(bool(r.get('erro')) for r in rows)},ensure_ascii=False))
