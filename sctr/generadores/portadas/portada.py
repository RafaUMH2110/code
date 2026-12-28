# Uso: python3 portada.py original.docx salida.docx  (rediseña la portada conservando el paquete Word original)
import sys, math, re, zipfile
src, dst = sys.argv[1:3]
DK, MD, BAND, LT, GR, BK, LN = "1F4E79", "2E75B6", "BDD7EE", "DEEBF7", "595959", "262626", "BFBFBF"
E = lambda mm: round(mm * 36000)
T = lambda mm: round(mm * 56.6929)
_id = [100]
def nid(): _id[0] += 1; return _id[0]

def geom(x, y, w, h, paths, fill=None, line=None, lw=1.0, dash=None):
    """sppr de forma libre; paths: lista de (puntos en mm locales, cerrado)"""
    p = ""
    for pts, closed in paths:
        p += "".join(f'<a:{"lnTo" if i else "moveTo"}><a:pt x="{E(a)}" y="{E(b)}"/></a:{"lnTo" if i else "moveTo"}>' for i, (a, b) in enumerate(pts))
        if closed: p += "<a:close/>"
    f = f'<a:solidFill><a:srgbClr val="{fill}"/></a:solidFill>' if fill else "<a:noFill/>"
    d = f'<a:prstDash val="{dash}"/>' if dash else ""
    l = f'<a:ln w="{round(lw*12700)}"><a:solidFill><a:srgbClr val="{line}"/></a:solidFill>{d}<a:round/></a:ln>' if line else "<a:ln><a:noFill/></a:ln>"
    return (f'<wps:spPr><a:xfrm><a:off x="{E(x)}" y="{E(y)}"/><a:ext cx="{E(w)}" cy="{E(h)}"/></a:xfrm><a:custGeom><a:avLst/><a:gdLst/><a:ahLst/><a:cxnLst/>'
            f'<a:rect l="0" t="0" r="r" b="b"/><a:pathLst><a:path w="{E(w)}" h="{E(h)}"{"" if fill else " fill=" + chr(34) + "none" + chr(34)}>{p}</a:path></a:pathLst></a:custGeom>{f}{l}</wps:spPr>')
def dot(x, y, r, c):
    return (f'<wps:spPr><a:xfrm><a:off x="{E(x-r)}" y="{E(y-r)}"/><a:ext cx="{E(2*r)}" cy="{E(2*r)}"/></a:xfrm><a:prstGeom prst="ellipse"><a:avLst/></a:prstGeom>'
            f'<a:solidFill><a:srgbClr val="{c}"/></a:solidFill><a:ln w="12700"><a:solidFill><a:srgbClr val="FFFFFF"/></a:solidFill></a:ln></wps:spPr>')
def anchor(x, y, w, h, name, uri, inner):
    return (f'<w:r><mc:AlternateContent><mc:Choice Requires="{uri}"><w:drawing><wp:anchor distT="0" distB="0" distL="0" distR="0" simplePos="0" relativeHeight="{nid()}" behindDoc="1" locked="0" layoutInCell="1" allowOverlap="1">'
            f'<wp:simplePos x="0" y="0"/><wp:positionH relativeFrom="page"><wp:posOffset>{E(x)}</wp:posOffset></wp:positionH><wp:positionV relativeFrom="page"><wp:posOffset>{E(y)}</wp:posOffset></wp:positionV>'
            f'<wp:extent cx="{E(w)}" cy="{E(h)}"/><wp:effectExtent l="0" t="0" r="0" b="0"/><wp:wrapNone/><wp:docPr id="{nid()}" name="{name}" descr="{name} (decorativo)"/><wp:cNvGraphicFramePr/>'
            f'<a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><a:graphicData uri="http://schemas.microsoft.com/office/word/2010/wordprocessing{"Shape" if uri=="wps" else "Group"}">{inner}</a:graphicData></a:graphic></wp:anchor></w:drawing></mc:Choice></mc:AlternateContent></w:r>')
def bracket(x, y, w, h, t, c, left, name):
    pts = [(0,0),(w,0),(w,t),(t,t),(t,h-t),(w,h-t),(w,h),(0,h)]
    if not left: pts = [(w-a,b) for a,b in pts]
    return anchor(x, y, w, h, name, "wps", f'<wps:wsp><wps:cNvSpPr/>{geom(0,0,w,h,[(pts,True)],fill=c)}<wps:bodyPr/></wps:wsp>')

# Figura: respuesta continua y su muestreo con retención de orden cero
def graph(X, Y, W, H):
    base, ref, amp, Ts = H-4, 13.0, H-4-13.0, 9.0
    z, wn = .32, .085
    wd = wn*math.sqrt(1-z*z)
    y = lambda t: base - amp*(1 - math.exp(-z*wn*t)*(math.cos(wd*t)+z*wn/wd*math.sin(wd*t)))
    n = int((W-4)/Ts); C = n*Ts   # la curva acaba en la última muestra; el eje sigue hasta la flecha
    items = []
    def add(sp, name): items.append(f'<wps:wsp><wps:cNvPr id="{nid()}" name="{name}"/><wps:cNvSpPr/>{sp}<wps:bodyPr/></wps:wsp>')
    bars = [([(k*Ts+.35,y(k*Ts)),((k+1)*Ts-.35,y(k*Ts)),((k+1)*Ts-.35,base),(k*Ts+.35,base)],True) for k in range(1,n)]
    add(geom(0,0,W,H,bars,fill=LT), "Retención")
    add(geom(0,0,W,H,[([(0,ref),(C,ref)],False)],line=LN,lw=1,dash="dash"), "Referencia")
    add(geom(0,0,W,H,[([(0,base),(W-2,base)],False)]+[([(k*Ts,base),(k*Ts,base+1.8)],False) for k in range(n+1)],line=DK,lw=1.25), "Eje de tiempo")
    add(geom(0,0,W,H,[([(W-3.2,base-1.3),(W,base),(W-3.2,base+1.3)],True)],fill=DK), "Flecha")
    add(geom(0,0,W,H,[([(C*i/240,y(C*i/240)) for i in range(241)],False)],line=MD,lw=2.25), "Respuesta")
    for k in range(n+1): add(dot(k*Ts,y(k*Ts),1.15,DK), f"Muestra {k}")
    xf = f'<a:off x="0" y="0"/><a:ext cx="{E(W)}" cy="{E(H)}"/><a:chOff x="0" y="0"/><a:chExt cx="{E(W)}" cy="{E(H)}"/>'
    return anchor(X,Y,W,H,"Respuesta muestreada","wpg",f'<wpg:wgp><wpg:cNvGrpSpPr/><wpg:grpSpPr><a:xfrm>{xf}</a:xfrm></wpg:grpSpPr>{"".join(items)}</wpg:wgp>')

F = '<w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri"/>'
def run(t, sz, c, b=0, i=0, sp=0):
    return (f'<w:r><w:rPr>{F}{"<w:b/><w:bCs/>" if b else ""}{"<w:i/><w:iCs/>" if i else ""}<w:color w:val="{c}"/>{f"<w:spacing w:val={chr(34)}{sp}{chr(34)}/>" if sp else ""}'
            f'<w:sz w:val="{sz*2}"/><w:szCs w:val="{sz*2}"/></w:rPr><w:t xml:space="preserve">{t}</w:t></w:r>')
def par(inner, line, before=0, after=0, bdr="", jc=""):
    return f'<w:p><w:pPr>{bdr}<w:spacing w:before="{before}" w:after="{after}" w:line="{line*20}" w:lineRule="exact"/>{jc}</w:pPr>{inner}</w:p>'

deco = (bracket(21.5, 70, 7, 76, 1.7, DK, True, "Corchete izquierdo") + bracket(181.5, 61, 7, 76, 1.7, MD, False, "Corchete derecho") + graph(30, 174, 150, 50))
deco = deco.replace(chr(98)+"ehindDoc=\"1\"", "behindDoc=\"0\"", 1)
body = (
 par(deco + run("SISTEMAS DE CONTROL EN TIEMPO REAL",14,MD,b=1,sp=20), 20) +
 par(run("4.º curso · Grado en Ingeniería Electrónica y Automática",12,GR), 18, after=2055,
     bdr=f'<w:pBdr><w:bottom w:val="single" w:sz="12" w:space="8" w:color="{MD}"/></w:pBdr>') +
 f'<w:tbl><w:tblPr><w:tblW w:w="{T(164)}" w:type="dxa"/><w:tblInd w:w="-{T(18)}" w:type="dxa"/><w:tblLayout w:type="fixed"/><w:tblCellMar><w:left w:w="{T(18)}" w:type="dxa"/><w:right w:w="100" w:type="dxa"/></w:tblCellMar></w:tblPr>'
 f'<w:tblGrid><w:gridCol w:w="{T(164)}"/></w:tblGrid><w:tr><w:trPr><w:trHeight w:val="{T(60)}" w:hRule="exact"/></w:trPr><w:tc><w:tcPr><w:tcW w:w="{T(164)}" w:type="dxa"/><w:shd w:val="clear" w:color="auto" w:fill="{BAND}"/><w:vAlign w:val="center"/></w:tcPr>'
 + par(run("Tema 1",20,DK), 26, after=80) + par(run("Introducción a los Sistemas de Control en Tiempo Real",30,DK,b=1), 36) + '</w:tc></w:tr></w:tbl>' +
 par(run("Definición, clasificación, estructura y soporte para tiempo real",13,GR,i=1), 18, before=T(13)) +
 par(run("Rafael Puerto",12,BK,b=1)+run(" (r.puerto@umh.es)",12,GR), 17, before=T(236-157.4)) +
 par(run("Departamento de Ingeniería de Sistemas y Automática",12,GR), 17) +
 par(run("Universidad Miguel Hernández",12,GR), 17) +
 par(run("Contenido generado con IA · Revisado por el autor",9,GR,i=1), 12, before=T(6),
     bdr=f'<w:pBdr><w:top w:val="single" w:sz="4" w:space="6" w:color="{LN}"/></w:pBdr>', jc='<w:jc w:val="center"/>'))

zi = zipfile.ZipFile(src)
xml = zi.read("word/document.xml").decode()
a = xml.index("<w:body>")+8
brk = xml.rindex("<w:p ", 0, xml.rindex('<w:br w:type="page"/>'))   # se conserva el salto de página y la sección
xml = xml[:a] + body + xml[brk:]
with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zo:
    for it in zi.infolist():
        zo.writestr(it.filename, xml if it.filename == "word/document.xml" else zi.read(it.filename))
