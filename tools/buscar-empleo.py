#!/usr/bin/env python3
"""Busca vacantes junior remotas en Get on Board y Remote OK.
Uso: python3 -I buscar.py [dias]   (por defecto 2)
Imprime JSON con las coincidencias para que Claude las redacte."""
import json, re, sys, time, urllib.request, urllib.parse

DIAS = int(sys.argv[1]) if len(sys.argv) > 1 else 2
CORTE = time.time() - DIAS * 86400

# Nivel en Get on Board: 1=sin experiencia, 2=junior, 3=semi-senior(descartado)
GOB_NIVELES = {1: "sin experiencia", 2: "junior", 3: "semi-senior (estirado)"}
GOB_QUERIES = ["backend", "full stack", "php", "laravel", "python", "django",
               "sql", "api", "analista funcional", "business analyst", "sap"]

# Palabras que descalifican por nivel
VETO_NIVEL = ("senior", "sr.", "staff", "lead", "principal", "architect",
              "manager", "head of", "ssr", "semi senior", "semi-senior")
# Palabras que descalifican por ubicacion
VETO_LUGAR = ("us only", "usa only", "united states only", "must be located in the us",
              "us citizen", "green card", "eu only", "europe only", "uk only",
              "canada only", "us-based", "authorized to work in the us",
              "remote usa", "us remote", "united states", "work authorization in the u")
# Lo que SI sabe hacer
STACK = ("php", "laravel", "python", "django", "sql", "mysql", "postgres",
         "sql server", "vue", "react", "go", "golang", "docker", "git",
         "jenkins", "api", "rest", "sap", "erp")
# Lo que NO sabe (no venderlo como encaje)
NO_STACK = ("java", "spring", "c#", ".net", "dotnet", "angular", "nestjs",
            "typescript", "kotlin", "swift", "ruby", "rails", "scala", "elixir")

def fetch(url, ua="job-search-client"):
    req = urllib.request.Request(url, headers={"User-Agent": ua})
    with urllib.request.urlopen(req, timeout=45) as r:
        return json.load(r)

def _hay(palabra, blob):
    """Coincidencia por palabra completa: evita que 'go' case con 'Chicago'."""
    return re.search(r"(?<![a-z0-9])" + re.escape(palabra) + r"(?![a-z0-9])", blob) is not None

def analizar(titulo, texto, tags):
    blob = re.sub(r"<[^>]+>", " ", f"{titulo} {texto} {' '.join(tags)}").lower()
    tiene = sorted({s for s in STACK if _hay(s, blob)})
    falta = sorted({s for s in NO_STACK if _hay(s, blob)})
    return tiene, falta

res = []

# --- Get on Board ---
for q in GOB_QUERIES:
    try:
        d = fetch("https://www.getonbrd.com/api/v0/search/jobs?per_page=50&query="
                  + urllib.parse.quote(q))
    except Exception as e:
        print(f"// aviso: fallo Get on Board '{q}': {e}", file=sys.stderr); continue
    for j in d.get("data", []):
        a = j["attributes"]
        if not a.get("remote"):
            continue
        sen = a.get("seniority")
        sen = sen.get("data", {}).get("id") if isinstance(sen, dict) else sen
        if sen not in GOB_NIVELES:
            continue
        pub = a.get("published_at") or 0
        if pub < CORTE:
            continue
        t = a.get("title", "")
        if any(v in t.lower() for v in VETO_NIVEL):
            continue
        txt = f"{a.get('description','')} {a.get('desirable','')} {a.get('functions','')}"
        tiene, falta = analizar(t, txt, a.get("tags") or [])
        res.append({
            "fuente": "Get on Board", "cargo": t,
            "nivel": GOB_NIVELES[sen],
            "salario": (f"{a['min_salary']}-{a['max_salary']} USD/mes"
                        if a.get("min_salary") else None),
            "publicada": time.strftime("%Y-%m-%d", time.gmtime(pub)),
            "zona": a.get("remote_zone"),
            "enlace": f"https://www.getonbrd.com/jobs/{j['id']}",
            "coincide": tiene, "no_tengo": falta,
        })

# --- Remote OK ---
try:
    for j in fetch("https://remoteok.com/api")[1:]:
        pub = int(j.get("epoch") or 0)
        if pub < CORTE:
            continue
        pos = j.get("position", "")
        blob = f"{pos} {j.get('description','')} {j.get('location','')}".lower()
        if any(v in pos.lower() for v in VETO_NIVEL):
            continue
        if any(v in blob for v in VETO_LUGAR):
            continue
        tags = [str(t).lower() for t in (j.get("tags") or [])]
        tiene, falta = analizar(pos, j.get("description", ""), tags)
        if not tiene:
            continue
        jr = any(k in blob for k in ("junior", "entry level", "entry-level",
                                     "graduate", "0-2 years", "1-2 years"))
        if not jr:
            continue
        sal = (f"{j['salary_min']}-{j['salary_max']} USD/año"
               if j.get("salary_min") else None)
        res.append({
            "fuente": "Remote OK", "cargo": pos,
            "empresa": j.get("company"), "nivel": "junior",
            "salario": sal,
            "publicada": time.strftime("%Y-%m-%d", time.gmtime(pub)),
            "zona": j.get("location"),
            "enlace": j.get("url") or j.get("apply_url"),
            "coincide": tiene, "no_tengo": falta,
        })
except Exception as e:
    print(f"// aviso: fallo Remote OK: {e}", file=sys.stderr)

# Descarta lo que no es un puesto tecnico de desarrollo
NUCLEO = {"php","laravel","python","django","sql","mysql","postgres",
          "sql server","vue","react","go","golang","docker","api","rest","sap","erp"}
res = [r for r in res if len(set(r["coincide"]) & NUCLEO) >= 1]

# Quita repetidos: la misma vacante aparece en varias busquedas
_vistos, _unicos = set(), []
for r in res:
    clave = (r["cargo"].strip().lower(), (r.get("salario") or ""), r["publicada"])
    if r["enlace"] in _vistos or clave in _vistos:
        continue
    _vistos.add(r["enlace"]); _vistos.add(clave); _unicos.append(r)
res = _unicos

res.sort(key=lambda r: (len(r["coincide"]) - len(r["no_tengo"]), r["publicada"]),
         reverse=True)
print(json.dumps(res[:10], ensure_ascii=False, indent=1))
