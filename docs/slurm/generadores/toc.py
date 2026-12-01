import json, re, subprocess
t = subprocess.check_output(['pdftotext','-layout','slurm-avanzado.pdf','-']).decode().split('\f')
titles = [l[2:].strip() for l in open('slurm-avanzado.md') if re.match(r'^# \d', l)]
res = {}
for ti in titles:
    for n, p in enumerate(t[1:], 2):
        if any(l.strip() == ti for l in p.splitlines()):
            res[ti] = n; break
json.dump(res, open('toc.json','w'), ensure_ascii=False)
print(len(res), 'de', len(titles))
