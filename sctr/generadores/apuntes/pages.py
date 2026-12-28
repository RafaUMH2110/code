import json, subprocess, sys, re
pdf, heads, out = sys.argv[1:4]
heads = json.load(open(heads))
n = int(re.search(r"Pages:\s+(\d+)", subprocess.run(["pdfinfo", pdf], capture_output=True, text=True).stdout).group(1))
norm = lambda s: re.sub(r"\s+", " ", s).strip()
texts = [norm(subprocess.run(["pdftotext", "-f", str(p), "-l", str(p), "-layout", pdf, "-"], capture_output=True, text=True).stdout) for p in range(1, n + 1)]
res = {}
start = 3  # tras portada e índice (búsqueda desde la página 3 en adelante)
for h in heads:
    key = norm(h)[:40]
    for p in range(start, n + 1):
        if key in texts[p - 1]:
            res[h] = p; start = p; break
    else:
        res[h] = None
        print("NO ENCONTRADO:", h, file=sys.stderr)
json.dump(res, open(out, "w"), ensure_ascii=False)
