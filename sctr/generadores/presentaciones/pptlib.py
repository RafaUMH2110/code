"""Añade diapositivas a las presentaciones de SCTR con el estilo de la plantilla.

Cada diapositiva se describe con bloques (P, UL, CODE, TAB, CARDS, FIG, BAND, COLS)
y el módulo elige el tamaño de letra mayor con el que cabe todo.
"""
import copy, os, re
from functools import lru_cache
from PIL import Image, ImageFont
from lxml import etree
from pptx import Presentation
from pptx.util import Inches, Emu
from pptx.oxml.ns import qn

A = "http://schemas.openxmlformats.org/drawingml/2006/main"
NS = f'xmlns:a="{A}" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
AQUI = os.path.dirname(os.path.abspath(__file__))
FIGS = os.environ.get("FIGS", os.path.join(AQUI, "figs"))
X0, Y0, W, H = 0.6, 1.12, 8.8, 3.98           # área de contenido (pulgadas)
DK, MD, LT, LT2, OR, GN, TX = "1F4E79", "2E75B6", "DEEBF7", "BDD7EE", "C55A11", "548235", "1A1A1A"
FD = "/usr/share/fonts/truetype/liberation/"


@lru_cache(None)
def _f(mono, b):
    n = "LiberationMono" if mono else "LiberationSans"
    return ImageFont.truetype(f"{FD}{n}-{'Bold' if b else 'Regular'}.ttf", 200)


def ancho(t, sz, mono=False, b=False):
    return _f(mono, b).getlength(t) / 200 * sz / 72


def esc(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def rich(t, b=False):
    """'**negrita**', '`código`' y '~cursiva~' -> [(texto, negrita, mono, cursiva)]"""
    r = []
    t = re.sub(r"(?<=[\w)₀]) ([<>=≤≥]) (?=[\w(−-])", "\u00a0\\1\u00a0", t) if "`" not in t else t
    for m in re.finditer(r"\*\*(.+?)\*\*|`(.+?)`|~(.+?)~|([^*`~]+|[*`~])", t):
        if m[1]: r += [(x, True, m_, i) for x, _, m_, i in rich(m[1])]
        elif m[2]: r.append((m[2], True, True, False))
        elif m[3]: r.append((m[3], b, False, True))
        else: r.append((m[4], b, False, False))
    return r


def lineas(t, w, sz, b=False):
    n = 0
    for par in t.split("\n"):
        x, n = 0, n + 1
        toks = [(k, bb, mm) for tx, bb, mm, _ in rich(par, b) for k in re.findall(r"[^ \t]+|[ \t]+", tx)]
        # se unen los trozos sin espacio entre ellos
        pal = []
        for k, bb, mm in toks:
            a = ancho(k, sz, mm, bb)
            if not k.strip(" \t"): pal.append([a, True])
            elif pal and not pal[-1][1]: pal[-1][0] += a
            else: pal.append([a, False])
        for a, esp in pal:
            if not esp and x + a > w and x > 0: n += 1; x = 0
            x += a
            while x > w and not esp and a > w: n += 1; x -= w
    return n


def rpr(sz, col, b=False, mono=False, i=False):
    f = ''.join(f'<a:{k} typeface="Courier New" pitchFamily="34" charset="0"/>' for k in ("latin", "ea", "cs")) if mono else ""
    return (f'<a:rPr lang="es-ES" sz="{round(sz * 100)}"{" b=\"1\"" if b else ""}{" i=\"1\"" if i else ""} dirty="0">'
            f'<a:solidFill><a:srgbClr val="{col}"/></a:solidFill>{f}</a:rPr>')


def runs(t, sz, col=TX, b=False, ccode=GN):
    return "".join(f'<a:r>{rpr(sz, ccode if m else col, bb, m, i)}<a:t>{esc(x)}</a:t></a:r>' for x, bb, m, i in rich(t, b))


def parr(t, sz, col=TX, b=False, algn="l", bullet=None, aft=0, ccode=GN, ind=0.2):
    if bullet:
        mar = round(ind * 914400)
        bu = f'<a:buFont typeface="+mj-lt"/><a:buAutoNum type="arabicPeriod"/>' if bullet == "n" else f'<a:buChar char="{bullet}"/>'
    else: mar, bu = 0, "<a:buNone/>"
    return (f'<a:p><a:pPr algn="{algn}" marL="{mar}" indent="{-mar}"><a:spcAft><a:spcPts val="{round(aft * 100)}"/></a:spcAft>{bu}</a:pPr>'
            f'{runs(t, sz, col, b, ccode)}</a:p>')


KW = "int|void|static|if|for|return|while|const|else|long|char|struct|case|sizeof|do|break|switch|typedef|union|double|unsigned|continue|extern|goto|default|sem|procedure|monitor|condition|dato"
RX = re.compile(r'(/\*.*?\*/|#.*$|//.*$)|("(?:\\.|[^"\\])*")|(^\s*#\w+)|\b(' + KW + r')\b|\b((?:pthread|sem|clock|timer|sched|mq|shm|PTHREAD|SCHED|CLOCK|TIMER|SA|MCL)_\w+|SIG[A-Z_]\w+|sig(?:action|set|empty|add|proc|susp|wait|queue|val|info|event)\w*)', re.M)


def colorea(l, consola=False):
    """Trocea una línea de C en (texto, color, negrita, cursiva)."""
    if consola: return [(l, TX, False, False)]
    m = re.match(r"(\s*)(#(?:include|define))\b(.*)$", l)
    if m: return [(m[1], TX, 0, 0), (m[2], "7030A0", 0, 0)] + colorea(m[3])
    r, p = [], 0
    for m in RX.finditer(l):
        if m.start() > p: r.append((l[p:m.start()], TX, 0, 0))
        c = (GN, 0, 1) if m[1] else ("A31515", 0, 0) if m[2] else ("7030A0", 0, 0) if m[3] else ("0000CC", 0, 0) if m[4] else (DK, 1, 0)
        r.append((m[0], *c)); p = m.end()
    if p < len(l): r.append((l[p:], TX, 0, 0))
    return r


# ---------------------------------------------------------------- bloques
LH = 1.17                                     # interlineado de Arial


class P:
    base = 14
    def __init__(s, t, sz=14, col=TX, b=False, algn="l"): s.t, s.sz, s.col, s.b, s.algn = t, sz, col, b, algn
    def alto(s, w, k): return lineas(s.t, w * .985, s.sz * k, s.b) * s.sz * k * LH / 72
    def pinta(s, d, x, y, w, h, k): d.caja(x, y, w, h, "".join(parr(t, s.sz * k, s.col, s.b, s.algn) for t in s.t.split("\n")), "Texto")


class UL:
    def __init__(s, it, sz=14, num=False, aft=5): s.it, s.sz, s.num, s.aft = it, sz, num, aft
    def alto(s, w, k):
        return sum(lineas(t, (w - (.28 if s.num else .2)) * .985, s.sz * k) * s.sz * k * LH + s.aft * k for t in s.it) / 72
    def pinta(s, d, x, y, w, h, k):
        d.caja(x, y, w, h, "".join(parr(t, s.sz * k, bullet="n" if s.num else "▪", aft=s.aft * k, ind=.28 if s.num else .2) for t in s.it), "Lista")


class CODE:
    def __init__(s, t, sz=12, consola=False, tit=None): s.l, s.sz, s.consola, s.tit = t.strip("\n").split("\n"), sz, consola, tit
    def tam(s, w, k):
        m = max(len(l) for l in s.l)
        return min(s.sz * k, (w - .27) * 72 / (m * .6003))
    def alto(s, w, k): return len(s.l) * s.tam(w, k) * 1.185 / 72 + .2 + (.24 if s.tit else 0)
    def pinta(s, d, x, y, w, h, k):
        if s.tit: d.caja(x, y, w, .22, parr(s.tit, 12, DK, True), "Rótulo"); y += .24; h -= .24
        z = s.tam(w, k)
        ps = "".join('<a:p><a:pPr marL="0" indent="0"><a:buNone/></a:pPr>' + ("".join(
            f'<a:r>{rpr(z, c, b, True, i)}<a:t>{esc(t)}</a:t></a:r>' for t, c, b, i in colorea(l, s.consola) if t) or
            f'<a:endParaRPr lang="es-ES" sz="{round(z * 100)}"/>') + '</a:p>' for l in s.l)
        d.caja(x, y, w, h, ps, "Código", fill="F3F8FD", line="5B9BD5", ins=(.09, .1, .09, .08))


class TAB:
    def __init__(s, filas, cw, sz=12, res=None): s.f, s.cw, s.sz, s.res = filas, cw, sz, res or []
    def filas(s, w, k):
        t = sum(s.cw); z = s.sz * k
        return [max(lineas(c, (w * a / t - .17) * .98, z, i == 0) for c, a in zip(f, s.cw)) * z * LH / 72 + .095 for i, f in enumerate(s.f)]
    def alto(s, w, k): return sum(s.filas(w, k))
    def pinta(s, d, x, y, w, h, k):
        t = sum(s.cw); z = s.sz * k; hs = s.filas(w, k); extra = max(0, min((h - sum(hs)) / len(hs), .07))
        bd = "".join(f'<a:{n} w="9525"><a:solidFill><a:srgbClr val="{LT2}"/></a:solidFill></a:{n}>' for n in ("lnL", "lnR", "lnT", "lnB"))
        for f in s.f:
            for c, a in zip(f, s.cw):
                for pal in re.split(r"[ \n]", re.sub(r"\*\*|~", "", c)):
                    if ancho(pal.strip("`"), z, "`" in pal, f is s.f[0]) > w * a / t - .17: print("  PALABRA PARTIDA:", pal)
        g = "".join(f'<a:gridCol w="{round(w * a / t * 914400)}"/>' for a in s.cw); tr = ""
        for i, (f, hh) in enumerate(zip(s.f, hs)):
            fill = MD if i == 0 else LT if i in s.res else "FFFFFF" if i % 2 else "F3F8FD"
            tr += f'<a:tr h="{round((hh + extra) * 914400)}">' + "".join(
                f'<a:tc><a:txBody><a:bodyPr/><a:lstStyle/>{parr(c, z, "FFFFFF" if i == 0 else TX, i == 0) if c else "<a:p><a:endParaRPr lang=%ses-ES%s sz=%s%d%s/></a:p>" % (chr(34), chr(34), chr(34), round(z * 100), chr(34))}</a:txBody>'
                f'<a:tcPr marL="76200" marR="76200" marT="38100" marB="38100" anchor="ctr">{bd}<a:solidFill><a:srgbClr val="{fill}"/></a:solidFill></a:tcPr></a:tc>' for c in f) + '</a:tr>'
        d.xml(f'<p:graphicFrame {NS}><p:nvGraphicFramePr><p:cNvPr id="0" name="Tabla"/><p:cNvGraphicFramePr><a:graphicFrameLocks noGrp="1"/></p:cNvGraphicFramePr><p:nvPr/></p:nvGraphicFramePr>'
              f'<p:xfrm>{off(x, y, w, sum(hs) + extra * len(hs), "")}</p:xfrm><a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/table">'
              f'<a:tbl><a:tblPr firstRow="1"/><a:tblGrid>{g}</a:tblGrid>{tr}</a:tbl></a:graphicData></a:graphic></p:graphicFrame>')


class CARD:
    """ic: número, '!' (aviso) o '✓'"""
    def __init__(s, ic, tit, it, sz=12.5): s.ic, s.tit, s.it, s.sz = str(ic), tit, [it] if isinstance(it, str) else it, sz
    def cab(s, w): return .5 if lineas(s.tit, w - .82, 14.5, True) == 1 else .62
    def cuerpo(s): return UL(s.it, s.sz, aft=3) if len(s.it) > 1 else P(s.it[0], s.sz)
    def alto(s, w, k): return s.cab(w) + .12 + s.cuerpo().alto(w - .3, k) + .1
    def pinta(s, d, x, y, w, h, k):
        c = {"!": OR, "✓": GN}.get(s.ic, MD)
        d.forma(x, y, w, h, "roundRect", LT, LT2, "Tarjeta " + s.tit, adj=round(.08 / min(w, h) * 100000))
        d.forma(x + .13, y + .12, .4, .4, "ellipse", c, c, "Icono", txt=parr(s.ic, 13, "FFFFFF", True, "ctr"))
        d.caja(x + .63, y + .08, w - .73, s.cab(w) - .02, parr(s.tit, 14.5, DK, True, ccode=DK), "Título de tarjeta", anchor="ctr")
        y2 = y + s.cab(w) + .12
        s.cuerpo().pinta(d, x + .15, y2, w - .3, y + h - y2 - .06, k)


class CARDS:
    def __init__(s, *cs, n=None): s.c, s.n = cs, n or len(cs)
    def filas(s): return [s.c[i:i + s.n] for i in range(0, len(s.c), s.n)]
    def cw(s, w): return (w - .2 * (s.n - 1)) / s.n
    def altos(s, w, k): return [max(c.alto(s.cw(w), k) for c in f) for f in s.filas()]
    def alto(s, w, k): a = s.altos(w, k); return sum(a) + .18 * (len(a) - 1)
    def pinta(s, d, x, y, w, h, k):
        a = s.altos(w, k); e = max(0, min((h - s.alto(w, k)) / len(a), .3))
        for f, hh in zip(s.filas(), a):
            for i, c in enumerate(f): c.pinta(d, x + i * (s.cw(w) + .2), y, s.cw(w), hh + e, k)
            y += hh + e + .18


class FIG:
    def __init__(s, n, alt, minh=1.0): s.n, s.alt, s.minh = n, alt, minh; s.f = os.path.join(FIGS, n + ".png")
    def tam(s, w, h):
        a, b = Image.open(s.f).size; q = min(w / a, h / b); return a * q, b * q
    def alto(s, w, k): return min(s.minh, s.tam(w, 9)[1])
    def pinta(s, d, x, y, w, h, k):
        a, b = s.tam(w, h); s.real = b
        pic = d.s.shapes.add_picture(s.f, Inches(x + (w - a) / 2), Inches(y + (h - b) / 2), Inches(a), Inches(b))
        c = pic._element.nvPicPr.cNvPr; c.set("descr", s.alt); c.set("name", "Figura " + s.n)


class BAND:
    def __init__(s, t, sz=13.5, claro=False): s.t, s.sz, s.claro = t, sz, claro
    def alto(s, w, k): return lineas(s.t, (w - .3) * .985, s.sz * k, not s.claro) * s.sz * k * LH / 72 + .16
    def pinta(s, d, x, y, w, h, k):
        f, l, c = (LT, LT2, DK) if s.claro else (MD, MD, "FFFFFF")
        d.forma(x, y, w, s.alto(w, k), "roundRect", f, l, "Idea clave", txt="".join(parr(t, s.sz * k, c, not s.claro, "ctr", ccode=c) for t in s.t.split("\n")), ins=.1, adj=9000)


class COLS:
    def __init__(s, cw, *cols, gap=.25): s.cw, s.c, s.gap = cw, cols, gap
    def ws(s, w): t = sum(s.cw); u = w - s.gap * (len(s.c) - 1); return [u * a / t for a in s.cw]
    def alto(s, w, k): return max(alto(c, a, k) for c, a in zip(s.c, s.ws(w)))
    def pinta(s, d, x, y, w, h, k):
        for c, a in zip(s.c, s.ws(w)): reparte(d, c, x, y, a, h, k); x += a + s.gap


GAP = .15
ELAS = (FIG,)
def alto(bs, w, k): return sum(b.alto(w, k) for b in bs) + GAP * (len(bs) - 1)
def elastico(b): return isinstance(b, FIG) or isinstance(b, COLS) and any(elastico(x) for c in b.c for x in c)


def reparte(d, bs, x, y, w, h, k):
    hs = [b.alto(w, k) for b in bs]; libre = h - sum(hs) - GAP * (len(bs) - 1); g = GAP
    el = [i for i, b in enumerate(bs) if elastico(b)]
    if el:
        for i in el:
            m = libre / len(el)
            if isinstance(bs[i], FIG): m = min(m, bs[i].tam(w, 9)[1] - hs[i])
            hs[i] += m
        libre = h - sum(hs) - GAP * (len(bs) - 1)
    libre = max(libre, 0)
    for i, b in enumerate(bs):                # tarjetas y tablas absorben parte del hueco
        if isinstance(b, (CARDS, TAB)):
            e = min(libre, .3 * len(b.filas()) if isinstance(b, CARDS) else .07 * len(b.f)); hs[i] += e; libre -= e
        elif isinstance(b, COLS) and not elastico(b) and any(isinstance(z, (CARDS, TAB)) for c in b.c for z in c):
            e = min(libre, .5); hs[i] += e; libre -= e
    if len(bs) > 1: g += min(libre / (len(bs) - 1), .14)
    for b, hh in zip(bs, hs): b.pinta(d, x, y, w, hh, k); y += hh + g


def off(x, y, w, h, n="xfrm"):
    t = f'<a:off x="{round(x * 914400)}" y="{round(y * 914400)}"/><a:ext cx="{round(w * 914400)}" cy="{round(h * 914400)}"/>'
    return f"<a:xfrm>{t}</a:xfrm>" if n else t


class Diapo:
    def __init__(s, sl): s.s = sl
    def xml(s, x): e = etree.fromstring(x); s.s.shapes._spTree.append(e); return e
    def caja(s, x, y, w, h, ps, nom, fill=None, line=None, ins=(0, 0, 0, 0), anchor="t"):
        f = f'<a:solidFill><a:srgbClr val="{fill}"/></a:solidFill><a:ln w="12700"><a:solidFill><a:srgbClr val="{line}"/></a:solidFill></a:ln>' if fill else "<a:noFill/>"
        i = [round(v * 914400) for v in ins]
        s.xml(f'<p:sp {NS}><p:nvSpPr><p:cNvPr id="0" name="{esc(nom)}"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr><p:spPr>{off(x, y, w, h)}<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>{f}</p:spPr>'
              f'<p:txBody><a:bodyPr wrap="square" lIns="{i[0]}" tIns="{i[1]}" rIns="{i[2]}" bIns="{i[3]}" anchor="{anchor}"/><a:lstStyle/>{ps}</p:txBody></p:sp>')
    def forma(s, x, y, w, h, g, fill, line, nom, txt=None, ins=0, adj=None):
        av = f'<a:avLst><a:gd name="adj" fmla="val {adj}"/></a:avLst>' if adj else "<a:avLst/>"
        i = round(ins * 914400); nom = re.sub(r"[`*~\"]", "", nom)
        s.xml(f'<p:sp {NS}><p:nvSpPr><p:cNvPr id="0" name="{esc(nom)}"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr><p:spPr>{off(x, y, w, h)}<a:prstGeom prst="{g}">{av}</a:prstGeom>'
              f'<a:solidFill><a:srgbClr val="{fill}"/></a:solidFill><a:ln w="12700"><a:solidFill><a:srgbClr val="{line}"/></a:solidFill></a:ln></p:spPr>'
              f'<p:txBody><a:bodyPr wrap="square" lIns="{i}" tIns="0" rIns="{i}" bIns="0" anchor="ctr"/><a:lstStyle/>{txt or "<a:p><a:endParaRPr lang=%ses-ES%s/></a:p>" % (chr(34), chr(34))}</p:txBody></p:sp>')


class Presenta:
    def __init__(s, ruta):
        s.p = Presentation(ruta); s.orig = list(s.p.slides._sldIdLst); s.cola = {}
        ref = s.p.slides[3]; s.lay = ref.slide_layout; assert s.lay.name == "CONTENIDO", s.lay.name
        s.tit = copy.deepcopy([x for x in ref.shapes if x.is_placeholder and x.placeholder_format.idx == 107][0]._element)
        s.num = copy.deepcopy([x for x in ref.shapes if x._element.xpath(".//p:ph[@type='sldNum']")][0]._element)

    def d(s, tras, titulo, bloques, notas):
        """Nueva diapositiva detrás de la nº `tras` de la presentación original."""
        assert not titulo.endswith("."), titulo
        sl = s.p.slides.add_slide(s.lay); t = sl.shapes._spTree
        for sh in list(sl.shapes): t.remove(sh._element)
        e = copy.deepcopy(s.tit); rs = e.findall(".//" + qn("a:r"))
        for r in rs[1:]: r.getparent().remove(r)
        rs[0].find(qn("a:t")).text = titulo; rs[0].find(qn("a:rPr")).set("lang", "es-ES"); t.append(e)
        assert ancho(titulo, 28) < 8.7, ("título largo", titulo, ancho(titulo, 28))
        D = Diapo(sl); k = 1.16
        while alto(bloques, W, k) > H and k > .7: k -= .01
        if k < .86 or alto(bloques, W, k) > H: print(f"  AVISO k={k:.2f} {titulo!r} alto={alto(bloques, W, k):.2f}")
        reparte(D, bloques, X0, Y0, W, H, k); t.append(copy.deepcopy(s.num))
        for i, c in enumerate(t.iter(qn("p:cNvPr")), 1): c.set("id", str(i))
        sl.notes_slide.notes_text_frame.text = notas.strip()
        s.cola.setdefault(tras, []).append(s.p.slides._sldIdLst[-1])

    def indice(s, n, texto):
        """Cambia el apartado n del índice (diapositiva 2)."""
        sh = [x for x in s.p.slides[1].shapes if x.name == "Índice"][0]
        s_ = sh.text_frame.paragraphs[n - 1]; s_.runs[1].text = texto
        for r in s_.runs[2:]: r._r.getparent().remove(r._r)

    def notas_mas(s, n, texto):
        tf = s.p.slides[n - 1].notes_slide.notes_text_frame; tf.text = tf.text.rstrip() + " " + texto

    def guarda(s, ruta):
        L = s.p.slides._sldIdLst
        for n, nuevos in s.cola.items():
            r = s.orig[n - 1]
            for e in nuevos: L.remove(e)
            for e in reversed(nuevos): r.addnext(e)
        for i, sl in enumerate(s.p.slides, 1):
            for f in sl._element.iter(qn("a:fld")):
                if f.get("type") == "slidenum": f.find(qn("a:t")).text = str(i)
        s.p.save(ruta); print(os.path.basename(ruta), len(s.orig), "->", len(s.p.slides))
