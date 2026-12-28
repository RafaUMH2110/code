from pptlib import *
def hacer(q):
    q.indice(5, "Tareas de tiempo real: RM, DM, EDF, bloqueos y servidores")
    q.d(11, "Round Robin resuelto con una tabla", [
        TAB([["Intervalo", "Ejecuta", "Le queda", "Cola de preparados después"],
             ["0-4", "P1", "12", "P2, P3, P1"], ["4-7", "P2", "0 (termina)", "P3, P1"], ["7-11", "P3", "7", "P1, P3"], ["11-15", "P1", "8", "P3, P1"],
             ["15-19", "P3", "3", "P1, P3"], ["19-23", "P1", "4", "P3, P1"], ["23-26", "P3", "0 (termina)", "P1"], ["26-30", "P1", "0 (termina)", "vacía"]], [1, 1, 1.4, 2.6], 13),
        P("Espera = fin − ráfaga (todos llegan en t = 0):  P1 **14**, P2 **4**, P3 **15**.  Media **11**", 13.5)],
        """Mismo ejemplo de la diapositiva anterior (q = 4; ráfagas 16, 3 y 11). Hacer siempre esta tabla evita casi todos los errores en los ejercicios de RR: anotar el orden de la cola después de cada intervalo. Si los procesos llegaran en instantes distintos, habría que restar también la llegada.""")
    q.d(12, "Comparación de los algoritmos clásicos", [
        TAB([["Algoritmo", "Expulsivo", "Optimiza", "¿Inanición?", "Uso"],
             ["FCFS", "No", "Sencillez", "No", "Lotes; `SCHED_FIFO` en un nivel"],
             ["SJF", "No", "Espera media", "Sí", "Lotes de duración conocida"],
             ["SRTF", "Sí", "Espera media", "Sí", "Referencia teórica"],
             ["Prioridades", "Sí o no", "Lo importante", "Sí, sin envejecimiento", "**Tiempo real**"],
             ["Round Robin", "Sí", "Equidad", "No", "Interactivos; `SCHED_RR`"],
             ["Realimentadas", "Sí", "Interactivos", "Posible", "Propósito general"]], [1.3, .95, 1.3, 1.5, 2.3], 12.5, [4]),
        BAND("Ninguno responde a la pregunta del ingeniero de control: ¿terminará siempre antes de su plazo?")],
        """Tabla de repaso y transición a la segunda parte del tema. Para responder a esa pregunta hay que introducir el periodo y el plazo en el modelo.""")
    q.d(13, "El peor momento: el instante crítico", [
        CARDS(CARD(1, "Instante crítico", "Una tarea sufre la máxima interferencia si se activa a la vez que **todas** las más prioritarias. Si ahí cumple, cumple siempre."),
              CARD(2, "Hiperperiodo H", "Mínimo común múltiplo de los periodos: a partir de H el cronograma se repite.")),
        TAB([["Periodos", "Hiperperiodo", ""], ["4, 6 y 12", "12", "Fácil de dibujar y de comprobar"], ["7, 11 y 13", "**1001**", "Inviable a mano"], ["5, 10 y 20 (armónicos)", "20", "RM puede llegar al **100 %** de utilización"]], [1.6, 1.1, 2.6], 13.5),
        UL(["Hipótesis: tareas periódicas e independientes, D = T, una CPU, expulsión sin coste y sin suspensiones voluntarias"], 13.5),
        BAND("Por eso los cronogramas se dibujan con todas las tareas activándose en t = 0")],
        """Resultado de Liu y Layland (1973). Las hipótesis importan: cuando no se cumplen hay que corregir el análisis (plazos menores que el periodo, bloqueos, jitter), y es lo que se hace unas diapositivas más adelante. Consejo de diseño: elegir periodos armónicos siempre que el proceso lo permita.""")
    q.d(15, "Interpretación gráfica del tiempo de respuesta", [
        COLS([1.45, 1], [FIG("t4_demanda", "Función escalonada de demanda de CPU de tau 3 y las tareas más prioritarias; corta a la diagonal en t igual a 10", 2.8)],
            [UL(["Escalera W(t): CPU que piden τ3 y las más prioritarias hasta t",
                 "Diagonal: CPU disponible hasta t",
                 "τ3 termina en el **primer corte**: R3 = 10",
                 "Si no se cortan antes de D, τ3 **no es planificable**"], 14),
             CODE("3 → 6 → 7 → 9 → 10 → 10", 13, True, "La iteración sube la escalera")]),
        BAND("R = C + Σ ⌈R / Tj⌉ · Cj, sumando solo las tareas más prioritarias")],
        """Conjunto del ejemplo: τ1 (C = 1, T = 4), τ2 (C = 2, T = 6) y τ3 (C = 3, T = 12). Antes del punto de corte siempre queda trabajo pendiente. Error frecuente: parar la iteración demasiado pronto; se termina cuando el valor se repite o cuando supera D.""")
    q.d(16, "RM frente a EDF", [
        TAB([["", "RM / DM", "EDF"],
             ["Prioridad", "Fija por tarea", "Cambia en cada activación"],
             ["Utilización garantizada (D = T)", "0,693; 1 con periodos armónicos", "**1**"],
             ["En sobrecarga", "Falla la menos prioritaria: **predecible**", "Puede fallar cualquiera, en cadena"],
             ["Jitter de las tareas prioritarias", "Muy bajo", "Más repartido"],
             ["Soporte", "POSIX y todos los SOTR", "`SCHED_DEADLINE` en Linux"]], [1.8, 2.3, 2.2], 13.5),
        BAND("EDF aprovecha mejor la CPU; las prioridades fijas se comportan mejor cuando algo va mal")],
        """El valor 0,693 (ln 2) es la cota de Liu y Layland cuando el número de tareas tiende a infinito; para dos y tres tareas es 0,828 y 0,780. Por la predecibilidad en sobrecarga y por el soporte, en la industria predominan las prioridades fijas.""")
    q.d(16, "Plazos menores que el periodo: DM", [
        P("**Deadline Monotonic**: más prioridad a la tarea de menor **plazo**. Es la asignación óptima con D ≤ T; RM es el caso D = T.", 14),
        TAB([["Tarea", "C", "T", "D", "R con RM", "R con DM"],
             ["τ1", "2", "10", "10", "2", "5"], ["τ2", "3", "20", "**6**", "5", "**3**"], ["τ3", "5", "30", "30", "10", "10"]], [1, .7, .7, .7, 1.3, 1.3], 14, [2]),
        CARDS(CARD("✓", "Más margen donde hace falta", "Cumplen las dos, pero con DM la tarea de plazo corto tiene mucho más margen: 3 frente a 5, con D = 6."),
              CARD("!", "Si C1 sube a 4", "Con RM, R2 = 7 > 6 y **falla**. Con DM, R2 = 3 y R1 = 7: sigue cumpliendo.")),
        BAND("El test de Liu y Layland ya no sirve; el cálculo de R, sí")],
        """Ejemplo típico: una alarma que se revisa cada 100 ms pero que debe tratarse en 10. Hacer el cálculo en la pizarra: con DM el orden es τ2, τ1, τ3; R2 = 3, R1 = 2 + 3 = 5 y R3 = 5 + 2 + 3 = 10.""")
    q.d(16, "Bloqueos por recursos compartidos", [
        BAND("R = C + B + Σ ⌈R / Tj⌉ · Cj", 16),
        COLS([1, 1.25], [UL(["B: espera máxima a una tarea **menos** prioritaria que está en una sección crítica",
                 "Con techo de prioridad: la sección crítica más larga que puede afectarle",
                 "La menos prioritaria: B = 0"], 14)],
            [CODE("""
$ ./03_analisis_bloqueo 1 4 4 2  2 6 6 2  3 12 12 0
U = 0.833
tarea 1 (prio 1.ª): R = 3  D = 4  cumple
tarea 2 (prio 2.ª): R = 6  D = 6  cumple
tarea 3 (prio 3.ª): R = 10  D = 12  cumple
planificable""", 12, True)]),
        CARDS(CARD("!", "τ2 se queda sin margen", "τ1 y τ3 comparten un dato que τ3 retiene 2 unidades. Si durase algo más, fallaría **τ2, que ni siquiera lo usa**.")),
        UL(["Otras correcciones: C + 2δ por los cambios de contexto, jitter de activación y margen de seguridad en C"], 13)],
        """Los argumentos del programa son C, T, D y B de cada tarea. El techo del dato es la prioridad de τ1, así que mientras τ3 lo tiene tampoco puede ejecutar τ2. Cálculo: R1 = 1 + 2 = 3; R2 = 2 + 2 + 1 = 5, después 2 + 2 + 2 = 6; R3 = 10. Mecanismos: temas 7 y 8.""")
    q.d(16, "Tareas aperiódicas y servidores", [
        FIG("t4_servidor", "Atención de una petición de 2 unidades que llega en t igual a 1 en segundo plano, con servidor de sondeo y con servidor diferible", 1.45),
        TAB([["Método", "Cómo atiende la petición", "Respuesta"],
             ["Segundo plano", "Solo cuando no hay nada más que hacer", "6"],
             ["Servidor de sondeo", "Tarea periódica; si no hay nada pendiente, pierde su capacidad", "8"],
             ["Servidor diferible", "Conserva la capacidad durante todo el periodo", "**4**"]], [1.5, 3.8, .9], 13, [3]),
        BAND("Las esporádicas, con separación mínima conocida, se analizan como periódicas", claro=True)],
        """La petición de 2 unidades llega en t = 1 y termina en t = 7, 9 y 5. Con sondeo, el servidor no encontró trabajo en t = 0 y tuvo que esperar a t = 4 y t = 8. El diferible responde antes a costa de un análisis algo más desfavorable para las tareas menos prioritarias. POSIX recoge además el servidor esporádico (SCHED_SPORADIC), que Linux no implementa.""")
    q.d(16, "Varios procesadores", [
        CARDS(CARD(1, "Planificación particionada", ["Cada tarea, en una CPU fija", "Cada CPU se analiza por separado, con los métodos de este tema", "En Linux: **afinidad** (tema 6)"]),
              CARD(2, "Planificación global", ["Una cola común; las tareas migran", "Las migraciones aumentan el jitter", "**Efecto Dhall**: puede fallar con una utilización total poco mayor que 1"])),
        P("Ejemplo del efecto Dhall con 2 CPU y prioridades RM:", 13.5, DK, True),
        TAB([["Tarea", "C", "T = D", "Qué ocurre"], ["τ1 y τ2", "2", "10", "Ocupan las dos CPU de 0 a 2"], ["τ3", "10", "11", "En t = 11 solo ha ejecutado 8 de 10: **falla**"]], [1, .6, .8, 3], 13.5, [2]),
        BAND("En control se prefiere la particionada")],
        """En el ejemplo, U total = 0,2 + 0,2 + 0,91 = 1,31 con dos procesadores, y aun así τ3 pierde el plazo: solo puede ejecutar de 2 a 10, porque en t = 10 vuelven a activarse τ1 y τ2 y ocupan las dos CPU. Con planificación particionada bastaría con poner τ1 y τ2 en una CPU y τ3 en la otra. Añadir procesadores no lo arregla si aumentan también las tareas cortas.""")
    q.d(17, "Receta para un problema de planificación", [
        UL(["Tabla de tareas con **C, T, D** y, si hay recursos compartidos, **B**",
            "Calcular **U**. Si U > 1 no es planificable: reducir C, aumentar T o añadir CPU",
            "Asignar prioridades: **RM** si D = T; **DM** si D < T",
            "Con D = T y sin bloqueos, probar **Liu y Layland**: si U no supera la cota, terminado",
            "Si no concluye, calcular **R** de todas, empezando por la más prioritaria, y comparar con D",
            "Si alguna falla: EDF, periodos armónicos o secciones críticas más cortas"], 15, num=True, aft=8),
        CARDS(CARD("!", "Test suficiente", "Superar la cota de Liu y Layland **no** significa que falle: hay que calcular R."),
              CARD("!", "Error frecuente", "En R solo suman las tareas **más** prioritarias; las otras aportan, como mucho, B."))],
        """Guía para los ejercicios y el examen. Aplicarla en clase a un conjunto como (C, T, D) = (3, 12, 5), (2, 8, 8) y (4, 24, 20). DM: prioridades en el orden τ1, τ2, τ3; R1 = 3, R2 = 5, R3 = 11. Cumplen todas. Con RM el orden sería τ2, τ1, τ3; R2 = 2, R1 = 5 (justo en el plazo) y R3 = 11.""")
