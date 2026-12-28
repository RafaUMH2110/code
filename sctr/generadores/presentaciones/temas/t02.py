from pptlib import *
def hacer(q):
    q.d(3, "Cómo se entra en el núcleo", [
        TAB([["Vía", "Origen", "Ejemplo", "¿Síncrona?"],
             ["**Interrupción**", "Hardware externo", "Reloj, fin de conversión A/D, red", "No"],
             ["**Excepción**", "La instrucción en curso", "División por cero, fallo de página", "Sí"],
             ["**Llamada al sistema**", "Petición del programa", "`read`, `fork`, `clock_nanosleep`", "Sí"]], [1.4, 1.6, 2.4, 1], 13.5),
        CARDS(CARD(1, "Al entrar", "Modo privilegiado, guardar el punto de retorno y saltar a una rutina del núcleo."),
              CARD(2, "Antes de volver", "El núcleo comprueba si hay que **cambiar de tarea**: aquí actúa el planificador.")),
        BAND("Sin la interrupción del reloj no habría planificación expulsiva")],
        """El núcleo es un programa que solo se ejecuta cuando algo lo activa. La interrupción periódica del reloj es la que le permite recuperar el control aunque un programa no lo ceda nunca. Preguntar qué pasaría con un while (1); en un sistema sin esa interrupción.
Tipos de núcleo, si hay tiempo: monolítico (Linux, rápido, un error en un manejador afecta a todo), micronúcleo (QNX, mejor aislamiento) y núcleos pequeños para empotrados (FreeRTOS, Zephyr).""")
    q.d(4, "Cuánto se gana con varias CPU", [
        BAND("Ley de Amdahl:   A(N) = 1 / [(1 − p) + p / N]", 16),
        COLS([1, 1.15], [TAB([["Procesadores, N", "Aceleración (p = 0,8)"], ["1", "1,0"], ["2", "1,67"], ["4", "**2,5**"], ["8", "3,33"], ["∞", "5,0"]], [1, 1.2], 13.5, [3])],
            [UL(["p es la fracción del trabajo que se puede repartir",
                 "La parte **secuencial**, incluidas las secciones críticas, limita el conjunto",
                 "Con 4 CPU y un 80 % paralelizable no se va 4 veces más rápido, sino 2,5"], 14)]),
        BAND("En control interesa más aislar: una CPU para el lazo crítico y las demás para el resto")],
        """Calcular en la pizarra el caso N = 4: 1 / (0,2 + 0,2) = 2,5. Con infinitos procesadores, 1 / 0,2 = 5. Ejercicio de los apuntes: un algoritmo de visión tarda 40 ms y es paralelizable al 90 %; con 2, 4 y 8 núcleos tarda 22, 13 y 8,5 ms, así que solo con 8 se podría ejecutar cada 10 ms, y sin margen.""")
    q.d(5, "Memoria virtual y protección", [
        FIG("t2_paginas", "Tablas de páginas de dos procesos que apuntan a marcos distintos de la memoria física, salvo el código, que comparten", 1.9),
        CARDS(CARD(1, "Protección", "Un proceso no puede nombrar la memoria de otro. Si se sale: `SIGSEGV`."),
              CARD(2, "Compartición", "La misma página en dos tablas: código común y memoria compartida."),
              CARD(3, "Bajo demanda", "Primer acceso: **fallo de página**, un retardo impredecible. Se evita con `mlockall`."))],
        """La MMU traduce las direcciones virtuales con la tabla de páginas de cada proceso; páginas normalmente de 4 KiB. Es la razón de que los procesos estén aislados y los threads de un mismo proceso no. Muchos microcontroladores no tienen MMU: las tareas de FreeRTOS comparten el espacio físico y se parecen más a threads que a procesos. mlockall se estudia en el tema 6.""")
    q.d(6, "Quién provoca cada transición", [
        TAB([["Transición", "Causa típica", "La provoca"],
             ["Preparado → En ejecución", "Es el elegido", "Planificador"],
             ["En ejecución → Preparado", "Cuanto agotado o llega uno más prioritario", "Planificador"],
             ["En ejecución → Suspendido", "`read`, `sem_wait`, `clock_nanosleep`", "El propio proceso"],
             ["Suspendido → Preparado", "Fin de E/S, `sem_post`, vence un plazo", "Un suceso u otro proceso"],
             ["En ejecución → Terminado", "`exit`, señal, error", "El proceso o el núcleo"]], [1.8, 2.5, 1.7], 13),
        CARDS(CARD("!", "Suspendido → En ejecución: no existe", "Al acabar la espera solo se recupera el derecho a **competir** por la CPU."),
              CARD("!", "Preparado → Suspendido: no existe", "Para pedir algo que obligue a esperar hay que estar **ejecutándose**."))],
        """Pregunta típica de examen: qué dos transiciones faltan y por qué. En Linux, la columna STAT de ps no distingue preparado y en ejecución (los dos son R); S es espera interrumpible, D espera no interrumpible (disco), T detenido y Z zombie.""")
    q.d(8, "Cambio de contexto: la secuencia y su coste", [
        COLS([1.2, 1], [FIG("t2_conmutacion", "Secuencia temporal de dos cambios de contexto entre P1 y P2, con el núcleo guardando y restaurando registros", 2.3)],
            [UL(["Entra el núcleo y guarda los registros de P1 en su PCB", "El planificador elige a P2", "Cambia la tabla de páginas (**no** entre threads del mismo proceso)", "Restaura los registros de P2 y vuelve"], 13.5, num=True),
             TAB([["Ida y vuelta (2 cambios)", "Medido"], ["Entre procesos", "1,97 µs"], ["Entre threads", "1,90 µs"]], [1.7, 1], 12.5)]),
        BAND("Con 1 µs por cambio, una tarea de T = 1 ms pierde un 0,2 %; con T = 50 µs, un 4 %")],
        """Programa 03_cambio_contexto: dos participantes se pasan un byte por un par de tuberías en la misma CPU; cada ida y vuelta obliga a dos cambios. Incluye las llamadas read y write. La diferencia entre procesos y threads es pequeña porque los programas casi no usan memoria; con datos grandes el proceso entrante paga además la recarga de la TLB y de las cachés. Los porcentajes cuentan dos cambios por activación.""")
    q.d(12, "Funciones seguras entre threads", [
        P("Como los threads comparten memoria, no todas las funciones de C pueden llamarse a la vez desde varios:", 14),
        TAB([["No segura", "Alternativa", "Dónde guarda el estado"],
             ["`strtok`", "`strtok_r`", "Posición en una variable estática"],
             ["`localtime`, `ctime`", "`localtime_r`, `ctime_r`", "Resultado en memoria estática"],
             ["`rand`", "`rand_r` o un generador por thread", "Semilla global"],
             ["`strerror`", "`strerror_r`", "Mensaje en memoria estática"]], [1.5, 2.3, 2.2], 13.5),
        CARDS(CARD(1, "Segura (thread-safe)", "Funciona bien con llamadas simultáneas, por ejemplo con un mutex interno."),
              CARD(2, "Reentrante", "Además no guarda estado ni usa cerrojos: el estado lo aporta quien llama (sufijo `_r`)."))],
        """Ejemplo para la pizarra: dos threads analizan cada uno una línea con strtok; como la posición es global, se mezclan los trozos de las dos líneas. printf es segura entre threads, pero no se puede usar en un manejador de señal ni conviene en un lazo de tiempo real.""")
    q.d(15, "Ejemplo: guiado de un robot móvil", [
        TAB([["Actividad", "Unidad", "Motivo"],
             ["Control de motores (5 ms)", "Thread, prioridad **máxima**", "Es el lazo más rápido"],
             ["Dos sensores (20 ms)", "**Un** thread para ambos", "Mismo periodo: no hace falta sincronizar"],
             ["Trayectoria (50 ms)", "Thread, prioridad media", "Cálculo largo: debe poder ser expulsado"],
             ["Radio (500 ms)", "Thread sin tiempo real", "Puede bloquearse; su retraso no es crítico"],
             ["Diagnóstico y pantalla", "**Otro proceso**", "Si falla, el robot sigue controlado"]], [1.7, 1.8, 2.7], 13),
        CARDS(CARD("✓", "Formas de organizar threads", "Una actividad por thread, tubería de etapas, director y trabajadores, o reparto de datos."),
              CARD("!", "Demasiados threads", "Dos actividades con el mismo periodo y sin esperas van mejor seguidas en **uno solo**."))],
        """Aplicar los criterios de la diapositiva anterior al robot de la figura de threads. Dejar que los alumnos propongan la descomposición antes de mostrar la tabla. En control, el esquema natural es un thread por actividad periódica, con su periodo y su prioridad. La tubería aprovecha varias CPU, pero su latencia total es la suma de las etapas.""")
    q.d(15, "Observar procesos y threads en Linux", [
        TAB([["Orden", "Qué muestra"],
             ["`ps -ef --forest`", "Todos los procesos, en árbol"],
             ["`ps -eLo pid,tid,cls,rtprio,stat,comm`", "Un renglón por thread, con su política y prioridad"],
             ["`top -H -p PID`", "Uso de CPU de cada thread de un proceso"],
             ["`cat /proc/PID/status`", "Estado, memoria, threads y cambios de contexto"],
             ["`cat /proc/PID/maps`", "Regiones: código, heap, pilas, bibliotecas"],
             ["`pidstat -w -p PID 1`", "Cambios de contexto por segundo"]], [2.7, 3], 12.5),
        CARDS(CARD("✓", "Cambios voluntarios", "El proceso se ha suspendido. Lo normal en un lazo de control: uno por activación."),
              CARD("!", "Cambios no voluntarios", "Ha sido **expulsado**. Si son muchos, otra tarea lo está interrumpiendo."))],
        """Demostración en vivo con cualquiera de los programas del tema. Los contadores son voluntary_ctxt_switches y nonvoluntary_ctxt_switches de /proc/PID/status; para un thread concreto, /proc/PID/task/TID/status. pidstat está en el paquete sysstat.""")
