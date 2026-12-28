from pptlib import *
def hacer(q):
    q.indice(6, "Temporizadores POSIX y perro guardián")
    q.indice(7, "Qué mecanismo elegir, errores frecuentes y resumen")
    q.d(5, "Operaciones con timespec", [
        CODE("""
#define NS_POR_S 1000000000L
static void suma_ns(struct timespec *t, long ns)      /* t += ns  (ns >= 0) */
{
    t->tv_sec  += ns / NS_POR_S;
    t->tv_nsec += ns % NS_POR_S;
    if (t->tv_nsec >= NS_POR_S) { t->tv_nsec -= NS_POR_S; t->tv_sec++; }
}
static int64_t a_ns(const struct timespec *t)         /* cabe hasta el año 2262 */
{
    return (int64_t)t->tv_sec * NS_POR_S + t->tv_nsec;
}""", 12.5),
        CARDS(CARD("!", "0 ≤ tv_nsec < 10⁹", "Con un valor fuera de rango las funciones POSIX devuelven `EINVAL`: normalizar tras cada suma."),
              CARD("!", "Cuidado con double", "La hora actual en segundos ya usa 10 de sus 16 cifras. **Restar en enteros** y convertir después."))],
        """Escribir estas funciones una vez, probarlas y usarlas en todos los programas. Casos de prueba: acarreo exacto (999 999 999 + 1), varios segundos y tiempos iguales. Con double solo quedan décimas de microsegundo de resolución para la hora actual. En los registros conviene guardar las dos marcas: UTC, para relacionar con el exterior, y monótona, para calcular intervalos.""")
    q.d(7, "Medir bien: errores de método", [
        CARDS(CARD(1, "Repetir", "Una medida única puede incluir una expulsión. Para operaciones de ns: medir un bucle y dividir."),
              CARD(2, "Usar el resultado", "Con `-O2`, un cálculo que no se usa **desaparece**: acumularlo en una variable `volatile`."),
              CARD(3, "Separar la primera", "Llena las cachés y provoca los fallos de página: es la del arranque."),
              CARD(4, "Imprimir al final", "Un `printf` dentro del bucle altera lo que se mide: guardar en memoria."), n=2),
        CODE("""
if (ns < min) min = ns;                    /* resumen sin guardar todas las medidas */
if (ns > max) max = ns;
suma += ns;  n++;
hist[us < 1000 ? us : 1000]++;             /* histograma: clases de 1 us            */""", 12)],
        """El histograma muestra lo que la media oculta, como un segundo pico de latencias. us es ns / 1000 y hist es un vector de 1001 elementos; la última clase reúne todo lo que pase de 1 ms. Descontar también el coste de medir: dos lecturas seguidas del reloj cuestan unos 25 ns cada una. El histograma ocupa siempre lo mismo, dure lo que dure el ensayo.""")
    q.d(9, "Activación perdida: tres políticas", [
        TAB([["Política", "Cómo se programa", "Adecuada para"],
             ["Recuperar todas", "No hacer nada: `clock_nanosleep` vuelve enseguida", "Tareas que cuentan o integran"],
             ["**Saltar** las perdidas", "Sumar T hasta que `sig` sea futuro", "**Lazos de control**: conserva la fase"],
             ["Reiniciar la fase", "`sig` = ahora + T", "Tareas no críticas"]], [1.4, 2.6, 2.2], 13, [2]),
        CODE("""
suma_ns(&sig, T_NS);
clock_gettime(CLOCK_MONOTONIC, &ahora);
while (cmp(&sig, &ahora) < 0) {            /* ya ha pasado: saltarla */
    suma_ns(&sig, T_NS);  perdidas++;
}
clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &sig, NULL);""", 12.5),
        BAND("Un retardo garantiza un tiempo mínimo, nunca exacto")],
        """cmp compara dos timespec y devuelve −1, 0 o 1; está en los apuntes. El thread pasa a preparado al vencer el plazo y ejecuta cuando le toca. Para las tareas normales Linux agrupa además despertares cercanos y puede retrasarlos hasta 50 µs (timer slack); las de tiempo real no sufren ese retraso.""")
    q.d(9, "Varias tareas en un mismo thread", [
        CODE("""
for (long k = 0; ; k++) {                       /* base: T = 10 ms         */
    controlar();                                /* cada 10 ms              */
    if (k % 5 == 2)   supervisar();             /* cada 50 ms, con desfase */
    if (k % 100 == 8) enviar_estado();          /* cada 1 s, con desfase   */
    suma_ns(&sig, T_NS);
    clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &sig, NULL);
}""", 12.5),
        CARDS(CARD("✓", "Restos distintos: 2 y 8", "Reparten la carga: supervisión y envío **nunca coinciden** en el mismo ciclo."),
              CARD("!", "Hay que comprobarlo", "Con `k % 100 == 7` sí coincidirían: 7 dividido entre 5 da resto 2.")),
        BAND("Se ahorran threads y mutex, pero todas las tareas comparten prioridad")],
        """Es un ejecutivo cíclico (tema 1) dentro de un thread. Válido si los periodos son múltiplos de uno común y la suma de los cómputos cabe holgadamente en el periodo base. Si una de las tareas es larga, necesita su propio thread con menos prioridad.""")
    q.d(11, "Un plazo para varias esperas", [
        CODE("""
struct timespec lim;
clock_gettime(CLOCK_REALTIME, &lim);
suma_ns(&lim, 20 * 1000000L);                   /* un plazo para los tres */
int recibidos = 0;
for (int i = 0; i < 3; i++) {
    int r;
    while ((r = sem_timedwait(&listo[i], &lim)) == -1 && errno == EINTR) ;
    if (r == 0) recibidos++;                    /* si no, ETIMEDOUT       */
}
if (recibidos < 3) modo_degradado();""", 12.5),
        CARDS(CARD("?", "¿Por qué es absoluto?", "Tras una señal o un despertar espurio se **repite la misma llamada**, sin recalcular lo que queda."),
              CARD("✓", "Si ya ha vencido", "No espera, pero si el dato ya estaba listo lo toma: nunca se descarta por error."))],
        """«Recibir los tres sensores antes de 20 ms» se programa calculando el límite una vez y usándolo en las tres esperas. Con intervalos relativos se podrían esperar hasta 60 ms. sem_timedwait usa CLOCK_REALTIME; si se teme un cambio de hora, sem_clockwait o una variable condicional con reloj monótono.""")
    q.d(13, "Expiraciones acumuladas: overrun", [
        FIG("t10_overrun", "Temporizador de 100 ms con una tarea que dura 250 ms: una expiración queda pendiente y otra se cuenta como overrun", 1.1),
        UL(["La tercera activación dura **250 ms** con un periodo de 100",
            "La expiración de t = 400 queda **pendiente** y se recoge en t = 550",
            "La de t = 500 no genera otra señal: se cuenta como **overrun**"], 14),
        CODE("k += 1 + timer_getoverrun(tm);        /* periodos transcurridos, no señales recibidas */", 12.5),
        BAND("Número de periodos = señales recibidas + overruns")],
        """Un temporizador tiene como máximo una señal pendiente. Contar señales como si fueran periodos es un error frecuente: el tiempo del programa se retrasa respecto al real. Con timerfd, la cuenta llega directamente en el valor leído. Ejercicio: hacer que la tarea de 04_temporizador_senal dure 250 ms y comprobarlo.""")
    q.d(15, "Un perro guardián por software", [
        FIG("t10_watchdog", "El lazo rearma el temporizador en cada ciclo; al colgarse deja de hacerlo, el temporizador vence y ejecuta la acción segura", 1.5),
        COLS([1.35, 1], [CODE("""
for (;;) {                  /* T = 100 ms */
    rearmar(w, 150);        /* 1,5 periodos */
    controlar();
    suma_ns(&sig, 100000000L);
    clock_nanosleep(CLOCK_MONOTONIC,
            TIMER_ABSTIME, &sig, NULL);
}""", 12)],
            [UL(["Temporizador de **un disparo** que se rearma en cada ciclo",
                 "Si vence: acción segura",
                 "Medido: colgado en el ciclo 3, actúa a los **451 ms** (300 + 150)"], 13.5)]),
        BAND("Si falla el proceso entero, falla el vigilante: añadir un watchdog hardware")],
        """Programa 06_watchdog. rearmar es una sola llamada a timer_settime con it_interval = 0: sustituye el plazo anterior. El plazo se elige mayor que T más el jitter admisible, para no dar falsas alarmas, y menor que el tiempo que la planta tolera sin control. En Linux el watchdog hardware se maneja a través de /dev/watchdog. Es el mecanismo que reiniciaba la Mars Pathfinder.""")
    q.d(15, "Qué mecanismo elegir", [
        TAB([["Mecanismo", "Ventajas", "Inconvenientes", "Uso"],
             ["`clock_nanosleep` absoluto", "Sencillo, con la prioridad del thread", "Un thread por periodo", "**Lazos de control**"],
             ["Temporizador con señal", "Cuenta los overruns", "Máscaras de señal", "Varios sucesos por señales"],
             ["`SIGEV_THREAD`", "Muy poco código", "Crea threads; prioridad poco controlable", "Vigilancia, tareas no críticas"],
             ["`timerfd`", "Se combina con `poll`", "Solo Linux", "Comunicaciones"]], [1.7, 1.9, 1.8, 1.6], 13, [1]),
        CARDS(CARD("✓", "timerfd + poll", "`07_timerfd_poll`: **un solo thread** atiende un periodo de 100 ms, otro de 250 ms y una tubería de alarmas, sin mutex."),
              CARD("!", "Su límite", "Una actividad larga retrasa a todas: no mezclar así lazos de prioridades distintas."))],
        """Para un lazo de control, la respuesta casi siempre es la primera fila. En 07_timerfd_poll, en un segundo se cuentan 10 ciclos de control, 4 de registro y la alarma, enviada a los 330 ms. Al volver de poll se comprueba primero lo más urgente.""")
    q.d(16, "Lista de comprobación de una tarea periódica", [
        TAB([["Aspecto", "Comprobación", "Tema"],
             ["Periodo y plazo", "Justificados por la dinámica de la planta", "1, 9"],
             ["Planificabilidad", "R ≤ D con C medido, bloqueos y margen", "4"],
             ["Prioridad", "`SCHED_FIFO` explícita y verificada al arrancar", "5, 6"],
             ["Memoria", "`mlockall`, pila acotada, sin `malloc` en el lazo", "6"],
             ["Datos compartidos", "Mutex con herencia, secciones cortas, orden global", "7, 8"],
             ["Activación", "Absoluta y con reloj monótono", "10"],
             ["Esperas", "Todas con límite y con acción prevista", "8, 10"],
             ["Vigilancia", "Activaciones perdidas y perro guardián", "10"],
             ["Parada", "Ordenada, con el actuador en estado seguro", "5"],
             ["Ensayo", "J, C y R máximos, con carga y durante mucho tiempo", "1, 9"]], [1.5, 4, .7], 12.5)],
        """Cierre de la asignatura: recorre todos los temas con una única tarea como hilo conductor. Usarla como guía de corrección de la práctica del control PID de un motor.""")
