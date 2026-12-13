#!/usr/bin/env python3
"""Resuelve la testlib Android descargando POMs/jars con Python (stdlib).

Equivale a scripts/fetch_android_testlib.sh (mvn copy-dependencies) leyendo
el mismo scripts/android-testlib-pom.xml, para entornos donde Java/Maven no
tiene red directa pero Python/curl si (p. ej. VM con proxy autenticado o
sentinel que bloquea TCP de Java). Lo usa scripts/bootstrap_toolchain.sh
como fallback; el camino normal sigue siendo Maven.

Uso: python3 scripts/fetch_android_testlib.py <destino-jars> [raiz-repo]
"""

import os, re, sys, zipfile, io
import xml.etree.ElementTree as ET
import urllib.request, urllib.error
NS={'m':'http://maven.apache.org/POM/4.0.0'}
REPOS=['https://repo.maven.apache.org/maven2','https://maven.google.com']
DEST=sys.argv[1]
os.makedirs(DEST,exist_ok=True)
cache={}
def fetch(url):
    if url in cache: return cache[url]
    req=urllib.request.Request(url,headers={'User-Agent':'muse-lazarillo-verif'})
    try:
        with urllib.request.urlopen(req,timeout=60) as r: data=r.read()
    except Exception:
        data=None
    cache[url]=data; return data
def path(g,a,v,ext,classifier=None):
    fn=f"{a}-{v}"+(f"-{classifier}" if classifier else "")+f".{ext}"
    return f"{g.replace('.','/')}/{a}/{v}/{fn}",fn
def fetch_artifact(g,a,v,ext,classifier=None):
    p,fn=path(g,a,v,ext,classifier)
    for repo in REPOS:
        d=fetch(f"{repo}/{p}")
        if d: return d,fn
    return None,fn
def text(el,tag):
    e=el.find(f"m:{tag}",NS); return e.text.strip() if e is not None and e.text else None
class Pom:
    def __init__(self,g,a,v):
        data,_=fetch_artifact(g,a,v,'pom')
        if not data: raise SystemExit(f"POM no encontrado {g}:{a}:{v}")
        self.root=ET.fromstring(data); self.g,self.a,self.v=g,a,v
        self.props={}
        self.parent=None
        par=self.root.find('m:parent',NS)
        if par is not None:
            self.parent=Pom(text(par,'groupId'),text(par,'artifactId'),text(par,'version'))
            self.props.update(self.parent.props)
        props=self.root.find('m:properties',NS)
        if props is not None:
            for c in props: self.props[c.tag.split('}')[1]]=(c.text or '').strip()
        self.props.update({'project.groupId':g,'project.artifactId':a,'project.version':v,
                           'pom.groupId':g,'pom.artifactId':a,'pom.version':v})
        if self.parent: self.props['project.parent.version']=self.parent.v
    def subst(self,s):
        if s is None: return None
        for _ in range(10):
            m=re.search(r'\$\{([^}]+)\}',s)
            if not m: break
            s=s[:m.start()]+self.props.get(m.group(1),m.group(0))+s[m.end():]
            if '${' in s and self.props.get(m.group(1)) is None: break
        return s
    def managed(self):
        out={}
        if self.parent: out.update(self.parent.managed())
        dm=self.root.find('m:dependencyManagement/m:dependencies',NS)
        if dm is not None:
            for d in dm.findall('m:dependency',NS):
                g=self.subst(text(d,'groupId')); a=self.subst(text(d,'artifactId'))
                v=self.subst(text(d,'version')); scope=text(d,'scope'); typ=text(d,'type') or 'jar'
                if scope=='import' and typ=='pom':
                    out.update(Pom(g,a,v).managed())
                else:
                    out[(g,a)]=(v,typ,text(d,'classifier'))
        return out
    def deps(self):
        managed=self.managed(); out=[]
        deps=self.root.find('m:dependencies',NS)
        if deps is None: return out
        for d in deps.findall('m:dependency',NS):
            g=self.subst(text(d,'groupId')); a=self.subst(text(d,'artifactId'))
            v=self.subst(text(d,'version')); typ=text(d,'type') or 'jar'
            classifier=self.subst(text(d,'classifier'))
            if (g,a) in managed:
                mv,mtyp,mcl=managed[(g,a)]
                v=v or mv; 
                if typ=='jar' and mtyp: typ=mtyp
                classifier=classifier or mcl
            scope=text(d,'scope') or 'compile'
            optional=(text(d,'optional')=='true')
            excl=set()
            ex=d.find('m:exclusions',NS)
            if ex is not None:
                for e in ex.findall('m:exclusion',NS):
                    excl.add((self.subst(text(e,'groupId')),self.subst(text(e,'artifactId'))))
            out.append(dict(g=g,a=a,v=v,type=typ,classifier=classifier,scope=scope,optional=optional,excl=excl))
        return out

# raices desde el pom del repo
R=sys.argv[2]
root_pom=ET.parse(os.path.join(R,'scripts/android-testlib-pom.xml')).getroot()
props={}
for c in root_pom.find('m:properties',NS): props[c.tag.split('}')[1]]=c.text.strip()
def subst(s):
    return re.sub(r'\$\{([^}]+)\}',lambda m:props.get(m.group(1),m.group(0)),s or '')
roots=[]
for d in root_pom.find('m:dependencies',NS).findall('m:dependency',NS):
    excl=set()
    ex=d.find('m:exclusions',NS)
    if ex is not None:
        for e in ex.findall('m:exclusion',NS): excl.add((text(e,'groupId'),text(e,'artifactId')))
    roots.append(dict(g=text(d,'groupId'),a=text(d,'artifactId'),v=subst(text(d,'version')),
                      type=text(d,'type') or 'jar',classifier=None,scope='test',optional=False,excl=excl))
print("raices:",[(r['g'],r['a'],r['v'],r['type']) for r in roots])
resolved={}  # (g,a) -> dep (primera gana, como Maven nearest)
queue=list(roots)
# exclusiones acumuladas por nodo: simplificacion, se aplican al expandir hijos
excl_map={}
while queue:
    d=queue.pop(0); key=(d['g'],d['a'])
    if key in resolved: continue
    if not d['v'] or '${' in d['v']:
        print("SIN VERSION, salto",d); continue
    # Rango exacto de Maven "[1.1.0]" (androidx.concurrent): la version es
    # la de dentro; sin esto el artefacto se perdia (53 jars en vez de 54).
    m=re.fullmatch(r'\[([^,\]]+)\]', d['v'].strip())
    if m: d=dict(d, v=m.group(1))
    resolved[key]=d
    try: pom=Pom(d['g'],d['a'],d['v'])
    except SystemExit as e:
        print("AVISO",e); continue
    for child in pom.deps():
        if child['scope'] in ('test','provided','system','import'): continue
        if child['optional']: continue
        if (child['g'],child['a']) in d['excl']: continue
        # heredar exclusiones del padre
        child=dict(child); child['excl']=child['excl']|d['excl']
        if (child['g'],child['a']) not in resolved: queue.append(child)
print(f"resueltos {len(resolved)} artefactos")
fails=[]
for (g,a),d in sorted(resolved.items()):
    ext='aar' if d['type']=='aar' else 'jar'
    data,fn=fetch_artifact(g,a,d['v'],ext,d['classifier'])
    if not data:
        # algunos son pom-only / bundle
        print("NO DESCARGADO",g,a,d['v'],ext); fails.append((g,a)); continue
    if ext=='aar':
        z=zipfile.ZipFile(io.BytesIO(data))
        if 'classes.jar' in z.namelist():
            open(os.path.join(DEST,fn[:-4]+'-classes.jar'),'wb').write(z.read('classes.jar'))
            print("aar->jar",fn)
        else: print("aar sin classes.jar",fn)
    else:
        open(os.path.join(DEST,fn),'wb').write(data); print("jar",fn)
print("fallos:",fails)
print("jars en destino:",len([f for f in os.listdir(DEST) if f.endswith('.jar')]))
