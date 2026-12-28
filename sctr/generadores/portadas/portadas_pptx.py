# Uso: python3 portadas_pptx.py carpeta_salida presentacion.pptx [...]
# Pone en cada SCTR_Tnn_*.pptx una portada a juego con las de los .docx. Solo cambia el diseño "PORTADA" y la
# primera diapositiva; los gráficos son los de portadas.py (formas nativas). Se puede repetir sobre el resultado.
import importlib.util, os, re, sys, zipfile
from xml.sax.saxutils import escape
here = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("portadas", os.path.join(here, "portadas.py"))
P = importlib.util.module_from_spec(spec); spec.loader.exec_module(P)
E, D, DK, MD, BAND, LT, GR, LN = P.E, P.D, P.DK, P.MD, P.BAND, P.LT, P.GR, P.LN
TEMA = {"FFFFFF": "bg1", DK: "tx2", MD: "accent4", BAND: "accent6", LT: "bg2", "9DC3E6": "accent2"}   # colores del tema

def t8_mutex():      # propiedad del mutex entre dos threads
    d = D(); x0 = 24
    for x in (52, 84, 116): d.poly([(x,2),(x,38)], line=LN, lw=1, dash="dash")
    for n, y in ((1,3),(2,19)): d.text(0, y+5, 22, f"Thread {n}", DK, 10.5, 1, "left")
    d.box(x0, 3, 28, 10, BAND, r=.8); d.box(52, 3, 32, 10, DK, t="Sección crítica", r=.8); d.box(84, 3, 64, 10, BAND, r=.8)
    d.box(x0, 19, 38, 10, BAND, r=.8); d.box(62, 19, 22, 10, "FFFFFF", MD, "bloqueado", GR, 9, 0, r=.8, dash="dash")
    d.box(84, 19, 32, 10, MD, t="Sección crítica", r=.8); d.box(116, 19, 32, 10, BAND, r=.8)
    d.text(0, 43, 22, "Mutex", DK, 10.5, 1, "left")
    d.box(x0, 38, 28, 10, "FFFFFF", LN, "libre", GR, 10, 0, r=.8); d.box(52, 38, 32, 10, DK, t="de Thread 1", r=.8)
    d.box(84, 38, 32, 10, MD, t="de Thread 2", r=.8); d.box(116, 38, 32, 10, "FFFFFF", LN, "libre", GR, 10, 0, r=.8)
    return d.out()
def t8_semaforo():      # semáforo contador: dos recursos y tres threads
    d = D(); x0 = 26; a, b, c, e, f = 42, 60, 90, 108, 130
    for x in (a, b, c, e, f): d.poly([(x,1),(x,48)], line=LN, lw=1, dash="dash")
    for n, y, p, q, col in ((1,1,a,c,DK), (2,11.5,b,e,MD), (3,22,c,f,DK)):
        d.text(0, y+4, 24, f"Thread {n}", DK, 10.5, 1, "left")
        d.box(x0, y, (72 if n == 3 else p)-x0, 8, BAND, r=.8)
        if n == 3: d.box(72, y, c-72, 8, "FFFFFF", MD, "espera", GR, 9, 0, r=.8, dash="dash")
        d.box(p, y, q-p, 8, col, t="usa un recurso", sz=10, r=.8); d.box(q, y, 148-q, 8, BAND, r=.8)
    d.text(0, 41, 20, "Semáforo", DK, 10.5, 1, "left")
    L = {2: 34.5, 1: 41, 0: 47.5}
    for v, y in L.items(): d.text(20.5, y, 4, str(v), GR, 9.5)
    p = [(x0,L[2])]
    for x, v in ((a,1), (b,0), (e,1), (f,2)): p += [(x,p[-1][1]), (x,L[v])]
    d.poly(p+[(148,L[2])], line=MD, lw=2.5)
    return d.out()

FIGS = {n: (t[2], t[3]) for n, t in enumerate(P.TEMAS, 1)}
FIG8 = {"Mutex": (t8_mutex, "Exclusión mutua: el mutex pasa de un thread a otro"),
        "Semaforos": (t8_semaforo, "Semáforo contador con dos recursos y tres threads")}

def color(h): return f'<a:schemeClr val="{TEMA[h]}"/>' if h in TEMA else f'<a:srgbClr val="{h}"/>'
def tema(x): return re.sub(r'<a:srgbClr val="([0-9A-F]{6})"/>', lambda m: color(m.group(1)), x)
def rpr(sz, c, b=0, i=0, mono=0, sp=0, tag="a:rPr"):
    f = '<a:latin typeface="Courier New"/><a:cs typeface="Courier New"/>' if mono else ""
    return f'<{tag} lang="es-ES" sz="{round(sz*100)}" b="{b}" i="{i}"{f" spc={chr(34)}{sp}{chr(34)}" if sp else ""}><a:solidFill>{color(c)}</a:solidFill>{f}</{tag}>'
def r(t, *a, **k): return f'<a:r>{rpr(*a, **k)}<a:t>{escape(t)}</a:t></a:r>'
def forma(i, name, sppr, paras="", anc="ctr", tb=0, ph="", lst="<a:lstStyle/>", descr=""):
    body = f'<p:txBody><a:bodyPr wrap="square" lIns="0" tIns="0" rIns="0" bIns="0" rtlCol="0" anchor="{anc}"><a:noAutofit/></a:bodyPr>{lst}{paras or "<a:p><a:endParaRPr lang=" + chr(34) + "es-ES" + chr(34) + "/></a:p>"}</p:txBody>'
    return f'<p:sp><p:nvSpPr><p:cNvPr id="{i}" name="{escape(name)}"/><p:cNvSpPr{" txBox=" + chr(34) + "1" + chr(34) if tb else ""}/><p:nvPr>{ph}</p:nvPr></p:nvSpPr>{sppr}{body}</p:sp>'
def rect(x, y, w, h, fill=None):
    f = f'<a:solidFill>{color(fill)}</a:solidFill>' if fill else "<a:noFill/>"
    return f'<p:spPr><a:xfrm><a:off x="{E(x)}" y="{E(y)}"/><a:ext cx="{E(w)}" cy="{E(h)}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom>{f}<a:ln><a:noFill/></a:ln></p:spPr>'
def corchete(i, name, x, y, w, h, t, c, izq):
    q = [(0,0),(w,0),(w,t),(t,t),(t,h-t),(w,h-t),(w,h),(0,h)]
    g = P.geom(x, y, w, h, [(q if izq else [(w-a, b) for a, b in q], True)], fill=c)
    return forma(i, name, tema(g.replace("wps:spPr", "p:spPr")))

def figura(items, x, y, w, h, alt, esc=1.0):
    """Pasa las formas de Word (wps) a formas de PowerPoint dentro de un grupo de w x h mm"""
    out = []
    for n, m in enumerate(re.finditer(r'<wps:wsp><wps:cNvPr id="\d+" name="([^"]*)"/>.*?(<wps:spPr>.*?</wps:spPr>)(.*?)</wps:wsp>', items, re.S), 11):
        name, sp, rest = m.groups(); paras = ""
        if "<w:t>" in rest:
            t = re.search(r"<w:t>(.*?)</w:t>", rest).group(1); al = {"left": "l", "right": "r", "center": "ctr"}[re.search(r'<w:jc w:val="(\w+)"', rest).group(1)]
            sz = int(re.search(r'<w:sz w:val="(\d+)"', rest).group(1))/2*esc
            paras = f'<a:p><a:pPr algn="{al}"/>{r(t, sz, re.search(r"<w:color w:val=.(\w+)", rest).group(1), int("<w:b/>" in rest), mono="Consolas" in rest)}</a:p>'
            sp = sp.replace("<a:prstGeom", "<a:prstGeom", 1)
        out.append(forma(n, name, tema(sp.replace("wps:spPr", "p:spPr")), paras))
    assert len(out) == items.count("<wps:wsp>")
    return (f'<p:grpSp><p:nvGrpSpPr><p:cNvPr id="10" name="Gráfico de portada" descr="{escape(alt)}"/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="{E(x)}" y="{E(y)}"/>'
            f'<a:ext cx="{E(w)}" cy="{E(h)}"/><a:chOff x="0" y="0"/><a:chExt cx="{E(150)}" cy="{E(50)}"/></a:xfrm></p:grpSpPr>{"".join(out)}</p:grpSp>')

TREE = '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
def par(x, al="l"): return f'<a:p><a:pPr algn="{al}"/>{x}</a:p>'
def lst(sz, c, b=0, i=0): return f'<a:lstStyle><a:lvl1pPr marL="0" indent="0" algn="l"><a:spcBef><a:spcPts val="0"/></a:spcBef><a:buNone/>{rpr(sz, c, b, i, tag="a:defRPr")}</a:lvl1pPr></a:lstStyle>'
PH = {"t": '<p:ph type="title" idx="108" hasCustomPrompt="1"/>', "b": '<p:ph type="body" idx="109" hasCustomPrompt="1"/>'}
X0, XF = 26, 236.5
FORMAS = (
 forma(2, "Banda del título", rect(8, 25, 216, 38, BAND)) +
 corchete(3, "Corchete izquierdo", 17.5, 20, 7, 48, 1.7, DK, True) + corchete(4, "Corchete derecho", 229.5, 13, 7, 48, 1.7, MD, False) +
 forma(5, "Asignatura", rect(X0, 6.5, 190, 11), par(r("SISTEMAS DE CONTROL EN TIEMPO REAL", 14, MD, 1, sp=100)) + par(r("4.º curso · Grado en Ingeniería Electrónica y Automática", 12, GR)), tb=1) +
 forma(6, "Título", rect(X0, 25, 192, 38), par(r("Título del tema", 28, DK, 1)), ph=PH["t"], lst=lst(28, DK, 1)) +
 forma(7, "Subtítulo", rect(X0, 73, 48, 50), par(r("Contenido del tema", 14, GR, 0, 1)), ph=PH["b"], lst=lst(14, GR, 0, 1)) +
 forma(8, "Autor", rect(X0, 128.5, 145, 10), par(r("Rafael Puerto", 11, "262626", 1) + r(" (r.puerto@umh.es)", 11, GR)) + par(r("Dpto. de Ingeniería de Sistemas y Automática · Universidad Miguel Hernández", 10, GR)), anc="t", tb=1) +
 forma(9, "Leyenda", rect(XF-78, 133, 78, 5), par(r("Contenido generado con IA · Revisado por el autor", 8, GR, 0, 1), "r"), tb=1))

def convierte(f, outdir):
    n = int(re.search(r"SCTR_T(\d\d)", f).group(1))
    fig, alt = FIG8["Mutex" if "Mutex" in f else "Semaforos"] if n == 8 else FIGS[n]
    zi = zipfile.ZipFile(f); s = zi.read("ppt/slides/slide1.xml").decode()
    rel = zi.read("ppt/slides/_rels/slide1.xml.rels").decode()
    lay = "ppt/slideLayouts/" + re.search(r"slideLayouts/(slideLayout\d+\.xml)", rel).group(1)
    l = zi.read(lay).decode(); assert 'name="PORTADA"' in l
    tx = [["".join(re.findall(r"<a:t>(.*?)</a:t>", p)) for p in re.findall(r"<a:p>.*?</a:p>", b, re.S)] for b in re.findall(r"<p:txBody>.*?</p:txBody>", s, re.S)][:2]
    lin = [t for t in tx[0] if t]; sub = " ".join(tx[1])
    m = re.match(r"Tema (\d+)(?:\. (.*))?$", lin[0]); assert int(m.group(1)) == n
    lin = [t for t in [m.group(2), *lin[1:]] if t]
    if n in (4, 9): lin = [" ".join(lin)]      # títulos cortos, en una sola línea
    P._id[0] = 100
    ps = f'<a:p>{rpr_run(f"Tema {n}", 18)}</a:p>' + "".join(f'<a:p><a:r><a:rPr lang="es-ES"/><a:t>{t}</a:t></a:r></a:p>' for t in lin)
    tree = (TREE + forma(2, "Título", "<p:spPr/>", ps, ph=PH["t"].replace(' hasCustomPrompt="1"', "")) +
            forma(3, "Subtítulo", "<p:spPr/>", f'<a:p><a:r><a:rPr lang="es-ES"/><a:t>{sub}</a:t></a:r></a:p>', ph=PH["b"].replace(' hasCustomPrompt="1"', "")) +
            figura(fig().replace("Código · Datos · Ficheros", "Código y datos"), 80.5, 71, 156, 52, alt))
    sus = lambda x, t: re.sub(r"<p:spTree>.*</p:spTree>", lambda _: f"<p:spTree>{t}</p:spTree>", x, flags=re.S)
    new = {"ppt/slides/slide1.xml": sus(s, tree), lay: sus(l, TREE + FORMAS)}
    with zipfile.ZipFile(os.path.join(outdir, os.path.basename(f)), "w", zipfile.ZIP_DEFLATED) as zo:
        for it in zi.infolist():
            if not it.filename.endswith("/"): zo.writestr(it.filename, new.get(it.filename) or zi.read(it.filename))
def rpr_run(t, sz): return f'<a:r><a:rPr lang="es-ES" sz="{sz*100}" b="0"/><a:t>{t}</a:t></a:r>'

if __name__ == "__main__":
    for f in sys.argv[2:]: convierte(f, sys.argv[1])
