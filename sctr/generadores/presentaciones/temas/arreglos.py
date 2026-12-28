"""Retoques a los diagramas nativos de las diapositivas originales (se aplican al regenerar)."""
import copy
from pptx.util import Inches
from pptx.enum.shapes import MSO_CONNECTOR
from pptx.oxml.ns import qn


def diapositiva(prs, titulo):
    for s in prs.slides:
        if any(h.is_placeholder and h.has_text_frame and h.text_frame.text == titulo for h in s.shapes):
            return s
    return None


def forma(s, ident):
    return next(h for h in s.shapes if h.shape_id == ident)


def doble(s, x1, y1, x2, y2, como):
    c = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    c.line.color.rgb = como; c.line.width = 15875
    ln = c.line._get_or_add_ln()
    for extremo in ("a:headEnd", "a:tailEnd"):
        e = ln.makeelement(qn(extremo), {"type": "triangle", "w": "sm", "len": "sm"}); ln.append(e)


def aplica(prs):
    from pptx.dml.color import RGBColor
    s = diapositiva(prs, "Zombies y huérfanos")
    if s:   # el cronograma del huérfano invadía el título y la línea cruzaba el rótulo
        for i in (21, 22): forma(s, i).top = Inches(1.1); forma(s, i).height = Inches(0.38)
        for i in (19, 20): forma(s, i).top = Inches(1.62)
        forma(s, 23).top = Inches(1.5); forma(s, 23).height = Inches(0.8)
    s = diapositiva(prs, "SCHED_FIFO y SCHED_RR")
    if s:   # tramo demasiado estrecho para llevar letra
        for r in (r for p in forma(s, 30).text_frame.paragraphs for r in p.runs): r.text = ""
    s = diapositiva(prs, "Secuenciación de tareas")
    if s:   # el rótulo «post» quedaba atravesado por su flecha
        forma(s, 17).left = Inches(5.45); forma(s, 17).top = Inches(2.95)
    s = diapositiva(prs, "El reloj ideal")
    if s:   # ∇ y Δ sueltas: ahora acotan un salto y un escalón
        nab, dlt = forma(s, 25), forma(s, 24)
        nab.left, nab.top, nab.width = Inches(4.36), Inches(2.06), Inches(0.4)
        dlt.left, dlt.top, dlt.width = Inches(3.17), Inches(2.9), Inches(0.4)
        doble(s, 4.32, 2.02, 4.32, 2.40, RGBColor(0x1F, 0x4E, 0x79))
        doble(s, 3.10, 2.90, 3.65, 2.90, RGBColor(0xC5, 0x5A, 0x11))
