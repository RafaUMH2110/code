# Uso: python3 portadas.py plantilla.docx carpeta_salida
# Genera SCTR_Tnn_Portada.docx para los 10 temas y las de ejercicios y práctica PID; plantilla: PortadaSCTR_mejorada.docx (se conservan paquete, salto y sección)
import csv, sys, math, os, zipfile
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
def respuesta(W=150, H=50):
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
    return "".join(items)
def group(X, Y, W, H, items, name):
    xf = f'<a:off x="0" y="0"/><a:ext cx="{E(W)}" cy="{E(H)}"/><a:chOff x="0" y="0"/><a:chExt cx="{E(W)}" cy="{E(H)}"/>'
    return anchor(X,Y,W,H,name,"wpg",f'<wpg:wgp><wpg:cNvGrpSpPr/><wpg:grpSpPr><a:xfrm>{xf}</a:xfrm></wpg:grpSpPr>{items}</wpg:wgp>')


class D:
    """Lienzo de 150 x 50 mm con formas nativas de Word"""
    def __init__(s): s.it = []
    def add(s, sp, tx="", name="Forma"):
        s.it.append(f'<wps:wsp><wps:cNvPr id="{nid()}" name="{name}"/><wps:cNvSpPr/>{sp}{tx}<wps:bodyPr wrap="square" lIns="0" tIns="0" rIns="0" bIns="0" anchor="ctr"><a:noAutofit/></wps:bodyPr></wps:wsp>')
    def _tx(s, t, sz, c, b, al, mono):
        f = "Consolas" if mono else "Calibri"
        return (f'<wps:txbx><w:txbxContent><w:p><w:pPr><w:spacing w:before="0" w:after="0" w:line="240" w:lineRule="auto"/><w:jc w:val="{al}"/></w:pPr><w:r><w:rPr><w:rFonts w:ascii="{f}" w:hAnsi="{f}" w:cs="{f}"/>'
                f'{"<w:b/>" if b else ""}<w:color w:val="{c}"/><w:sz w:val="{round(sz*2)}"/></w:rPr><w:t>{t}</w:t></w:r></w:p></w:txbxContent></wps:txbx>')
    def box(s, x, y, w, h, fill=None, line=None, t="", c="FFFFFF", sz=10, b=1, lw=1.25, r=1.2, dash=None, prst="roundRect", al="center", mono=0):
        av = f'<a:avLst><a:gd name="adj" fmla="val {round(100000*r/min(w,h))}"/></a:avLst>' if prst == "roundRect" else "<a:avLst/>"
        f = f'<a:solidFill><a:srgbClr val="{fill}"/></a:solidFill>' if fill else "<a:noFill/>"
        d = f'<a:prstDash val="{dash}"/>' if dash else ""
        l = f'<a:ln w="{round(lw*12700)}"><a:solidFill><a:srgbClr val="{line}"/></a:solidFill>{d}</a:ln>' if line else "<a:ln><a:noFill/></a:ln>"
        s.add(f'<wps:spPr><a:xfrm><a:off x="{E(x)}" y="{E(y)}"/><a:ext cx="{E(w)}" cy="{E(h)}"/></a:xfrm><a:prstGeom prst="{prst}">{av}</a:prstGeom>{f}{l}</wps:spPr>',
              s._tx(t, sz, c, b, al, mono) if t else "", t or "Bloque")
    def text(s, x, y, w, t, c=GR, sz=10, b=0, al="center", mono=0, h=5):   # y = centro
        s.box(x, y-h/2, w, h, t=t, c=c, sz=sz, b=b, al=al, mono=mono, prst="rect")
    def poly(s, *paths, fill=None, line=None, lw=1.25, dash=None, closed=False):
        s.add(geom(0, 0, 150, 50, [(p, closed) for p in paths], fill=fill, line=line, lw=lw, dash=dash), name="Trazo")
    def arrow(s, x1, y1, x2, y2, c=DK, lw=1.5, dash=None, k=3.0):
        L = math.hypot(x2-x1, y2-y1); u, v = (x2-x1)/L, (y2-y1)/L; bx, by = x2-u*k, y2-v*k
        s.poly([(x1,y1),(bx+u*.3,by+v*.3)], line=c, lw=lw, dash=dash)
        s.poly([(x2,y2),(bx-v*k*.42,by+u*k*.42),(bx+v*k*.42,by-u*k*.42)], fill=c, closed=True)
    def dot(s, x, y, r=1.3, c=DK): s.add(dot(x, y, r, c), name="Punto")
    def out(s): return "".join(s.it)

def t2():      # proceso monohilo y proceso multihilo
    d = D()
    for x, w, n, t in ((0, 46, 1, "Proceso con un thread"), (56, 94, 3, "Proceso con varios threads")):
        d.text(x, 2.5, w, t, DK, 10.5, 1)
        d.box(x, 6.5, w, 43, LT, DK, r=2)
        d.box(x+4, 10, w-8, 9, BAND, MD, "Código · Datos · Ficheros", DK, 9)
        cw = (w-8-4*(n-1))/n if n > 1 else 26
        x0 = x+4 if n > 1 else x+(w-cw)/2
        for i in range(n):
            cx = x0+i*(cw+4)
            d.box(cx, 22, cw, 7, "FFFFFF", MD, "Pila · Reg.", DK, 9, 0)
            m = cx+cw/2
            d.poly([(m+1.7*math.sin(k/40*4*math.pi), 31+k*12.6/40) for k in range(41)], line=MD, lw=2.25)
            d.poly([(m-1.5,43.4),(m+1.5,43.4),(m,46.6)], fill=MD, closed=True)
    return d.out()
def t3():      # ciclo fork - exec - exit - wait
    d = D(); yp, yh, h = 9, 34, 9; m = lambda x, y, w, t, al="center": d.text(x, y, w, t, MD, 10.5, 1, al, 1)
    d.box(0, yp, 80, h, DK, t="Proceso padre", r=1)
    d.box(80, yp, 40, h, "FFFFFF", DK, "en espera", GR, 10, 0, dash="dash", r=1)
    d.box(120, yp, 24, h, DK, r=1); d.arrow(144, yp+h/2, 150, yp+h/2)
    d.box(40, yh, 32, h, MD, t="Hijo (copia)", r=1)
    d.box(72, yh, 40, h, BAND, MD, "Nuevo programa", DK, r=1)
    d.poly([(28,yp+h),(28,yh+h/2)], line=MD, lw=1.75); d.arrow(28, yh+h/2, 40, yh+h/2, MD, 1.75)
    d.poly([(112,yh+h/2),(120,yh+h/2)], line=MD, lw=1.75, dash="dash"); d.arrow(120, yh+h/2, 120, yp+h, MD, 1.75, "dash")
    d.dot(28, yp+h, 1.5)
    m(13, 5, 30, "fork()"); m(65, 5, 30, "wait()"); m(57, yh+h+4, 30, "exec()"); m(97, yh+h+4, 30, "exit()")
    return d.out()
def t4():      # cronograma Rate Monotonic calculado: tareas (C, T)
    d = D(); ts = [(1,4,MD),(2,6,DK),(3,12,"9DC3E6")]; x0, u = 14, 10.8
    rows, base = [3, 17, 31], 43.5
    rem = [0]*3; run_ = []
    for t in range(12):
        for i, (C, P, _) in enumerate(ts):
            if t % P == 0: assert rem[i] == 0; rem[i] = C
        r = next((i for i in range(3) if rem[i]), None)
        if r is not None:
            rem[r] -= 1
            if run_ and run_[-1][0] == r and run_[-1][2] == t and t % ts[r][1]: run_[-1][2] = t+1
            else: run_.append([r, t, t+1])
    d.poly(*[[(x0+k*u, 2), (x0+k*u, base)] for k in range(13)], line=LT, lw=1)
    for i, (C, P, c) in enumerate(ts):
        d.text(0, rows[i]+6, 11, f"τ{i+1}", DK, 14, 1)
        d.poly([(x0, rows[i]+10.5), (x0+12*u, rows[i]+10.5)], line=LN, lw=1)
    for i, a, b in run_: d.box(x0+a*u, rows[i]+2.5, (b-a)*u, 8, ts[i][2], r=.7)
    for i, (C, P, c) in enumerate(ts):
        for k in range(0, 12, P): d.arrow(x0+k*u, rows[i]+10.5, x0+k*u, rows[i]-1.5, GR, 1.25, k=2.4)
    d.arrow(x0, base, 150, base)
    d.poly(*[[(x0+k*u, base), (x0+k*u, base+1.6)] for k in range(13)], line=DK)
    for k in range(0, 13, 2): d.text(x0+k*u-5, base+4.3, 10, str(k), GR, 9)
    return d.out()
def t5():      # creación y espera de threads
    d = D(); y0 = 8
    d.box(0, y0, 76, 7, DK, r=1); d.text(48, y0+3.5, 26, "main()", "FFFFFF", 10.5, 1, mono=1)
    d.box(76, y0, 50, 7, "FFFFFF", DK, "en espera", GR, 10, 0, dash="dash", r=1)
    d.box(126, y0, 18, 7, DK, r=1); d.arrow(144, y0+3.5, 150, y0+3.5)
    for n, a, b, y, f, c in ((1,16,126,42,DK,"FFFFFF"),(2,30,112,31,MD,"FFFFFF"),(3,44,98,20,BAND,DK)):
        d.poly([(a,y0+7),(a,y+3.5)], line=MD, lw=1.75); d.arrow(a, y+3.5, a+7, y+3.5, MD, 1.75)
        d.box(a+7, y, b-a-14, 7, f, MD if f == BAND else None, f"Thread {n}", c, r=1)
        d.poly([(b-7,y+3.5),(b,y+3.5)], line=MD, lw=1.75, dash="dash"); d.arrow(b, y+3.5, b, y0+7, MD, 1.75, "dash")
        d.dot(a, y0+7, 1.4)
    d.text(5, 4, 50, "pthread_create()", MD, 10.5, 1, mono=1); d.text(87, 4, 50, "pthread_join()", MD, 10.5, 1, mono=1)
    return d.out()
def t6():      # colas por prioridad y despacho a la CPU
    d = D(); ys = [2, 19.5, 37]
    d.arrow(2, 48, 2, 2, DK, 1.75)
    for y, p, pr, f, c, n in zip(ys, ("SCHED_FIFO","SCHED_RR","SCHED_OTHER"), ("prioridad 80","prioridad 50","prioridad 0"), (DK,MD,BAND), ("FFFFFF","FFFFFF",DK), (3,3,2)):
        d.text(6, y+3.4, 34, p, DK, 10.5, 1, "left", 1); d.text(6, y+8.2, 34, pr, GR, 9.5, 0, "left")
        d.box(42, y, 56, 11, "FFFFFF", LN, r=1)
        for i in range(n): d.box(98-(i+1)*18+1.5, y+1.8, 15, 7.4, f, t=f"T{ {DK:0, MD:3, BAND:6}[f]+i+1}", c=c, r=1)
    d.arrow(98, ys[0]+5.5, 124, 21, DK, 2.25)
    d.arrow(98, ys[1]+5.5, 124, 25, LN, 1.5, "dash"); d.arrow(98, ys[2]+5.5, 124, 29, LN, 1.5, "dash")
    # vuelta a la cola al agotar el cuanto (Round Robin)
    d.poly([(93,ys[1]+11),(93,ys[1]+14.2),(47,ys[1]+14.2)], line=MD, lw=1.5); d.arrow(47, ys[1]+14.3, 47, ys[1]+11, MD, 1.5, k=2.4)
    d.box(125, 13, 24, 24, DK, r=2, t="CPU", sz=14)
    for k in range(4):
        q = 125+4.5+k*5
        d.poly([(q,10),(q,13)], [(q,37),(q,40)], line=DK, lw=2)
    return d.out()
def t7():      # productor - consumidor con buffer circular
    d = D(); cx, cy, R, r = 75, 25, 24, 12.5
    for k in range(8):
        a, b = k*math.pi/4, (k+1)*math.pi/4      # en pantalla, k = 0..3 es la mitad inferior
        A = [a+(b-a)*i/14 for i in range(15)]
        p = [(cx+R*math.cos(t), cy+R*math.sin(t)) for t in A]+[(cx+r*math.cos(t), cy+r*math.sin(t)) for t in reversed(A)]
        d.poly(p, fill=MD if k < 4 else LT, line="FFFFFF", lw=2.5, closed=True)
    d.text(cx-11, cy, 22, "Buffer", DK, 12, 1)
    rm = (R+r)/2; o = rm*math.sin(math.pi/8); xx = rm*math.cos(math.pi/8)
    d.box(0, cy-o-7, 34, 14, DK, t="Productor", sz=12); d.box(116, cy+o-7, 34, 14, BAND, MD, "Consumidor", DK, 12)
    d.arrow(34, cy-o, cx-xx, cy-o, DK, 2.25); d.dot(cx+xx, cy+o, 1.5, "FFFFFF"); d.arrow(cx+xx, cy+o, 116, cy+o, DK, 2.25)
    return d.out()
def t8():      # exclusión mutua entre dos threads y valor del semáforo
    d = D(); x0 = 24
    for x in (52, 84, 116): d.poly([(x,2),(x,48)], line=LN, lw=1, dash="dash")
    for n, y in ((1,3),(2,18)): d.text(0, y+5, 22, f"Thread {n}", DK, 10.5, 1, "left")
    d.box(x0, 3, 28, 10, BAND, r=.8); d.box(52, 3, 32, 10, DK, t="Sección crítica", r=.8); d.box(84, 3, 62, 10, BAND, r=.8)
    d.box(x0, 18, 40, 10, BAND, r=.8); d.box(64, 18, 20, 10, "FFFFFF", MD, "bloqueado", GR, 9, 0, r=.8, dash="dash")
    d.box(84, 18, 32, 10, MD, t="Sección crítica", r=.8); d.box(116, 18, 30, 10, BAND, r=.8)
    d.text(0, 41, 19, "Semáforo", DK, 10.5, 1, "left"); d.text(19, 35, 4, "1", GR, 9.5); d.text(19, 47, 4, "0", GR, 9.5)
    d.poly([(x0,35),(52,35),(52,47),(116,47),(116,35),(146,35)], line=MD, lw=2.5)
    return d.out()
def t9():      # reloj y deriva respecto al tiempo real
    d = D(); cx, cy, R = 25, 25, 24
    d.box(cx-R, cy-R, 2*R, 2*R, LT, DK, prst="ellipse", lw=2.5)
    pt = lambda q, a: (cx+q*math.sin(a*math.pi/30), cy-q*math.cos(a*math.pi/30))
    d.poly(*[[pt(R-2,m), pt(R-(5 if m % 5 == 0 else 3.2),m)] for m in range(60) if m % 5], line=MD, lw=.75)
    d.poly(*[[pt(R-2,m), pt(R-5.5,m)] for m in range(0,60,5)], line=DK, lw=2)
    d.poly([(cx,cy), pt(10.5, 50+10/12)], line=DK, lw=3.5); d.poly([(cx,cy), pt(16, 10)], line=DK, lw=2.25); d.dot(cx, cy, 1.8, MD)
    x0, yb, L, st = 66, 44, 78, 9.75
    d.arrow(x0, yb, 150, yb); d.arrow(x0, yb, x0, 0)
    f = lambda t: yb-t*.50
    d.poly([(x0,yb),(x0+L,f(L))], line=GR, lw=1.25, dash="dash")
    p = [(x0,yb)]
    for k in range(1, 9): v = yb-k*st*.41; p += [(x0+k*st, p[-1][1]), (x0+k*st, v)]
    d.poly(p, line=MD, lw=2.5)
    d.text(x0+L-44, 6.5, 30, "tiempo ideal", GR, 10, 0, "right"); d.text(x0+L-26, 32, 30, "reloj real", MD, 10.5, 1)
    d.text(120, 47.5, 30, "tiempo real", GR, 9.5, 0, "right")
    return d.out()
def t10():     # cuenta atrás de un temporizador POSIX periódico
    d = D(); b, a, V, I = 38, 6, 36, 25.5
    ex = [a+V+k*I for k in range(5)]
    tri = [[(a,b-V*.92),(ex[0],b),(a,b)]]+[[(e,b-I*.92),(e+I,b),(e,b)] for e in ex[:-1]]
    d.poly(*tri, fill=LT, closed=True)
    d.poly(*[t[:2] for t in tri], line=MD, lw=2.25); d.poly(*[[t[0],t[2]] for t in tri], line=MD, lw=1.25, dash="dash")
    d.arrow(0, b, 150, b)
    for e in ex: d.dot(e, b, 1.6)
    d.dot(a, b-V*.92, 1.4, MD)
    d.text(a+4, 4.5, 45, "timer_settime()", MD, 10.5, 1, "left", 1)
    for p, q, t in [(a, ex[0], "it_value"), (ex[0], ex[1], "it_interval"), (ex[1], ex[2], "it_interval"), (ex[2], ex[3], "it_interval"), (ex[3], ex[4], "it_interval")]:
        m = (p+q)/2
        d.arrow(m, 42.8, p+.6, 42.8, GR, 1, k=2); d.arrow(m, 42.8, q-.6, 42.8, GR, 1, k=2)
        d.text(p, 47, q-p, t, GR, 9.5, mono=1)
    return d.out()

F = '<w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri"/>'
BR = '</w:t><w:br/><w:t xml:space="preserve">'   # '|' en título o subtítulo = salto de línea
def run(t, sz, c, b=0, i=0, sp=0):
    return (f'<w:r><w:rPr>{F}{"<w:b/><w:bCs/>" if b else ""}{"<w:i/><w:iCs/>" if i else ""}<w:color w:val="{c}"/>{f"<w:spacing w:val={chr(34)}{sp}{chr(34)}/>" if sp else ""}'
            f'<w:sz w:val="{sz*2}"/><w:szCs w:val="{sz*2}"/></w:rPr><w:t xml:space="preserve">{t.replace("|", BR)}</w:t></w:r>')
def par(inner, line, before=0, after=0, bdr="", jc=""):
    return f'<w:p><w:pPr>{bdr}<w:spacing w:before="{before}" w:after="{after}" w:line="{line*20}" w:lineRule="exact"/>{jc}</w:pPr>{inner}</w:p>'

CORTOS = ["Introducción", "Procesos|y threads", "POSIX (I)|Procesos", "Planificación", "POSIX (II)|Threads",
          "POSIX (III)|Planificación", "Sincronización", "POSIX (IV)|Mutex y semáf.", "Relojes", "POSIX (V)|Relojes"]
def ejercicios(resueltos):      # una ficha por tema: casilla vacía (propuestos) o marcada (resueltos)
    d = D(); w, h, g = 28, 23.5, 2.5
    for k, t in enumerate(CORTOS):
        x, y = k%5*(w+g), k//5*(h+3)
        d.box(x, y, w, h, LT, MD, r=1.5)
        d.text(x+3, y+6.5, 12, str(k+1), DK, 18, 1, "left", h=8)
        d.box(x+w-8.5, y+3.6, 5.6, 5.6, MD if resueltos else "FFFFFF", MD, r=.8, lw=1.5)
        if resueltos: d.poly([(x+w-7.3,y+6.5),(x+w-6.1,y+7.8),(x+w-4.1,y+5)], line="FFFFFF", lw=2)
        for i, l in enumerate(t.split("|")): d.text(x+3, y+14+i*4.4, w-4, l, DK if i == 0 else GR, 10, i == 0, "left")
    return d.out()
def lazo_pid():      # lazo de control: PID con saturación, motor y par de carga
    d = D(); y, yr = 21, 43
    d.arrow(2, y, 15, y); d.box(15, y-4.5, 9, 9, "FFFFFF", DK, "Σ", DK, 13, prst="ellipse", lw=1.75)
    d.arrow(24, y, 37, y); d.box(37, y-8, 25, 16, DK, t="PID", sz=15)
    d.arrow(62, y, 72, y); d.box(72, y-8, 20, 16, "FFFFFF", MD, lw=1.5)
    d.poly([(75,y),(89,y)], [(82,y-6),(82,y+6)], line=LN, lw=1); d.poly([(74.5,y+4.5),(78.5,y+4.5),(85.5,y-4.5),(89.5,y-4.5)], line=MD, lw=2.25)
    d.arrow(92, y, 104, y); d.box(104, y-8, 27, 16, BAND, MD, "Motor CC", DK, 12.5)
    d.arrow(131, y, 148, y); d.arrow(117.5, 3, 117.5, y-8, MD, 1.75)
    d.dot(139, y, 1.3); d.poly([(139,y),(139,yr),(95.5,yr)], line=DK, lw=1.5)
    d.box(70, yr-5, 25.5, 10, LT, MD, "T = 10 ms", DK, 10.5)
    d.poly([(70,yr),(19.5,yr)], line=DK, lw=1.5); d.arrow(19.5, yr, 19.5, y+4.5)
    d.text(3, y-4, 8, "r", DK, 12, 1); d.text(26, y-4, 8, "e", DK, 12, 1); d.text(94, y-4, 8, "u", DK, 12, 1); d.text(140, y-4, 8, "ω", DK, 12, 1)
    d.text(119.5, 5.5, 30, "par de carga", MD, 10, 0, "left"); d.text(12.5, y+7.5, 5, "−", DK, 13, 1)
    d.text(67, y-11, 30, "saturación ±12 V", GR, 10)
    return d.out()
def respuesta_pid():      # datos medidos por pid_motor (SCHED_FIFO): consigna, velocidad y tensión
    d = D(); x0, x1 = 12, 146
    R = [{k: float(v) for k, v in q.items()} for q in csv.DictReader(open(CSV_PID))]
    tm = R[-1]["t"]; X = lambda t: x0+(x1-x0)*t/tm
    wm = max(q["w"] for q in R)
    Y = lambda w: 27-25*w/wm                       # velocidad: banda superior
    um = max(abs(q["u"]) for q in R)
    U = lambda u: 40.5-9*u/um                    # tensión: banda inferior (negativa al frenar)
    d.poly([(X(q["t"]),U(q["u"])) for q in R]+[(x1,40.5),(x0,40.5)], fill=BAND, closed=True)
    esc = []
    for q in R:
        if esc and esc[-1][1] != Y(q["ref"]): esc.append((X(q["t"]), esc[-1][1]))
        esc.append((X(q["t"]), Y(q["ref"])))
    d.poly(esc, line=GR, lw=1.25, dash="dash")
    d.poly([(X(q["t"]),Y(q["w"])) for q in R], line=MD, lw=2.5)
    d.poly([(X(q["t"]),U(q["u"])) for q in R], line=DK, lw=1.5)
    d.arrow(x0, 27, 150, 27); d.arrow(x0, 40.5, 150, 40.5); d.poly([(x0,1),(x0,27)], [(x0,31),(x0,50)], line=DK)
    d.text(0, 14, 10, "ω", MD, 13, 1); d.text(0, 40.5, 10, "u", DK, 13, 1)
    return d.out()
CSV_PID = os.environ.get("CSV_PID") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "../practica_pid/codigo/datos/fifo.csv")

def lorca():      # ordenador del alumno, conexión SSH y servidor
    d = D()
    d.box(2, 5, 48, 31, "FFFFFF", DK, r=2, lw=2); d.box(2, 5, 48, 5.5, DK, r=1)
    for i, (x, w, c) in enumerate(((7, 20, MD), (7, 32, LN), (11, 24, BAND), (11, 28, LN), (7, 12, MD))): d.poly([(x, 15+i*4.2), (x+w, 15+i*4.2)], line=c, lw=3)
    d.poly([(20,36),(18,42),(34,42),(32,36)], fill=LN, closed=True)
    d.arrow(76, 20, 53, 20, MD, 2); d.arrow(74, 20, 97, 20, MD, 2); d.text(55, 14.5, 40, "SSH", DK, 13, 1); d.text(55, 26, 40, "clave ed25519", GR, 10)
    for y in (3, 15.5, 28):
        d.box(100, y, 48, 10.5, BAND if y != 15.5 else LT, MD, r=1.2, lw=1.5)
        d.dot(106, y+5.25, 1.3, DK); d.dot(111, y+5.25, 1.3, MD); d.poly([(122,y+5.25),(143,y+5.25)], line=DK, lw=2)
    d.text(2, 46.5, 48, "VS Code", DK, 11, 1); d.text(100, 43.5, 48, "lorca.umh.es", DK, 11, 1, mono=1)
    return d.out()
def supervisor():      # supervisor y tres procesos
    d = D(); d.box(52, 2, 46, 12, DK, t="supervisor", sz=13)
    for x, t, f, l, c in ((4, "sensor", BAND, MD, DK), (54, "control", "FFFFFF", DK, DK), (104, "alarma", BAND, MD, DK)):
        d.box(x, 35, 42, 12, f, l, t, c, 12, dash="dash" if t == "control" else None, lw=1.75)
    d.arrow(60, 14, 27, 34.5, DK, 1.75); d.arrow(90, 14, 123, 34.5, DK, 1.75)
    d.arrow(69, 14, 69, 34.5, DK, 1.75); d.arrow(81, 35, 81, 14.5, MD, 1.75, "dash")
    d.text(19, 21, 22, "fork()", MD, 10.5, 1, mono=1); d.text(48, 24.5, 19, "relanza", GR, 10); d.text(82.5, 27.5, 21, "SIGCHLD", MD, 10.5, 1, "left", 1)
    return d.out()
def deposito():      # depósito con niveles, entrada y válvula
    d = D(); x0, x1, y0, y1 = 50, 98, 7, 46
    d.box(x0, 24, x1-x0, y1-24, BAND, prst="rect")
    d.poly([(x0,y0),(x0,y1),(x1,y1),(x1,y0)], line=DK, lw=3)
    d.poly([(22,3),(60,3),(60,7)], line=DK, lw=4); d.arrow(60, 8, 60, 22, MD, 2.25)
    for y, t, c in ((12, "peligro", DK), (18.5, "umbral", MD), (33, "umbral bajo", GR)):
        d.poly([(x0,y),(x1+3,y)], line=c, lw=1.5, dash="dash"); d.text(x1+5, y, 36, t, c, 11, 1, "left")
    d.poly([(x1,43),(130,43)], line=DK, lw=4); d.poly([(110,39.5),(110,46.5),(118,39.5),(118,46.5)], fill=MD, closed=True); d.arrow(130, 43, 146, 43, MD, 2.25)
    d.box(4, 26, 26, 13, DK, t="control", sz=12); d.arrow(x0, 32.5, 31, 32.5, DK, 1.75); d.text(31, 29, 18, "V(t)", DK, 11, 1)
    return d.out()
def respuesta_deposito():      # datos medidos por deposito_rt: volumen y válvula
    d = D(); R = [{k: float(v) for k, v in q.items()} for q in csv.DictReader(open(CSV_DEP))]
    x0, x1, base = 12, 144, 45; tm = R[-1]["t"]; X = lambda t: x0+(x1-x0)*t/tm; Y = lambda v: base-40*v/15
    i = 0
    while i < len(R):
        if R[i]["valvula"]:
            j = i
            while j+1 < len(R) and R[j+1]["valvula"]: j += 1
            d.box(X(R[i]["t"]), 3, max(X(R[j]["t"])-X(R[i]["t"]), .5), base-3, LT, prst="rect"); i = j
        i += 1
    for v, c in ((14, DK), (10, MD), (6, GR)): d.poly([(x0,Y(v)),(x1,Y(v))], line=c, lw=1, dash="dash")
    d.poly([(X(q["t"]),Y(q["volumen"])) for q in R], line=MD, lw=2.5)
    d.arrow(x0, base, 150, base); d.poly([(x0,2),(x0,base)], line=DK); d.text(0, 24, 10, "V", MD, 13, 1); d.text(140, 48.5, 10, "t", DK, 11, 1)
    return d.out()
CSV_DEP = os.environ.get("CSV_DEP") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "../practica_deposito/solucion/datos/base.csv")

TEMAS = [
 ("Introducción a los Sistemas de Control en Tiempo Real", "Definición, clasificación, estructura y soporte para tiempo real", respuesta, "Respuesta muestreada de un sistema de control"),
 ("Procesos y Threads", "Multitarea, estados, bloque de control,|cambio de contexto y modelos de threads", t2, "Proceso con un thread y proceso con varios threads"),
 ("Funciones POSIX (I): Procesos", "fork, exit, wait, exec y señales", t3, "Ciclo fork, exec, exit y wait"),
 ("Planificación de Procesos", "Criterios, algoritmos clásicos y planificación de tareas de tiempo real", t4, "Cronograma Rate Monotonic de tres tareas periódicas"),
 ("Funciones POSIX (II): Threads", "Creación, terminación, espera, cancelación y atributos de los pthreads", t5, "Creación y espera de threads"),
 ("Funciones POSIX (III):|Planificación en Unix", "Políticas SCHED_FIFO, SCHED_RR y SCHED_OTHER para procesos y threads", t6, "Colas por prioridad y despacho a la CPU"),
 ("Sincronización y Comunicación de Procesos", "Condiciones de carrera, sección crítica, semáforos,|interbloqueo y paso de mensajes", t7, "Productor y consumidor con buffer circular"),
 ("Funciones POSIX (IV):|Mutex y Semáforos", "Exclusión mutua, variables condicionales,|semáforos nombrados y no nombrados", t8, "Exclusión mutua entre dos threads con un semáforo"),
 ("Relojes en Tiempo Real", "El tiempo, los relojes reales, las escalas de tiempo y los requisitos temporales", t9, "Reloj y su deriva respecto al tiempo real"),
 ("Funciones POSIX (V):|Relojes POSIX", "Relojes, medida de tiempos, retardos, límites temporales y temporizadores", t10, "Cuenta atrás de un temporizador periódico"),
]
DOS_LINEAS = {2, 7, 8}   # subtítulos que ocupan dos líneas: se compensa para que el autor no se mueva
EJ = "Temas 1 a 10: concurrencia, planificación y relojes con POSIX"
PORTADAS = [(f"SCTR_T{n:02d}", f"Tema {n}", *t, f"SCTR Tema {n}. {t[0]}") for n, t in enumerate(TEMAS, 1)] + [
 ("SCTR_Ejercicios", "Colección de ejercicios", "Ejercicios propuestos", EJ, lambda: ejercicios(False), "Ejercicios propuestos de los diez temas", "SCTR. Colección de ejercicios"),
 ("SCTR_Ejercicios_Resueltos", "Colección de ejercicios", "Ejercicios resueltos", EJ, lambda: ejercicios(True), "Ejercicios resueltos de los diez temas", "SCTR. Colección de ejercicios resueltos"),
 ("SCTR_Practica_PID_Enunciado", "Práctica de laboratorio · Enunciado", "Control PID de un motor|de CC simulado", "Regulador PID discreto con anti-windup sobre threads POSIX periódicos", lazo_pid, "Lazo de control PID del motor", "SCTR. Práctica PID. Enunciado"),
 ("SCTR_Practica_PID_Solucion", "Práctica de laboratorio · Solución", "Control PID de un motor|de CC simulado", "Solución: código, diseño del regulador, resultados medidos y respuestas", respuesta_pid, "Respuesta medida: velocidad y tensión del motor", "SCTR. Práctica PID. Solución"),
 ("SCTR_Practica_Lorca_Enunciado", "Práctica de laboratorio · Enunciado", "Entorno de trabajo:|VS Code y el servidor lorca", "Conexión SSH, compilación, depuración y procesos en un servidor remoto", lorca, "Conexión entre VS Code y el servidor lorca", "SCTR. Práctica de entorno de trabajo. Enunciado"),
 ("SCTR_Practica_Lorca_Solucion", "Práctica de laboratorio · Solución", "Entorno de trabajo:|VS Code y el servidor lorca", "Solución: programas corregidos, salidas y respuestas", lorca, "Conexión entre VS Code y el servidor lorca", "SCTR. Práctica de entorno de trabajo. Solución"),
 ("SCTR_Practica_Procesos_Enunciado", "Práctica de laboratorio · Enunciado", "Creación y manejo|de procesos", "fork, exec, wait, señales y un supervisor de procesos de control", supervisor, "Supervisor con tres procesos hijos", "SCTR. Práctica de procesos. Enunciado"),
 ("SCTR_Practica_Procesos_Solucion", "Práctica de laboratorio · Solución", "Creación y manejo|de procesos", "Solución: código, salidas y respuestas", supervisor, "Supervisor con tres procesos hijos", "SCTR. Práctica de procesos. Solución"),
 ("SCTR_Practica_Deposito_Enunciado", "Práctica de laboratorio · Enunciado", "Control todo/nada de un|depósito con pthreads", "Threads periódicos, exclusión mutua, histéresis y alarma por evento", deposito, "Depósito con control todo/nada", "SCTR. Práctica del depósito. Enunciado"),
 ("SCTR_Practica_Deposito_Solucion", "Práctica de laboratorio · Solución", "Control todo/nada de un|depósito con pthreads", "Solución: código, resultados medidos y respuestas", respuesta_deposito, "Volumen medido y estado de la válvula", "SCTR. Práctica del depósito. Solución"),
]
INDUSTRIAL = ("SCTR_Practica_Lorca", "SCTR_Practica_Procesos", "SCTR_Practica_Deposito")   # nombre oficial del grado, como en los guiones de prácticas
def main(src, outdir):
    zi = zipfile.ZipFile(src); base = zi.read("word/document.xml").decode()
    for num, (nombre, kicker, titulo, sub, fig, alt, doctit) in enumerate(PORTADAS, 1):
        _id[0] = 100
        deco = (bracket(21.5, 70, 7, 76, 1.7, DK, True, "Corchete izquierdo") + bracket(181.5, 61, 7, 76, 1.7, MD, False, "Corchete derecho") + group(30, 174, 150, 50, fig(), alt))
        deco = deco.replace(chr(98)+"ehindDoc=\"1\"", "behindDoc=\"0\"", 1)
        body = (
         par(deco + run("SISTEMAS DE CONTROL EN TIEMPO REAL",14,MD,b=1,sp=20), 20) +
         par(run("4.º curso · Grado en Ingeniería Electrónica y Automática" + (" Industrial" if nombre.startswith(INDUSTRIAL) else ""),12,GR), 18, after=2055,
             bdr=f'<w:pBdr><w:bottom w:val="single" w:sz="12" w:space="8" w:color="{MD}"/></w:pBdr>') +
         f'<w:tbl><w:tblPr><w:tblW w:w="{T(164)}" w:type="dxa"/><w:tblInd w:w="-{T(18)}" w:type="dxa"/><w:tblLayout w:type="fixed"/><w:tblCellMar><w:left w:w="{T(18)}" w:type="dxa"/><w:right w:w="100" w:type="dxa"/></w:tblCellMar></w:tblPr>'
         f'<w:tblGrid><w:gridCol w:w="{T(164)}"/></w:tblGrid><w:tr><w:trPr><w:trHeight w:val="{T(60)}" w:hRule="exact"/></w:trPr><w:tc><w:tcPr><w:tcW w:w="{T(164)}" w:type="dxa"/><w:shd w:val="clear" w:color="auto" w:fill="{BAND}"/><w:vAlign w:val="center"/></w:tcPr>'
         + par(run(kicker,20,DK), 26, after=80) + par(run(titulo,30,DK,b=1), 36) + '</w:tc></w:tr></w:tbl>' +
         par(run(sub,13,GR,i=1), 18, before=T(13)) +
         par(run("Rafael Puerto",12,BK,b=1)+run(" (r.puerto@umh.es)",12,GR), 17, before=T(236-157.4)-(360 if num in DOS_LINEAS else 0)) +
         par(run("Departamento de Ingeniería de Sistemas y Automática",12,GR), 17) +
         par(run("Universidad Miguel Hernández",12,GR), 17) +
         par(run("Contenido generado con IA · Revisado por el autor",9,GR,i=1), 12, before=T(6),
             bdr=f'<w:pBdr><w:top w:val="single" w:sz="4" w:space="6" w:color="{LN}"/></w:pBdr>', jc='<w:jc w:val="center"/>'))

        a = base.index("<w:body>")+8
        brk = base.rindex("<w:p ", 0, base.rindex('<w:br w:type="page"/>'))
        xml = base[:a] + body + base[brk:]
        with zipfile.ZipFile(os.path.join(outdir, f"{nombre}_Portada.docx"), "w", zipfile.ZIP_DEFLATED) as zo:
            for it in zi.infolist():
                d = zi.read(it.filename)
                if it.filename == "word/document.xml": d = xml
                elif it.filename == "docProps/core.xml": d = d.decode().replace("<dc:title></dc:title>", f"<dc:title>{doctit.replace("|", " ")}</dc:title>")
                zo.writestr(it.filename, d)

if __name__ == "__main__":
    main(*sys.argv[1:3])
