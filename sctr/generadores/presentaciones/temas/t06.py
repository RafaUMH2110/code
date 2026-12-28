from pptlib import *
def hacer(q):
    q.d(4, "Una cola por cada prioridad", [
        FIG("t6_colas", "Colas de tareas por nivel de prioridad; se ejecuta la primera de la cola no vacía más alta", 1.55),
        TAB([["Suceso", "Posición en su cola"],
             ["Pasa de suspendida a preparada", "Al **final**"],
             ["La expulsa otra más prioritaria", "Se queda al **principio**: continuará en cuanto pueda"],
             ["Llama a `sched_yield` o agota el cuanto (RR)", "Al final"],
             ["Expulsada a mitad de cuanto (RR)", "Al principio, y conserva el cuanto que le queda"]], [1.2, 1.5], 12.5)],
        """Elegir la siguiente tarea cuesta siempre lo mismo, haya las que haya: es lo que se espera de un planificador determinista. Las reglas de la tabla son la clave para resolver los ejercicios de cronogramas. La diferencia más importante, y la que más se olvida, es que una tarea expulsada vuelve al principio de su cola y una que se ha suspendido, al final.""")
    q.d(4, "Problema resuelto: predecir un cronograma", [
        TAB([["Proceso", "Política", "Prioridad", "Llega (ms)", "CPU (ms)"], ["A", "Tiempo real", "10", "0", "200"], ["B", "Tiempo real", "10", "50", "150"],
             ["C", "Tiempo real", "**20**", "120", "60"], ["D", "`SCHED_OTHER`", "0", "0", "100"]], [.9, 1.5, 1, 1, 1], 12.5),
        TAB([["Política", "Orden de ejecución (ms)", "Fin A, B, C, D"],
             ["`SCHED_FIFO`", "A 0-120 · **C 120-180** · A 180-260 · B 260-410 · D 410-510", "260, 410, 180, 510"],
             ["`SCHED_RR`", "A 0-100 · B 100-120 · **C 120-180** · B 180-260 · A 260-360 · B 360-410 · D 410-510", "360, 410, 180, 510"]], [1.2, 3.8, 1.5], 12.5),
        UL(["C expulsa a quien esté y termina igual con las dos políticas",
            "RR retrasa el final de A 100 ms y **no adelanta** el de B: repartir no crea capacidad",
            "D solo ejecuta cuando no queda ninguna tarea de tiempo real preparada"], 13)],
        """Una sola CPU y cuanto de RR de 100 ms. Plantear el problema, dejar unos minutos y resolverlo en la pizarra. Con RR, al llegar C en t = 120, B conserva los 80 ms de cuanto que le quedaban y vuelve al principio de su cola: por eso continúa B y no A. No se tiene en cuenta la reserva del 5 % para tareas normales.""")
    q.d(4, "¿FIFO o RR? ¿Y qué hace SCHED_OTHER?", [
        CARDS(CARD("F", "SCHED_FIFO", "La elección normal: con prioridades RM todas distintas, FIFO y RR se comportan **igual**."),
              CARD("R", "SCHED_RR", "Solo si varias tareas de igual importancia, con cálculos largos, deben avanzar a la vez."),
              CARD("O", "SCHED_OTHER", "Reparto **equitativo** según `nice` (−20 a 19). Pantalla, disco y red.")),
        TAB([["Con RR, n tareas y cuanto q", "Espera entre turnos: hasta (n − 1) · q"], ["3 tareas, q = 100 ms", "**200 ms**: inaceptable en casi cualquier lazo"]], [1.2, 1.7], 13.5),
        CARDS(CARD("!", "nice no es una prioridad de tiempo real", "Con `nice` −20 solo se recibe más parte del reparto. Una tarea `SCHED_FIFO` de prioridad **1** la expulsa igualmente."))],
        """No conviene resolver con RR la falta de criterio para asignar prioridades. Cada unidad de nice cambia el peso en un factor aproximado de 1,25: entre dos tareas con nice 0 y 5, la primera recibe unas tres veces más CPU. Linux ofrece también SCHED_BATCH y SCHED_IDLE.""")
    q.d(7, "Planificar desde la consola", [
        TAB([["Orden", "Efecto"],
             ["`chrt -m`", "Rangos de prioridad de cada política"],
             ["`sudo chrt -f 80 ./control`", "Lanza con `SCHED_FIFO` y prioridad 80"],
             ["`sudo chrt -r -p 50 1234`", "Pasa el proceso 1234 a `SCHED_RR`, prioridad 50"],
             ["`taskset -c 2 ./control`", "Lo limita a la CPU 2"],
             ["`ps -eLo pid,tid,cls,rtprio,comm`", "Política (FF, RR, TS) y prioridad de cada thread"]], [1.2, 1.5], 13),
        CODE("""
# /etc/security/limits.conf : permisos sin ser root (en la siguiente sesión)
@realtime   -   rtprio    90
@realtime   -   memlock   unlimited""", 12.5, True),
        BAND("No ejecutar el control como root: límites de grupo o setcap cap_sys_nice")],
        """Permite probar políticas sin modificar el programa. En ps y top las prioridades aparecen con otra escala: rtprio coincide con la de POSIX, pero pri y PR no. Alternativa a limits.conf: sudo setcap cap_sys_nice,cap_ipc_lock+ep ./control, que da al ejecutable solo la capacidad necesaria.""")
    q.d(10, "Cómo elegir las prioridades", [
        COLS([1.25, 1], [TAB([["Tarea", "T", "Prioridad"], ["Seguridad (sondeo)", "2 ms", "FIFO **85**"], ["Control de corriente", "5 ms", "FIFO **80**"], ["Control de posición", "10 ms", "FIFO **70**"],
              ["Interrupciones de otros dispositivos", "—", "FIFO 50"], ["Trayectorias", "50 ms", "FIFO 40"], ["Registro e interfaz", "—", "OTHER"]], [2.1, .8, 1.1], 13)],
            [UL(["Orden por **RM o DM**, con huecos para intercalar",
                 "Todas en **un solo sitio** del programa, con nombre",
                 "Evitar la 99: la usan threads del núcleo",
                 "Con PREEMPT_RT, las interrupciones van en threads de prioridad **50**"], 13.5)]),
        CARDS(CARD("!", "Si el lazo espera a un dispositivo", "Debe tener **menos** prioridad que el thread de la interrupción de ese dispositivo, o no recibirá los datos; y más que los demás."))],
        """El análisis del tema 4 da un orden; aquí se traduce a números de 1 a 99. Muchos errores de configuración pasan inadvertidos: conviene que cada thread llame a pthread_getschedparam al arrancar y, si no tiene lo esperado, avise o se niegue a continuar. En los apuntes está la función comprueba_planificacion.""")
    q.d(11, "Por qué hace falta mlockall", [
        COLS([1.35, 1], [TAB([["Primer recorrido de 16 MiB", "Fallos de página", "Tiempo"], ["Sin preparar", "4097", "5,8 ms"], ["Con `mlockall`", "1", "**0,11 ms**"]], [2, 1.2, 1], 13.5, [2]),
              UL(["`malloc` da direcciones, no memoria: se asigna al tocarla por primera vez",
                  "Solo ocurre la primera vez: difícil de encontrar",
                  "Si la página está en disco: milisegundos **por fallo**"], 13.5)],
            [CARDS(CARD(1, "Al principio", "`mlockall(MCL_CURRENT | MCL_FUTURE)`"),
                   CARD(2, "Antes del lazo", "Reservar toda la memoria."),
                   CARD(3, "Dentro del lazo", "Ni `malloc` ni `free`."), n=1)]),
        BAND("Sin preparar, el mismo recorrido es unas 50 veces más lento")],
        """Programa 06_fallos_pagina: recorre por primera vez 4096 páginas de 4 KiB. Con MCL_FUTURE las pilas de los threads también quedan completas en RAM, así que conviene limitar su tamaño (tema 5).""")
    q.d(12, "Qué no hacer dentro del lazo", [
        TAB([["Evitar en el lazo", "Motivo", "Alternativa"],
             ["`malloc`, `free`", "Tiempo variable, fallos de página", "Reservar todo al principio"],
             ["`printf`, escribir en disco", "Puede bloquearse mucho tiempo", "Buffer y thread de registro"],
             ["`pthread_create`, `fork`", "Costosas; pueden fallar", "Crear los threads al arrancar"],
             ["Mutex sin herencia", "Inversión de prioridad", "`PTHREAD_PRIO_INHERIT`"],
             ["Espera activa", "Nadie menos prioritario avanza", "Semáforo o `clock_nanosleep`"],
             ["Iterar hasta converger", "Peor caso desconocido", "Número máximo de iteraciones"]], [1.7, 2, 2], 13),
        BAND("Dentro del lazo solo operaciones con duración acotada"),
        UL(["Y preparar el equipo: PREEMPT_RT, una CPU reservada (`isolcpus`), frecuencia fija y sin estados de bajo consumo"], 13)],
        """Revisar con esta lista el código de la práctica. Los estados de bajo consumo profundos tardan decenas o cientos de microsegundos en abandonarse. Aplicar las medidas de una en una y comprobar el efecto con cyclictest.""")
    q.d(13, "Del análisis a la medida", [
        TAB([["Tarea", "C (ms)", "T (ms)", "Prioridad", "R calculado", "R medido"],
             ["τ1", "2", "10", "30", "2", "2,8"], ["τ2", "5", "20", "20", "7", "8,1"], ["τ3", "10", "50", "10", "19", "**27,2**"]], [1, .9, .9, 1.1, 1.3, 1.2], 13.5),
        P("U = 0,65 y ningún plazo perdido. ¿Por qué se mide más de lo calculado?", 14, DK, True),
        UL(["El modelo ignora la latencia, los cambios de contexto y las interrupciones",
            "En una máquina virtual, el anfitrión puede quitar la CPU durante milisegundos",
            "La menos prioritaria acumula todas las interferencias: es la que más se desvía"], 13.5),
        CARDS(CARD("✓", "Conclusión", "Analizar con el **C medido en el peor caso** más un margen, y comprobar después con carga."),
              CARD("!", "Límite de Linux", "Por defecto, tiempo real usa como mucho el 95 %: al llegar, el núcleo lo **detiene** 50 ms."))],
        """Programa ejercicios/ej6_1_tareas_rm, que une los temas 4 y 6. Las 50 ms salen de 950 000 µs de cada 1 000 000. Es una red de seguridad para el desarrollo, no un mecanismo de diseño. En las prácticas conviene tener abierta una consola con más prioridad que el programa: sudo chrt -f 95 bash.""")
