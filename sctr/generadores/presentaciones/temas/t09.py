from pptlib import *
def hacer(q):
    q.indice(4, "Sincronización: cada cuánto y cómo se estima el desfase")
    q.indice(5, "Requisitos temporales, jitter y plazos de extremo a extremo")
    q.d(3, "Ordenar sucesos", [
        CARDS(CARD(1, "En un computador", "Dos sucesos entre dos saltos del reloj reciben la **misma marca**. Se añade un número de secuencia."),
              CARD(2, "En varios computadores", "Con relojes que difieren en ε, solo se ordenan con seguridad si sus marcas difieren en **más de ε**.")),
        P("**Ejemplo.** Avería eléctrica, relojes sincronizados a 10 ms: no se puede saber si un interruptor abrió 3 ms antes o después que el de otra subestación.", 14),
        CARDS(CARD("L", "Relojes lógicos (Lamport, 1978)", ["Cada nodo tiene un **contador** que sube con cada suceso y viaja en los mensajes", "Al recibir: contador = máx(propio, recibido) + 1", "Si un suceso causó otro, su marca es menor. No dicen nada del tiempo físico"])),
        BAND("Si solo importa el orden, no hace falta la hora")],
        """La métrica discreta plantea este problema de fondo. Ejercicio rápido: el nodo A tiene el contador en 5 y envía un mensaje; B lo tiene en 3 y lo recibe. ¿Qué valor queda en B? Al enviar, A pasa a 6; B recibe 6 y queda en 7. Lo contrario no se cumple: que una marca sea menor no implica que ese suceso causara el otro.""")
    q.d(5, "Estabilidad de los osciladores", [
        TAB([["Oscilador", "Deriva típica", "Error en un día", "Uso"],
             ["RC de un microcontrolador", "1 % (10 000 ppm)", "14 min", "Sin exigencias"],
             ["Cristal de cuarzo", "10 a 100 ppm", "**0,9 a 8,6 s**", "PC, placas"],
             ["Cuarzo compensado (TCXO)", "0,5 a 2 ppm", "40 a 170 ms", "GPS, telecomunicaciones"],
             ["Cuarzo termostatado (OCXO)", "0,001 a 0,01 ppm", "0,1 a 0,9 ms", "Equipos de medida"],
             ["Rubidio", "≈ 0,0001 ppm", "≈ 10 µs", "Referencias"]], [2.1, 1.5, 1.3, 1.6], 13, [2]),
        CARDS(CARD("!", "Depende de la temperatura", "Dos equipos idénticos en lugares distintos de la planta se separan."),
              CARD("!", "Peor caso entre dos: 2ρ", "Uno puede adelantar y el otro atrasar, cada uno con su deriva ρ.")),
        BAND("1 ppm = 1 µs por segundo = 86,4 ms al día")],
        """Hacer la cuenta en la pizarra: 10 ppm · 86 400 s = 0,864 s al día. Sirve para saber cuándo hace falta sincronizar y cuándo basta el cuarzo de la placa. Estas derivas son las que se usan después para calcular cada cuánto hay que sincronizar.""")
    q.d(6, "Cuando el contador se desborda", [
        TAB([["Contador", "Se desborda cada"], ["16 bits a 250 kHz", "0,26 s"], ["32 bits a 1 MHz", "**71,6 min**"], ["32 bits en milisegundos", "**49,7 días**"], ["64 bits en nanosegundos", "584 años"]], [1.2, 1], 13.5),
        CODE("""
uint32_t inicio = contador();
/* ... */
if ((uint32_t)(contador() - inicio) >= PLAZO) vencido();     /* correcto   */
if (contador() >= inicio + PLAZO) vencido();                 /* INCORRECTO */""", 12.5),
        CARDS(CARD("✓", "Restar sin signo funciona", "8 bits, inicio 250, lectura 4: 4 − 250 = −246, que módulo 256 es **10**. Correcto."),
              CARD("!", "Condición", "El intervalo medido debe ser menor que el del contador, 2ⁿ / f."))],
        """Fallos de este tipo han aparecido en equipos que funcionaban bien durante semanas: 49,7 días es justo lo que nadie prueba en el laboratorio. En la forma incorrecta, inicio + PLAZO se desborda y la comparación se cumple antes de tiempo. Ejercicio: con 16 bits a 250 kHz no se puede medir directamente un intervalo de 300 ms; soluciones: dividir la frecuencia o contar los desbordamientos en la interrupción.""")
    q.d(9, "Cada cuánto hay que sincronizar", [
        FIG("t9_resincro", "Error de un reloj con deriva de 50 ppm: crece sin límite sin sincronizar y en diente de sierra al sincronizar periódicamente", 1.9),
        BAND("Ts ≤ (E − ε₀) / ρ", 16),
        UL(["E: error máximo admisible; ε₀: error que queda tras sincronizar; ρ: deriva máxima",
            "Con ρ = 50 ppm, ε₀ ≈ 0 y E = 1 ms: Ts ≤ 10⁻³ / 50·10⁻⁶ = **20 s**",
            "Entre dos nodos sincronizados con la misma referencia: Ts ≤ (E − 2ε₀) / (2ρ)"], 13.5)],
        """Con ε₀ = 0,2 ms el resultado baja a 16 s. Estimar además la deriva y corregirla, como hacen NTP y PTP, permite espaciar mucho las sincronizaciones. Al corregir, es mejor cambiar la velocidad del reloj (slew) que dar un salto, sobre todo si es hacia atrás.""")
    q.d(9, "Cómo se estima el desfase entre dos relojes", [
        COLS([1.3, 1], [FIG("t9_cristian", "El cliente envía en t1, el servidor recibe en t2 y contesta en t3, y el cliente recibe en t4", 1.9)],
            [P("Tiempo de ida y vuelta:", 13.5, DK, True), P("δ = (t4 − t1) − (t3 − t2)", 15), P("Desfase del cliente:", 13.5, DK, True), P("θ = [(t1 − t2) + (t4 − t3)] / 2", 15), P("Error máximo: ± δ / 2", 13.5)]),
        TAB([["t1", "t2", "t3", "t4", "δ", "θ"], ["1040", "1003", "1003,5", "1045,5", "5 ms", "**39,5 ± 2,5 ms**"]], [1, 1, 1, 1, 1, 1.6], 13.5),
        BAND("De varias rondas, fiarse de la más rápida: es la que menos error puede tener")],
        """Método de Cristian, que usan NTP y PTP con variaciones. Preguntar la hora a otro nodo no basta, porque la respuesta llega con un retraso desconocido. La fórmula supone que la ida y la vuelta tardan lo mismo; el error procede de la asimetría.
Programa 03_cristian: ocho rondas con un desfase real de 40 ms; los errores llegan a 2,45 ms, pero la ronda con menor δ (2,6 ms) da 39,80 ms, un error de 0,20 ms. PTP es mucho más preciso porque toma las marcas en el hardware de la tarjeta de red.""")
    q.d(10, "Jitter de activación y de respuesta", [
        TAB([["Activación (ms)", "0", "10", "20", "30", "Jitter"],
             ["Empieza", "0,1", "10,4", "20,2", "30,1", ""], ["Termina", "3,1", "13,6", "25,2", "33,0", ""],
             ["J = empieza − activación", "0,1", "0,4", "0,2", "0,1", "**0,3 ms**"], ["R = termina − activación", "3,1", "3,6", "**5,2**", "3,0", "**2,2 ms**"]], [2.2, .8, .8, .8, .8, 1], 13.5),
        CARDS(CARD("J", "Jitter de activación: Jmax − Jmin", "Afecta al **muestreo**. Se reduce leyendo al principio o disparando el A/D por hardware."),
              CARD("R", "Jitter de respuesta: Rmax − Rmin", "Afecta a la **actuación**. Se reduce escribiendo la salida en un instante fijo.")),
        BAND("Tercera activación: J normal y R grande. ¿Cálculo o expulsión?")],
        """Hacer el ejercicio en clase. Para distinguir si en la tercera activación el cómputo fue más largo o la expulsaron hay que medir C con el reloj de CPU del thread, CLOCK_THREAD_CPUTIME_ID (tema 10). El efecto del jitter y del retardo sobre el margen de fase se vio en el tema 1.""")
    q.d(11, "Plazos de extremo a extremo", [
        P("Desde que cambia la temperatura hasta que actúa la válvula: tres tareas periódicas independientes", 14),
        TAB([["Tarea", "T (ms)", "R (ms)", "T + R"], ["Adquisición", "10", "2", "12"], ["Control", "20", "6", "26"], ["Actuación", "10", "1", "11"], ["**Peor caso**", "", "9", "**49 ms**"]], [1.8, 1, 1, 1], 13.5, [4]),
        CARDS(CARD("!", "Independientes: Σ (T + R)", "Un cambio justo después de una lectura espera casi un **periodo entero** en cada etapa."),
              CARD("✓", "Encadenadas: T₁ + R₁ + R₂ + R₃", "Cada tarea despierta a la siguiente con un semáforo: **19 ms** en lugar de 49.")),
        BAND("El plazo se especifica sobre la cadena completa, no sobre cada tarea")],
        """Resultado que suele sorprender: la suma de los tiempos de respuesta es de solo 9 ms y el peor caso de extremo a extremo es de 49. Una buena especificación es además verificable: «la válvula estará cerrada antes de 200 ms desde la activación del detector, en 10 000 ensayos y con el 80 % de carga de CPU». Ejercicio: periodos 5, 10 y 5 ms y respuestas 1, 4 y 1 ms; solución, 26 ms y 11 ms.""")
