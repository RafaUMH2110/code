#!/bin/bash
# Alta de la estructura de cuentas y de los límites de un curso.
# Ejecutar como root o SlurmUser en el nodo del controlador.
set -euo pipefail
CLUSTER=aula

# 1) Jerarquía de cuentas: departamento -> asignaturas.
sacctmgr -i add account isa        Cluster=$CLUSTER Description="Ing. Sistemas y Automática"
sacctmgr -i add account arp        Cluster=$CLUSTER Parent=isa Description="Automatización y Robotización"
sacctmgr -i add account tecnomoda  Cluster=$CLUSTER Parent=isa Description="Tecnología en Moda"

# 2) Alumnos, con su cuenta por defecto. Las "shares" reparten el clúster:
#    con 100 y 50, la primera cuenta aspira al doble de uso que la segunda.
sacctmgr -i add user alu01,alu02,alu03 Account=arp DefaultAccount=arp
sacctmgr -i modify account arp       set Fairshare=100
sacctmgr -i modify account tecnomoda set Fairshare=50

# 3) QOS de prácticas: trabajos cortos, pocos a la vez y prioridad baja.
sacctmgr -i add qos practicas \
    Priority=10 MaxWall=04:00:00 MaxTRESPerUser=cpu=32,gres/gpu=1 \
    MaxJobsPerUser=4 MaxSubmitJobsPerUser=50 Flags=DenyOnLimit

# 4) QOS de proyecto: más recursos y un presupuesto que se agota.
sacctmgr -i add qos proyecto Priority=100 MaxWall=2-00:00:00 \
    GrpTRESMins=cpu=50000,gres/gpu=2000 UsageFactor=1.0

sacctmgr -i modify account arp set QOS=practicas DefaultQOS=practicas
sacctmgr -i modify account tecnomoda set QOS=practicas,proyecto DefaultQOS=practicas

# 5) Comprobación.
sacctmgr show assoc Cluster=$CLUSTER format=Account,User,Share,QOS,MaxJobs,MaxWall tree
sacctmgr show qos format=Name,Priority,MaxWall,MaxTRESPU,GrpTRESMins,Flags
