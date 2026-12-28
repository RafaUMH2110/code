from pptlib import *
def hacer(q):
    # corrige los asteriscos que se veían en el ciclo de vida
    for sh in q.p.slides[7].shapes:
        if sh.has_text_frame and "**" in sh.text_frame.text:
            for p in sh.text_frame.paragraphs:
                for r in p.runs: r.text = r.text.replace("**", ""); r.font.bold = True
    q.indice(7, "Threads periódicos: parada, arranque y periodos perdidos")
    q.indice(8, "Otros servicios, errores frecuentes y resumen")
    q.d(6, "Comprobar errores con una macro", [
        CODE("""
#define CHK(llamada) do {                                          \\
    int e_ = (llamada);                                            \\
    if (e_ != 0) {                                                 \\
        fprintf(stderr, "%s:%d: %s: %s\\n", __FILE__, __LINE__,     \\
                #llamada, strerror(e_));                           \\
        exit(EXIT_FAILURE);                                        \\
    }                                                              \\
} while (0)

CHK(pthread_create(&th, NULL, tarea, NULL));
CHK(pthread_join(th, NULL));""", 12.5),
        CARDS(CARD("✓", "Una línea por llamada", "Indica el fichero, la línea, la función que ha fallado y el motivo."),
              CARD("✓", "Detectar carreras", "`gcc -g -fsanitize=thread` avisa de accesos sin proteger, aunque el resultado haya salido bien."))],
        """Comprobar cada llamada alarga el código y por eso se omite, con malas consecuencias. El do { } while (0) permite usar la macro como una instrucción normal, también dentro de un if sin llaves. #llamada convierte el argumento en texto. Otra herramienta: valgrind --tool=helgrind, que avisa también de órdenes de bloqueo peligrosos.""")
    q.d(12, "Parada ordenada de un lazo de control", [
        COLS([1.35, 1], [CODE("""
#include <stdatomic.h>
static atomic_int parar = 0;

static void *lazo(void *arg) {
    while (!atomic_load(&parar)) {
        esperar_periodo();
        controlar();
    }
    escribir_actuador(U_SEGURA);
    return NULL;
}
/* en main */
atomic_store(&parar, 1);
pthread_join(th, NULL);""", 12.5)],
            [CARDS(CARD("✓", "Estado seguro", "El thread elige dónde termina y deja el actuador en una posición segura."),
                   CARD("!", "Con un int normal", "El compilador puede leerlo una sola vez y el bucle **no termina nunca**."), n=1)]),
        BAND("Un lazo de control nunca debe morir de golpe")],
        """El join espera, como mucho, un periodo más el cómputo. Es preferible a pthread_cancel, que queda para threads bloqueados en una llamada que no se puede despertar de otro modo. Recordar las tres formas correctas de gestionar el final: join si interesa el resultado, detached si es un servicio que acaba solo, e indicador más join si dura todo el programa. Si no se hace ninguna, hay una fuga de pilas y pthread_create acaba devolviendo EAGAIN.""")
    q.d(13, "Dónde pueden estar los parámetros", [
        TAB([["Dónde está el dato", "¿Válido?", "Motivo"],
             ["Variable global o `static`", "Sí", "Vive todo el programa"],
             ["Vector local de `main`, con `join` en `main`", "Sí", "Existe hasta después del `join`"],
             ["Local de una función que crea el thread y retorna", "**No**", "La pila se reutiliza al retornar"],
             ["Memoria de `malloc`", "Sí", "Hay que decidir quién hace `free`"],
             ["La misma variable para todos, cambiada en el bucle", "**No**", "Carrera entre el creador y los threads"]], [2.8, .85, 2.5], 13, [3, 5]),
        CODE("""
/* para un único entero: se copia el valor, no una dirección */
pthread_create(&th[i], NULL, f, (void *)(intptr_t)i);
int id = (int)(intptr_t)arg;                       /* dentro del thread */""", 12.5)],
        """Regla general: el dato debe existir mientras el thread lo use y nadie debe modificarlo sin sincronización. El truco del entero convertido en puntero es válido porque se copia el valor, pero solo sirve para un entero. Relación con el tema 2: las pilas de los threads son privadas por convenio, no por protección.""")
    q.d(17, "Cuánta pila necesita un thread", [
        CARDS(CARD("−", "Si falta", "Desbordamiento: normalmente `SIGSEGV`, porque hay una página de **guarda** al final."),
              CARD("+", "Si sobra", "Con `mlockall` se reserva de verdad en RAM: 20 threads de 8 MiB son **160 MiB**.")),
        UL(["Contiene las variables locales y las llamadas anidadas",
            "Estimación: suma de los marcos (`gcc -fstack-usage`) más un margen",
            "`printf` y otras funciones de biblioteca usan varios KiB",
            "Mínimo: `PTHREAD_STACK_MIN`; con menos, `setstacksize` devuelve `EINVAL`"], 14),
        BAND("Los vectores grandes, fuera de la pila: static o malloc antes del lazo")],
        """El valor por defecto en Linux es 8 MiB, tomado de ulimit -s. En un programa normal no importa, porque solo se ocupa RAM al tocarla; con mlockall(MCL_FUTURE) sí. En FreeRTOS el tamaño de la pila se da al crear la tarea y quedarse corto es uno de los fallos más habituales.""")
    q.d(20, "Detectar periodos perdidos", [
        CODE("""
clock_gettime(CLOCK_MONOTONIC, &ahora);
suma_ns(&siguiente, PERIODO_NS);
if (dif_ns(&siguiente, &ahora) < 0) {              /* siguiente ya ha pasado */
    perdidos++;
    while (dif_ns(&siguiente, &ahora) < 0)         /* saltar a la próxima    */
        suma_ns(&siguiente, PERIODO_NS);           /* activación futura      */
}
clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &siguiente, NULL);""", 12.5),
        CARDS(CARD("!", "Sin detectarlo", "El thread encadena activaciones seguidas con la misma medida: no aporta nada al control."),
              CARD("✓", "Saltando", "Se conserva la **fase**: las activaciones siguen siendo múltiplos exactos de T.")),
        BAND("El contador perdidos se registra y, si crece, provoca una alarma")],
        """Si en un ciclo el cómputo dura más de T, clock_nanosleep vuelve de inmediato porque el instante ya ha pasado. A veces interesa recuperar todas las activaciones (tareas que cuentan o integran); en un lazo de control no. Las tres políticas se comparan en el tema 10. Ejercicio: probarlo con un ciclo de cada diez que dure 250 ms.""")
    q.d(20, "Arranque simultáneo: barreras", [
        FIG("t5_barrera", "Tres threads con inicializaciones de 100, 200 y 300 milisegundos que arrancan a la vez al llegar el último a la barrera", 1.45),
        COLS([1.45, 1], [CODE("""
pthread_barrier_t barrera;
pthread_barrier_init(&barrera, NULL, N);

static void *tarea(void *arg) {
    inicializa();     /* cada uno lo suyo */
    pthread_barrier_wait(&barrera);
    lazo_periodico();
}""", 12)],
            [UL(["Detiene a los threads hasta que llegan los **N**",
                 "Medido: listos a 100, 200 y 300 ms; arrancan a 300,4; 300,4 y 300,3 ms",
                 "Después, un **mismo instante inicial** para todos"], 13.5)])],
        """Programa 08_barrera. Hace falta cuando varios threads periódicos deben guardar una relación de fase. pthread_barrier_wait devuelve 0 a todos menos a uno, que recibe PTHREAD_BARRIER_SERIAL_THREAD: sirve para que un solo thread anote el instante de arranque. Si cada thread leyera su propio reloj al salir, se perdería la fase común.""")
    q.d(20, "Una sola vez y una copia por thread", [
        CODE("""
static pthread_once_t una_vez = PTHREAD_ONCE_INIT;
static _Thread_local int activaciones = 0;      /* una copia por thread      */

static void *tarea(void *arg) {
    int id = *(int *)arg;
    pthread_once(&una_vez, abrir_tarjeta);      /* solo la ejecuta el primero */
    for (int k = 0; k < 1000 * id; k++) activaciones++;
    printf("thread %d: activaciones = %d\\n", id, activaciones);
    return NULL;
}""", 12.5),
        CARDS(CARD(1, "pthread_once", "Inicializa un recurso común, como una tarjeta de E/S. Los demás **esperan** a que termine."),
              CARD(2, "_Thread_local", "Parece global, pero cada thread tiene la suya: sin mutex. `errno` funciona así.")),
        BAND("Salida: tarjeta abierta una vez; 1000, 2000 y 3000 activaciones, sin interferencias", claro=True)],
        """Programa 07_thread_local. _Thread_local es de C11; la interfaz POSIX equivalente es pthread_key_create, pthread_setspecific y pthread_getspecific, que se usa cuando hace falta un destructor que libere el dato al acabar el thread.""")
    q.d(20, "Conjunto de threads (pool)", [
        FIG("t5_pool", "Una cola de trabajos atendida por un conjunto fijo de threads trabajadores", 1.5),
        COLS([1.3, 1], [CODE("""
static void *trabajador(void *arg) {
    for (;;) {
        struct trabajo t = cola_extraer();
        if (t.funcion == NULL) break;
        t.funcion(t.dato);
    }
    return NULL;
}""", 12.5)],
            [UL(["Se crean **al arrancar** y esperan trabajo",
                 "Si calculan: tantos como núcleos. Si esperan E/S: más",
                 "Para terminar: un trabajo vacío por thread y `join`"], 13.5)]),
        BAND("Dentro de un lazo de control no se crean threads: cuesta y puede fallar")],
        """Crear un thread cuesta decenas de microsegundos y puede devolver EAGAIN. La cola es el productor-consumidor del tema 8: cola_extraer se bloquea si está vacía. El pool sirve para trabajos irregulares (peticiones de red, cálculos auxiliares), no para el lazo crítico, que tiene su propio thread.""")
    q.d(20, "Señales en un programa con threads", [
        COLS([1.4, 1], [CODE("""
sigset_t set;
sigemptyset(&set);
sigaddset(&set, SIGINT);
sigaddset(&set, SIGTERM);
pthread_sigmask(SIG_BLOCK, &set, NULL);
pthread_create(&th, NULL, lazo, NULL);

int sig;
sigwait(&set, &sig);      /* espera Ctrl+C  */
atomic_store(&parar, 1);  /* parada ordenada */
pthread_join(th, NULL);""", 12.5)],
            [CARDS(CARD("!", "El problema", "La recibe **cualquier** thread que no la tenga bloqueada: es imprevisible."),
                   CARD("✓", "El patrón", "Bloquearla **antes** de crear los threads, que heredan la máscara, y dedicar uno a esperarla."), n=1)]),
        BAND("Así ninguna señal interrumpe el lazo de control")],
        """La acción de cada señal es común a todo el proceso; la máscara es de cada thread. Junto con el indicador atómico de la parada ordenada, da la estructura completa de main en un programa de control: configurar, crear threads, esperar la señal, avisar y hacer join.""")
