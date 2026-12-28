from pptlib import *
def hacer(q):
    q.indice(1, "Semáforos: qué hacen P y V y por qué funcionan")
    q.d(3, "P y V en acción: una traza real", [
        COLS([1, 1.05], [CODE("""
T1: P(S) con S = 1 -> entra
T1:   dentro, S = 0
T2: P(S) con S = 0 -> se bloquea
T3: P(S) con S = 0 -> se bloquea
T1: V(S)
T2:   dentro, S = 0
T2: V(S)
T3:   dentro, S = 0
T3: V(S)
final: S = 1""", 13, True)],
            [UL(["Tres threads llegan a los 20, 40 y 60 ms a una sección crítica de 100 ms",
                 "Mientras hay cola, **S sigue en 0**: el permiso que devuelve un V lo toma el que esperaba",
                 "Solo el **último** V, sin nadie en la cola, deja S en 1",
                 "Nunca hay dos threads dentro"], 14)]),
        BAND("P: hay permiso, lo tomo; no hay, me suspendo.   V: lo devuelvo y nunca me bloqueo")],
        """Ejecutar en clase 07_traza_pv. Seguir la salida línea a línea y preguntar en cada una quién está dentro y quién en la cola. En algunos textos V se llama signal y se abrevia S: «operaciones P y S» son P y V. En el tema 7 se usó la convención de Dijkstra, con S negativa mientras hay cola; en POSIX S se queda en 0 y los que esperan se cuentan aparte.""")

    q.d(3, "Por qué funcionan P y V", [
        BAND("permisos libres (S) + permisos en uso = valor inicial", 16),
        CARDS(CARD(1, "Son atómicas", "Dos P simultáneas no pueden llevarse el **mismo** permiso, ni dos V perder una suma."),
              CARD(2, "Suspenden", "El que espera no gasta CPU y deja trabajar al que tiene que hacer el V."),
              CARD(3, "V se recuerda", "Si nadie espera, el permiso queda en el contador. No importa quién llegue antes.")),
        TAB([["Valor inicial", "Qué garantiza la cuenta de permisos"],
             ["1", "Como máximo **un** thread entre P y V: exclusión mutua"],
             ["K", "Como máximo **K** threads entre P y V: K recursos"],
             ["0", "P no termina hasta que alguien haga V: **orden** entre dos threads"]], [1, 4.4], 13)],
        """Los permisos no se crean ni se destruyen por error si P y V son atómicas y se usan por parejas: de esa cuenta salen los tres patrones de uso. Relacionarlo con la diapositiva de patrones según el valor inicial.
Comparar con una variable condicional: su señal se pierde si nadie espera; el V de un semáforo, no. Por eso un semáforo a 0 sirve para avisar de un evento aunque el receptor todavía no haya llegado.""")

    q.d(3, "Un V de más rompe la exclusión mutua", [
        COLS([1.15, 1], [CODE("""
sem_init(&s, 0, 1);
sem_post(&s);        /* V de más: S = 2 */

/* T1 y T2 */
sem_wait(&s);        /* ¡pasan los dos! */
seccion_critica();
sem_post(&s);""", 13)],
            [CARDS(CARD("!", "Sin ningún aviso", "Todas las funciones devuelven 0. El programa cuenta **dos threads dentro** a la vez."),
                   CARD("!", "Y al revés", "Si falta un V (un `return` antes de tiempo), el permiso se pierde y nadie vuelve a entrar."), n=1)]),
        BAND("El semáforo no tiene propietario: para proteger datos entre threads, mejor un mutex")],
        """Programa 08_v_de_mas. El error habitual es hacer sem_post en una rama en la que no se había hecho sem_wait, o repetirlo en el tratamiento de un error. Un mutex con tipo ERRORCHECK habría devuelto EPERM.""")

    q.d(6, "Usar bien sem_wait y sem_getvalue", [
        CODE("""
/* P robusta: una señal puede interrumpir la espera */
while (sem_wait(&s) == -1) {
    if (errno != EINTR) { perror("sem_wait"); exit(1); }
}                                        /* EINTR: se repite, no es un error */""", 12.5),
        COLS([1, 1], [CODE("""
/* INCORRECTO */
sem_getvalue(&s, &v);
if (v > 0)
    sem_wait(&s);   /* puede bloquear */""", 12)], [CODE("""
/* CORRECTO */
if (sem_trywait(&s) == 0)
    usar_recurso();
else  /* EAGAIN: no había permiso */;""", 12)]),
        CARDS(CARD("!", "El valor leído ya es viejo", "Entre `sem_getvalue` y `sem_wait` otro thread puede haberse llevado el permiso. Sirve para depurar, **no para decidir**."))],
        """Dos fallos típicos. El primero aparece al añadir un temporizador o un manejador de señales a un programa que funcionaba: sem_wait vuelve con EINTR sin haber tomado el permiso y, si no se comprueba, se entra sin él. El segundo es comprobar y actuar en dos pasos: vuelve a ser una condición de carrera.""")

    q.d(16, "K recursos iguales: canales A/D", [
        COLS([1.55, 1], [CODE("""
int tomar_canal(void) {
    sem_wait(&libres);      /* hay uno seguro */
    pthread_mutex_lock(&m);
    int c = 0;
    while (ocupado[c]) c++; /* ¿cuál es?      */
    ocupado[c] = 1;
    pthread_mutex_unlock(&m);
    return c;
}
void soltar_canal(int c) {
    pthread_mutex_lock(&m);
    ocupado[c] = 0;
    pthread_mutex_unlock(&m);
    sem_post(&libres);      /* al final       */
}""", 12)],
            [CARDS(CARD("S", "Semáforo a K", "Cuenta **cuántos** canales quedan y hace esperar si no hay."),
                   CARD("M", "Mutex", "Protege la tabla que dice **cuál** está libre."),
                   CARD("!", "El orden importa", "Con `sem_post` antes de marcarlo libre, otro no lo encontraría."), n=1)])],
        """Programa ejercicios/ej3_2_recurso_multiple.c, con tres canales A/D. El semáforo cuenta, pero no dice qué recurso está libre: la tabla es un dato compartido y necesita su propio mutex. Si se hiciera sem_post antes de marcar el canal como libre, otro thread pasaría el sem_wait sin encontrar ninguno y el while se saldría de la tabla.""")

    q.d(19, "Despertar a un thread desde una señal", [
        CODE("""
static sem_t evento;                         /* sem_init(&evento, 0, 0) */
static void manejador(int sig) {             /* corto: solo avisa       */
    (void)sig; int e = errno;  sem_post(&evento);  errno = e;
}
static void *th_evento(void *arg) {          /* con su propia prioridad */
    for (;;) {
        while (sem_wait(&evento) == -1 && errno == EINTR) ;
        tratar_alarma();                     /* aquí ya vale todo       */
    }
}""", 12.5),
        CARDS(CARD("✓", "Tratamiento diferido", "`sem_post` es la única operación de sincronización permitida en un manejador. Así avisan también las interrupciones en un SOTR."),
              CARD("✓", "No se pierden avisos", "Tres señales durante el tratamiento de la primera son **tres pasadas más**: el semáforo cuenta."))],
        """Un manejador de señal no puede tomar un mutex, ni llamar a printf o malloc: podría interrumpir al thread que ya los tiene. El patrón es el mismo de los SOTR con interrupciones hardware: la rutina de servicio señala un semáforo y una tarea con la prioridad adecuada hace el trabajo. Matiz: las señales normales iguales y pendientes se funden en una antes de entregarse; lo que el semáforo conserva son las que han llegado a ejecutar el manejador.""")

    q.d(20, "Guía de decisión", [
        TAB([["Pregunta", "Mecanismo"],
             ["¿Es un único contador o indicador?", "Variable **atómica**"],
             ["¿Se protegen datos y el mismo thread entra y sale?", "**Mutex**, con herencia si hay distintas prioridades"],
             ["¿Hay que esperar a que los datos cumplan una condición?", "**Mutex y variable condicional**"],
             ["¿Un thread avisa a otro, o se cuentan recursos?", "**Semáforo** a 0 o a K"],
             ["¿Participan procesos distintos?", "**Semáforo nombrado**, o `pshared` en memoria compartida"],
             ["¿Puede no llegar nunca el evento?", "La variante **con plazo**: `sem_timedwait`…"]], [1.25, 1.25], 13.5),
        BAND("Proteger datos: mutex.   Avisar o contar: semáforo")],
        """Recorrer las preguntas en orden con ejemplos de la práctica: el indicador de parada, los parámetros del PID, el buffer de registro, la alarma, el proceso supervisor y la espera del sensor.""")
