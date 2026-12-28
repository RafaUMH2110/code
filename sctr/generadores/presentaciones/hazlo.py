import sys, importlib, glob, os
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.join(os.path.dirname(os.path.abspath(__file__)), "mod"), os.path.join(os.path.dirname(os.path.abspath(__file__)), "temas")]
import pptlib, arreglos
ORIG, OUT = os.environ.get("ORIG", "orig"), os.environ.get("OUT", "out")
F = {"t01": "T01", "t02": "T02", "t03": "T03", "t04": "T04", "t05": "T05", "t06": "T06", "t07": "T07", "t08m": "T08*Mutex", "t08s": "T08*Sem", "t09": "T09", "t10": "T10"}
for m in sys.argv[1:] or F:
    f = glob.glob(f"{ORIG}/SCTR_{F[m]}*.pptx")[0]; q = pptlib.Presenta(f)
    importlib.import_module(m).hacer(q); arreglos.aplica(q.p); q.guarda(os.path.join(OUT, os.path.basename(f)))
