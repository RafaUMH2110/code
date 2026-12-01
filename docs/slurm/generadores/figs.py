import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle
plt.rcParams["font.family"] = ["Carlito", "DejaVu Sans"]
NAVY="#1F3A5F"; BLUE="#2E6DA4"; LB="#DCEAF6"; TEAL="#1D7A6E"; LT="#D8EFEA"
AMB="#B7791F"; LA="#FCEFD3"; GR="#5F6B76"; LG="#EEF1F4"; RED="#A63D40"; LR="#F6DEDF"; W="#FFFFFF"

def canvas(h, w=6.5):
    fig = plt.figure(figsize=(w, h)); ax = fig.add_axes([0,0,1,1])
    ax.set_xlim(0, w*100); ax.set_ylim(0, h*100); ax.axis("off")
    return fig, ax

def box(ax,x,y,w,h,title,sub=None,fc=LB,ec=BLUE,ts=10.5,ss=8.5,tc=NAVY):
    ax.add_patch(FancyBboxPatch((x,y),w,h,boxstyle="round,pad=0,rounding_size=7",fc=fc,ec=ec,lw=1.2))
    if sub:
        n = sub.count("\n")+1
        ax.text(x+w/2,y+h-13,title,ha="center",va="center",fontsize=ts,fontweight="bold",color=tc)
        ax.text(x+w/2,y+(h-22)/2,sub,ha="center",va="center",fontsize=ss,color="#222222",linespacing=1.25)
    else:
        ax.text(x+w/2,y+h/2,title,ha="center",va="center",fontsize=ts,fontweight="bold",color=tc,linespacing=1.2)

def arrow(ax,a,b,color=GR,style="-|>",ls="-",rad=0):
    ax.annotate("",xy=b,xytext=a,arrowprops=dict(arrowstyle=style,color=color,lw=1.2,ls=ls,
                shrinkA=0,shrinkB=0,connectionstyle=f"arc3,rad={rad}",mutation_scale=11))

def label(ax,x,y,t,s=8.5,c=GR,**k):
    ax.text(x,y,t,ha=k.pop("ha","center"),va="center",fontsize=s,color=c,**k)

def save(fig,name):
    fig.savefig(f"/home/claude/slurm/fig/{name}.png",dpi=220); plt.close(fig)

# 1 Visión general del clúster
fig,ax=canvas(3.3)
for i,u in enumerate(["Usuario A","Usuario B","Usuario C"]):
    box(ax,8,232-i*68,92,46,u,fc=LG,ec=GR,ts=10)
    arrow(ax,(100,255-i*68),(150,187))
label(ax,126,260,"SSH",9)
box(ax,152,150,108,76,"Nodo de acceso","(login)\nsbatch, squeue…",fc=LA,ec=AMB)
box(ax,305,150,108,76,"SLURM","cola, recursos\ny planificación",fc=LB,ec=BLUE)
arrow(ax,(260,188),(305,188))
ax.add_patch(FancyBboxPatch((462,78),180,230,boxstyle="round,pad=0,rounding_size=9",fc="none",ec=TEAL,lw=1.1,ls="--"))
label(ax,552,294,"Nodos de cómputo",10,TEAL,fontweight="bold")
for i,(n,s) in enumerate([("nodo01","CPU + RAM"),("nodo02","CPU + RAM"),("nodo03","CPU + RAM + GPU")]):
    box(ax,478,218-i*66,148,52,n,s,fc=LT,ec=TEAL,ts=10)
    arrow(ax,(413,188),(478,244-i*66))
box(ax,152,14,490,40,"Almacenamiento compartido (NFS, Lustre, BeeGFS…)",fc=LG,ec=GR,ts=10)
arrow(ax,(206,150),(206,54),style="<|-|>")
arrow(ax,(552,78),(552,54),style="<|-|>")
save(fig,"f1_cluster")

# 2 Arquitectura
fig,ax=canvas(3.7)
box(ax,10,288,170,66,"Aplicaciones y web","clientes HTTP",fc=LG,ec=GR,ss=9.5)
box(ax,205,288,435,66,"Órdenes de usuario y administración",
    "sbatch · srun · salloc · squeue · sinfo · scancel · sacct · scontrol · sacctmgr",fc=LA,ec=AMB,ss=9.5)
box(ax,10,150,170,78,"slurmrestd","API REST\n(opcional)",fc=LG,ec=GR)
box(ax,240,150,170,78,"slurmctld","controlador central\n(admite respaldo)",fc=LB,ec=BLUE)
box(ax,470,150,170,78,"slurmdbd","contabilidad\n(opcional)",fc=LG,ec=GR)
arrow(ax,(325,288),(325,228),style="<|-|>")
arrow(ax,(95,288),(95,228),style="<|-|>",ls="--"); label(ax,135,258,"HTTP / JSON")
arrow(ax,(555,288),(555,228),style="<|-|>",ls="--"); label(ax,603,258,"sacct\nsacctmgr")
arrow(ax,(180,189),(240,189),style="<|-|>")
arrow(ax,(410,189),(470,189),style="<|-|>")
box(ax,505,66,100,44,"Base de datos",fc=W,ec=GR,ts=9.5)
arrow(ax,(555,150),(555,110),style="<|-|>")
for i,x in enumerate([15,160,305]):
    box(ax,x,10,130,62,"slurmd",f"nodo de cómputo {i+1}",fc=LT,ec=TEAL)
    arrow(ax,(325,150),(x+65,72),style="<|-|>")
label(ax,545,32,"… un slurmd\npor cada nodo",9.5,TEAL)
save(fig,"f2_arquitectura")

# 3 Jerarquía de recursos y de trabajo
fig,ax=canvas(3.0)
label(ax,160,288,"Lo que ofrece el clúster",11,NAVY,fontweight="bold")
label(ax,490,288,"Lo que pide el usuario",11,NAVY,fontweight="bold")
L=[("Clúster","conjunto de nodos"),("Partición","grupo lógico de nodos (cola)"),("Nodo","un servidor: CPU, RAM, GPU"),("CPU","núcleo o hilo de hardware")]
R=[("Trabajo (job)","reserva de recursos"),("Paso (job step)","cada lanzamiento con srun"),("Tarea (task)","un proceso"),("CPU por tarea","para los hilos del proceso")]
for i,((a,b),(c,d)) in enumerate(zip(L,R)):
    y=218-i*69; ind=i*16
    box(ax,14+ind,y,292-2*ind,48,a,b,fc=LT,ec=TEAL,ts=12.5,ss=10.5)
    box(ax,344+ind,y,292-2*ind,48,c,d,fc=LB,ec=BLUE,ts=12.5,ss=10.5)
    if i<3:
        arrow(ax,(160,y),(160,y-21)); arrow(ax,(490,y),(490,y-21))
save(fig,"f3_jerarquia")

# 4 Ciclo de vida
fig,ax=canvas(2.75)
box(ax,6,160,92,50,"sbatch","envío",fc=LA,ec=AMB)
box(ax,136,160,102,50,"PENDING","PD · en cola",fc=LG,ec=GR)
box(ax,274,160,114,50,"CONFIGURING","CF · preparación",fc=LB,ec=BLUE,ts=9.5)
box(ax,424,160,94,50,"RUNNING","R · en marcha",fc=LB,ec=BLUE)
box(ax,552,160,92,50,"COMPLETING","CG · cierre",fc=LB,ec=BLUE,ts=9.5)
for a,b in [(98,136),(238,274),(388,424),(518,552)]: arrow(ax,(a,185),(b,185))
fin=[("COMPLETED","CD · código 0",LT,TEAL),("FAILED","F · código ≠ 0",LR,RED),("TIMEOUT","TO · sin tiempo",LR,RED),("OUT_OF_MEMORY","OOM · sin memoria",LR,RED),("CANCELLED","CA · scancel",LG,GR)]
ax.plot([598,598],[160,106],color=GR,lw=1.2); ax.plot([68,598],[106,106],color=GR,lw=1.2)
for i,(a,b,f,e) in enumerate(fin):
    x=8+i*129; box(ax,x,28,120,50,a,b,fc=f,ec=e,ts=9.5)
    arrow(ax,(x+60,106),(x+60,78))
label(ax,325,126,"Estado final",9.5)
label(ax,325,252,"scancel puede cancelar un trabajo tanto pendiente como en ejecución",9.5,RED)
save(fig,"f4_estados")

# 5 Backfill
fig,axs=plt.subplots(2,1,figsize=(6.5,3.9),sharex=True)
def bar(ax,n0,nn,t0,d,txt,c,e):
    ax.add_patch(Rectangle((t0,n0),d,nn,fc=c,ec=e,lw=1.3))
    ax.text(t0+d/2,n0+nn/2,txt,ha="center",va="center",fontsize=10,color=NAVY,fontweight="bold")
for ax,title,tc in [(axs[0],"Sin backfill: C espera detrás de B (fin a las 9 h)",0),(axs[1],"Con backfill: C aprovecha el hueco sin retrasar a B (fin a las 6 h)",1)]:
    bar(ax,0,2,0,4,"A · 2 nodos · 4 h",LG,GR)
    bar(ax,0,4,4,2,"B · 4 nodos\n2 h",LB,BLUE)
    bar(ax,2,2,0 if tc else 6,3,"C · 2 nodos · 3 h",LA,AMB)
    if not tc:
        ax.text(2,3,"nodos ociosos",ha="center",va="center",fontsize=9.5,color=RED,style="italic")
    ax.set_xlim(0,9.2); ax.set_ylim(0,4); ax.set_yticks([.5,1.5,2.5,3.5],["nodo1","nodo2","nodo3","nodo4"],fontsize=9)
    ax.set_title(title,fontsize=10.5,color=NAVY,loc="left"); ax.tick_params(length=0)
    for s in ("top","right"): ax.spines[s].set_visible(False)
axs[1].set_xticks(range(10)); axs[1].set_xlabel("Tiempo (horas)",fontsize=9.5); axs[1].tick_params(axis="x",labelsize=9)
fig.tight_layout(h_pad=1.2); save(fig,"f5_backfill")

# 6 Flujo array + dependencia
fig,ax=canvas(2.6)
box(ax,10,102,140,56,"flujo.sh","envía los dos trabajos",fc=LA,ec=AMB)
ax.add_patch(FancyBboxPatch((196,30),250,214,boxstyle="round,pad=0,rounding_size=9",fc="none",ec=BLUE,lw=1.1,ls="--"))
label(ax,321,230,"pi_array.sh  (--array=1-10%4)",10,BLUE,fontweight="bold")
for k in range(10):
    r,c=divmod(k,4); box(ax,210+c*57,166-r*56,50,40,str(k+1),fc=LB,ec=BLUE,ts=11)
label(ax,382,74,"máx. 4\na la vez",9.5,BLUE)
box(ax,504,102,136,56,"resumen.sh","calcula la media",fc=LT,ec=TEAL)
arrow(ax,(150,130),(196,130)); arrow(ax,(446,130),(504,130))
label(ax,475,150,"afterok",9.5,NAVY,fontweight="bold")
label(ax,321,12,"resumen.sh solo arranca si todas las tareas del array terminan con éxito",9.5)
save(fig,"f6_flujo")
