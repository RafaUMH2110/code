from pptlib import *
def hacer(q):
    q.d(4, "Cuatro ideas equivocadas sobre el tiempo real", [
        TAB([["Idea equivocada", "Realidad"],
             ["«Con un procesador más rápido se resuelve»", "Reduce el cálculo, pero no acota las esperas por recursos, interrupciones o tareas más prioritarias"],
             ["«Es programar en ensamblador, a bajo nivel»", "Se apoya en sistemas operativos, lenguajes y **análisis de planificabilidad**"],
             ["«Basta con probarlo mucho»", "Las pruebas muestran que algo falla, no que **nunca** fallará"],
             ["«Si la media cumple, el sistema cumple»", "Un solo plazo perdido puede ser un fallo: interesan los **máximos**"]], [1, 1.5], 13.5),
        BAND("Tiempo real es poder garantizar el peor caso, no ir deprisa en media")],
        """Malentendidos recogidos por Stankovic en 1988 y todavía habituales. Mostrar primero solo la columna izquierda y pedir a los alumnos que digan si es verdad y por qué. El peor caso puede exigir una coincidencia de sucesos que no aparece en semanas de ensayo.""")

    q.d(4, "Dos fallos reales de temporización", [
        CARDS(CARD("!", "Misil Patriot, Dhahran (1991)", ["Contaba décimas de segundo y las multiplicaba por 0,1 en **24 bits**", "Error acumulado en 100 horas: **0,34 s**", "A 1700 m/s son más de 500 m: buscó el blanco donde no estaba. 28 muertos"]),
              CARD("!", "Mars Pathfinder (1997)", ["La sonda se **reiniciaba** sola en Marte", "Una tarea prioritaria esperaba un mutex de otra poco prioritaria, frenada por una tercera", "Es la **inversión de prioridad** (tema 7)"])),
        BAND("En los dos casos la lógica era correcta: falló el tratamiento del tiempo")],
        """Patriot: 0,1 no tiene representación binaria exacta; el error es de unos 9,5·10⁻⁸ s por décima, multiplicado por 3 600 000 décimas en 100 horas. La recomendación era reiniciar el equipo periódicamente. Relación con el tema 9: contar el tiempo en enteros.
Pathfinder: el perro guardián detectaba el plazo perdido y reiniciaba. Se corrigió desde la Tierra activando la herencia de prioridad del mutex. El síntoma se había visto en las pruebas, pero no se le dio importancia.""")

    q.d(9, "Cómo se elige el periodo de muestreo", [
        COLS([1, 1], [CARDS(CARD("↓", "El control pide T pequeño", ["De 4 a 10 muestras por constante de tiempo en lazo cerrado", "O fs de 20 a 30 veces el ancho de banda"]),
              CARD("↑", "El computador pide T grande", ["Utilización = C / T", "Con T muy corto pesan más el jitter y los cambios de contexto"]), n=1)],
            [TAB([["Proceso controlado", "T típico"],
             ["Corriente de un motor", "50 a 200 µs"], ["Velocidad o posición de un eje", "0,5 a 5 ms"], ["Caudal o presión", "0,1 a 1 s"],
             ["Nivel de un depósito", "1 a 10 s"], ["Temperatura de un horno", "5 a 60 s"]], [2, 1.1], 13)]),
        BAND("T es a la vez un parámetro del regulador y del sistema de tiempo real")],
        """El teorema de muestreo da el mínimo teórico (más del doble de la frecuencia más alta de interés), pero en control se muestrea bastante más rápido. Un T excesivamente pequeño también da problemas numéricos: la diferencia entre dos muestras se acerca a la resolución del convertidor y la acción derivativa amplifica el ruido.""")

    q.d(9, "El retardo puede desestabilizar el lazo", [
        COLS([1.35, 1], [FIG("t1_retardo", "Respuesta al escalón del mismo lazo PI con retardos de 0 a 4 periodos: la sobreoscilación crece hasta la inestabilidad", 2.3)],
            [TAB([["Retardo", "Fase perdida", "Sobreosc."],
             ["0", "0°", "0 %"], ["T", "23°", "14 %"], ["2T", "46°", "55 %"], ["3T", "69°", "97 %"], ["4T", "92°", "**Inestable**"]], [1, 1.3, 1.2], 13, [5])]),
        P("El retardo L no cambia la ganancia, pero **resta margen de fase**:  Δφ = ωc · L · 180/π", 14, algn="ctr"),
        BAND("El regulador es el mismo en los cinco casos: solo cambia el retardo")],
        """Es el puente entre control y tiempo real. Programa 03_retardo_control: planta 1/(s + 1), PI con Kp = 4 y Ti = 1 s, T = 100 ms. El lazo queda como 4/s, con ωc = 4 rad/s, y cada retardo de T resta 4 · 0,1 · 57,3, unos 23 grados. El muestreo y la retención equivalen por sí mismos a un retardo medio de T/2.
Consecuencias: un retardo constante se puede incluir en el diseño del regulador; uno variable (jitter), no. Conviene que el jitter sea inferior al 5 o 10 % de T. Para reducir el retardo, calcular primero u(k), actuar, y dejar para después la integral, el registro y la supervisión.""")

    q.d(13, "Redundancia: tres canales y un votador", [
        FIG("t1_tmr", "Redundancia modular triple: tres canales con la misma entrada y un votador por mayoría", 1.5),
        COLS([1.2, 1], [TAB([["Fiabilidad de un canal, r", "Conjunto, 3r² − 2r³"], ["0,95", "**0,993**"], ["0,50", "0,500"], ["0,40", "0,352: ¡peor!"]], [1.2, 1.2], 13, [3])],
            [UL(["Funciona si lo hacen **dos de tres**", "Solo mejora si r > 0,5 y los fallos son **independientes**", "Tres copias del mismo programa fallan a la vez"], 13.5)]),
        BAND("Tolerar un fallo: detectar, confinar, recuperar y tratar la causa", claro=True)],
        """Terminología: un defecto (fault, por ejemplo un sensor averiado) puede producir un error (estado interno incorrecto) que, si no se trata, acaba en un fallo del servicio (failure). La redundancia puede ser de hardware (esta), de información (CRC), de tiempo (repetir) o de software (versiones distintas). La fórmula sale de sumar la probabilidad de que funcionen los tres, r³, y la de que funcionen exactamente dos, 3r²(1 − r), con un votador perfecto.""")

    q.d(14, "El ejecutivo cíclico", [
        FIG("t1_ciclico", "Plan de cuatro marcos de 20 ms: la tarea A en todos, B en los marcos 0 y 2, y C en el marco 1", 1.45),
        COLS([1, 1], [CARDS(CARD("✓", "Ventajas", ["Si cabe en el plan, **siempre** cumple", "No hay expulsiones ni hacen falta mutex", "Muy fácil de analizar y certificar"]))],
            [CARDS(CARD("!", "Inconvenientes", ["Hay que partir a mano las tareas largas", "Periodos armónicos; sucesos, por sondeo", "Cualquier cambio obliga a rehacer el plan"]))]),
        BAND("Un único programa activado por el reloj: el antecesor de la multitarea", claro=True)],
        """Tres tareas: A (T = 20 ms, C = 5), B (T = 40, C = 8) y C (T = 80, C = 6). Ciclo principal Tm = 80 ms, el mínimo común múltiplo; ciclo secundario Ts = 20 ms. El programa 02_ejecutivo_ciclico mide la ocupación máxima de cada marco: 13,1; 11,1; 13,2 y 5,2 ms, siempre por debajo de 20. Sigue usándose en sistemas certificados. Las otras dos formas de organizar el software son el bucle principal con interrupciones, en microcontroladores pequeños, y la multitarea con sistema operativo, que es la de esta asignatura.""")

    q.d(15, "Cómo se mide la latencia", [
        CARDS(CARD(1, "Con carga", "CPU, disco y red ocupados. En reposo, casi todo parece tiempo real."),
              CARD(2, "Mucho tiempo", "El máximo crece con la duración: un minuto no dice nada de años de uso."),
              CARD(3, "Reloj monótono", "Y el mismo equipo y la misma versión del sistema que en producción."),
              CARD(4, "Dar el máximo", "Con el histograma, no solo la media y la desviación típica."), n=2),
        CODE("$ sudo cyclictest -m -p 80 -i 1000 -D 1h     # SCHED_FIFO 80, T = 1000 us, una hora", 12.5, True),
        BAND("Una medida solo da el peor caso observado: hay que añadir un margen")],
        """La latencia es la diferencia entre el instante en que la tarea debía activarse y el instante en que empieza. cyclictest (paquete rt-tests) es la herramienta de referencia en Linux; 01_latencia_periodica hace lo mismo de forma simplificada. En sistemas estrictos se añade un margen de seguridad o se recurre al análisis estático del código (WCET).""")

    q.d(17, "Del requisito al diseño: control de un horno", [
        TAB([["Tarea", "T (ms)", "D (ms)", "C (ms)", "Plazo"],
             ["Velocidad del ventilador", "5", "5", "0,5", "Firme"],
             ["Seguridad: cortar en < 200 ms", "100", "100", "1", "**Estricto**"],
             ["Temperatura", "5000", "5000", "2", "Firme"],
             ["Pantalla", "1000", "1000", "50", "No estricto"],
             ["Registro en disco", "1000", "1000", "20", "No estricto"]], [2.6, .8, .8, .8, 1.2], 13),
        CARDS(CARD("!", "Utilización 0,18: sobra CPU, pero…", "En un único bucle, una pantalla de 50 ms haría perder **diez** periodos seguidos al ventilador."),
              CARD("✓", "Solución: organizar", "Un thread por actividad, prioridades, mutex cortos, activación sin deriva y estado seguro (temas 2 a 10).")),
        BAND("La seguridad de las personas no se confía solo al software")],
        """Cierra el tema y presenta el resto de la asignatura. T de control: constante de tiempo en lazo cerrado (40 s y 50 ms) dividida entre 5 y 10. Seguridad por sondeo: en el peor caso, un periodo en detectar más un plazo en responder, así que T + D debe ser menor o igual que 200 ms.
Utilización: 0,5/5 + 1/100 + 2/5000 + 50/1000 + 20/1000 ≈ 0,18. El problema no es de capacidad, sino de organización. Estado seguro: calefacción cortada y ventilador en marcha, con un corte por hardware independiente del computador.""")
