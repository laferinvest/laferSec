"""Classifica CNPJs do radar CVM pelo CNAE cadastral (10-33 = indústria)."""
import concurrent.futures, json, re, threading, time, urllib.request, hashlib
from pathlib import Path
from datetime import datetime, timezone

ROOT=Path(__file__).resolve().parent/'data'
OUT=ROOT/'exports'/'cnae_set_out.json'
REG={x['cnpj']:x['razao_social'] for x in json.loads((ROOT/'exports'/'empresas_cedentes.json').read_text(encoding='utf-8'))}
DB=ROOT/'radar.sqlite3'
import sqlite3
con=sqlite3.connect(DB)
IDS=[r[0] for r in con.execute("select distinct cnpj from evidencias where competencia in ('202609','202610') and vigente_na_fonte=1 order by cnpj") if r[0] in REG]
con.close()
CACHE=ROOT/'cnae_cnpj'; CACHE.mkdir(exist_ok=True)
lock=threading.Lock(); next_at=0.0

def one(cnpj):
 global next_at
 path=CACHE/(cnpj+'.json')
 if path.exists():
  try:
   d=json.loads(path.read_text(encoding='utf8'))
   if d.get('cnpj')==cnpj and ('cnae_principal' in d or 'erro' in d): return d
  except Exception: pass
 with lock:
  delay=max(0,next_at-time.monotonic()); next_at=max(next_at,time.monotonic())+.13
 if delay: time.sleep(delay)
 req=urllib.request.Request('https://api.opencnpj.org/'+cnpj,headers={'User-Agent':'Mozilla/5.0 RadarCedentes'} )
 try:
  with urllib.request.urlopen(req,timeout=30) as r: raw=r.read()
  p=json.loads(raw)
  if re.sub(r'\D','',p.get('cnpj',''))!=cnpj: raise ValueError('cnpj divergente')
  result={'cnpj':cnpj,'razao_social':p.get('razao_social'),'cnae_principal':str(p.get('cnae_principal') or ''),'cnaes_secundarios':p.get('cnaes_secundarios') or [],'url':'https://api.opencnpj.org/'+cnpj,'data_consulta':datetime.now(timezone.utc).isoformat(),'sha256':hashlib.sha256(raw).hexdigest()}
 except Exception as e: result={'cnpj':cnpj,'erro':str(e)}
 path.write_text(json.dumps(result,ensure_ascii=False),encoding='utf8')
 return result

rows=[]
with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
 for i,x in enumerate(pool.map(one,IDS),1):
  rows.append(x)
  if i%250==0: print(f'{i}/{len(IDS)}',flush=True)
OUT.write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf8')
industries=[]; failures=[]
for r in rows:
 if r.get('erro') or not r.get('cnae_principal'): failures.append(r); continue
 code=re.sub(r'\D','',r['cnae_principal'])
 principal=int(code[:2]) if len(code)>=2 else -1
 industrial=10<=principal<=33
 cooperative=re.search(r'\bCOOPERATIV[AOE]',r.get('razao_social') or '',re.I)
 if industrial and not cooperative: industries.append({**r,'cnae_industrial':code,'criterio':'CNAE principal de indústria de transformação (divisões 10 a 33); cooperativas excluídas'})
print(json.dumps({'consultados':len(rows),'industrias':len(industries),'falhas':len(failures),'industrias_cnpjs':len({x['cnpj'] for x in industries})},ensure_ascii=False))
ROOT.joinpath('exports','industrias_cvm_set_out.json').write_text(json.dumps(industries,ensure_ascii=False,indent=2),encoding='utf8')
