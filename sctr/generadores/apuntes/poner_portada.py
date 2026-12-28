# Uso: python3 poner_portada.py apuntes.docx portada.docx salida.docx
# Sustituye la portada de unos apuntes (todo lo anterior al índice) por la de portada.docx.
# La portada queda en su propia sección, con sus márgenes y sin encabezado; el resto no cambia.
# Se puede repetir sobre unos apuntes que ya tengan la portada nueva.
import re, sys, zipfile
doc, cover, out = sys.argv[1:4]
P = re.compile(r"<w:p[ >](?:(?!<w:p[ >]).)*?</w:p>", re.S)

def body_start(x): return re.search(r"<w:body>", x).end()

c = zipfile.ZipFile(cover).read("word/document.xml").decode()
brk = c.rindex('<w:br w:type="page"/>')
ini = max(c.rfind("<w:p>", 0, brk), c.rfind("<w:p ", 0, brk))
sect = re.search(r"<w:sectPr.*?</w:sectPr>", c[brk:], re.S).group(0)
new = c[body_start(c):ini]
k = new.rindex("</w:pPr>")                      # último párrafo: lleva el fin de sección
assert "<w:p>" not in new[k:] and "<w:p " not in new[k:], "el último párrafo de la portada no tiene pPr"
new = new[:k] + sect + new[k:]

zi = zipfile.ZipFile(doc)
x = zi.read("word/document.xml").decode()
m = re.search(r'<w:p(?: [^>]*)?><w:pPr><w:pStyle w:val="IndiceTitulo"/>', x)
assert m, "no se encuentra el título del índice"
x = x[:body_start(x)] + new + x[m.start():]
i = x.rindex("<w:sectPr")                        # en la 2.ª sección, el encabezado sale desde el índice
x = x[:i] + x[i:].replace("<w:titlePg/>", "")
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zo:
    for it in zi.infolist():
        if not it.filename.endswith("/"):
            zo.writestr(it.filename, x if it.filename == "word/document.xml" else zi.read(it.filename))
