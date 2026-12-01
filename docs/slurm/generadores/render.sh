set -e
node md2docx.js slurm-avanzado.md slurm-avanzado.docx "${1:-toc.json}"
zip -d slurm-avanzado.docx '*/' >/dev/null || true
python /root/.claude/skills/synced/5b6a77f1-64ec-4a37-b6a8-6547ae4d7046_13b1fca2-7c15-49fd-a5b2-67acf760d4c8/docx/scripts/office/soffice.py --headless --convert-to pdf slurm-avanzado.docx >/dev/null
