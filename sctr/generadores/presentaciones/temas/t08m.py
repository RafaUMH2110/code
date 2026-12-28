from pptlib import *
def hacer(q):
    q.indice(1, "El problema (carreras) y su solución: operaciones P y V")
    q.indice(2, "Por qué funcionan P y V, y mecanismos POSIX")
    q.notas_mas(2, "Las operaciones P y V se explican antes de la API porque lock y unlock son exactamente esas dos operaciones.")

    q.d(4, "La solución: las operaciones P y V", [
        P("Dijkstra (1965): un contador de **permisos** S que solo se toca con dos operaciones indivisibles", 14),
        CARDS(CARD("P", "P(S): pedir permiso", ["Si **S > 0**: resta 1 y continúa", "Si **S = 0**: se suspende en la cola, sin gastar CPU", "En POSIX: `pthread_mutex_lock`"]),
              CARD("V", "V(S): devolver permiso", ["Si hay alguien en la cola: **activa a uno**", "Si no hay nadie: suma 1 a S", "En POSIX: `pthread_mutex_unlock`"])),
        CODE("""
S = 1;                 /* un único permiso: el mutex está libre */
P(S);                  /* entrada: lo tomo, o espero            */
  sección crítica
V(S);                  /* salida: lo devuelvo (nunca bloquea)   */""", 12.5),
        BAND("Un solo permiso: solo puede haber un thread dentro")],
        """Diapositiva central: el mutex es un semáforo con un solo permiso y con propietario. Un permiso, un thread dentro. En otros textos V aparece como signal, abreviada S, así que «operaciones P y S» son P y V; también se llaman down/up o wait/post.
Convención POSIX: S no baja de cero y los que esperan se cuentan aparte. En el tema 7 se usó la de Dijkstra, en la que S puede ser negativa e indica cuántos esperan. Son equivalentes.""")

    q.d(4, "El contador, protegido con P y V", [
        TAB([["", "T1", "T2", "S", "contador"],
             ["1", "P(S): S > 0, entra", "", "0", "5"],
             ["2", "carga: reg1 = 5", "", "0", "5"],
             ["3", "(expulsado)", "P(S): S = 0, **se suspende**", "0", "5"],
             ["4", "suma y almacena: 6", "", "0", "6"],
             ["5", "V(S): **activa a T2**", "pasa a preparado", "0", "6"],
             ["6", "", "carga: reg2 = 6", "0", "6"],
             ["7", "", "suma y almacena: 7", "0", "7"],
             ["8", "", "V(S): nadie espera", "1", "**7**"]], [.35, 2.3, 2.6, .5, .9], 12.5, [3]),
        UL(["T1 es expulsado en el peor momento, pero T2 **no puede leer el valor a medias**",
            "Paso 5: S no pasa a 1; el permiso va directamente de T1 a T2"], 13.5)],
        """Comparar línea a línea con la diapositiva de la condición de carrera: el entrelazado es el mismo, con la expulsión entre la carga y el almacenamiento, pero ahora el resultado es 7. Detenerse en el paso 3, que es donde P hace su trabajo.
Matiz para quien pregunte: por rendimiento, las implementaciones reales permiten a veces que un thread en ejecución se adelante al que acaban de despertar. La exclusión mutua se mantiene, pero el orden de entrada no es estrictamente FIFO.""")

    q.d(4, "Por qué funcionan P y V", [
        CARDS(CARD(1, "Son atómicas", "Comprobar S y restarle 1 es una sola acción. Si no, dos threads podrían ver S = 1 y entrar los dos."),
              CARD(2, "Suspenden al que espera", "No gasta CPU y deja ejecutar al que tiene el recurso, aunque sea **menos prioritario**."),
              CARD(3, "V se recuerda", "Si nadie espera, el permiso queda en el contador: no se pierde ningún aviso.")),
        P("Demostración: el permiso está siempre en un único sitio, o en el contador o en manos de un thread:", 13.5),
        BAND("S + (threads dentro de la sección crítica) = 1", 16),
        UL(["**Exclusión mutua**: threads dentro ≤ 1, porque S nunca es negativo",
            "**Progreso**: si no hay nadie dentro, S = 1 y el siguiente P no espera",
            "**Espera acotada**: si la cola no olvida a nadie y todos acaban haciendo V"], 13.5)],
        """Responde a «qué hacen y por qué funcionan». Basta con que falle una de las tres propiedades para que el esquema deje de ser correcto. Contraejemplos para cada una:
1. Sin atomicidad: while (ocupado); ocupado = 1; deja pasar a dos threads.
2. Con espera activa y una sola CPU: un thread más prioritario que espere impide que el otro termine, y el cerrojo no se libera nunca.
3. Sin memoria: es lo que ocurre con la señal de una variable condicional si nadie espera, y por eso siempre va acompañada de una condición y un while.""")

    q.d(4, "Qué ocurre si P y V se usan mal", [
        TAB([["Error (S inicial = 1)", "Qué pasa con el permiso", "Consecuencia"],
             ["Falta el V: un `return` antes de liberar", "Se pierde", "Nadie vuelve a entrar: **bloqueo**"],
             ["Falta el P", "Se entra sin él y V crea otro", "Dos threads dentro"],
             ["V en lugar de P", "Dos permisos de más", "Exclusión rota **sin aviso**"],
             ["P dos veces en el mismo thread", "Pide el que ya tiene", "Se bloquea a sí mismo"],
             ["Unos accesos con P y V y otros sin ellos", "No todos lo piden", "La carrera sigue ahí"]], [2.4, 2, 2.1], 12.5),
        CARDS(CARD("!", "Es un convenio", "P y V no protegen el dato por sí mismas: solo sirven si **todos** los threads que lo usan las respetan."),
              CARD("✓", "Ventaja del mutex", "Tiene propietario: con el tipo ERRORCHECK, el V de más y el doble P **devuelven un error**."))],
        """Pedir a los alumnos que predigan la consecuencia de cada error antes de verla: se deduce contando permisos. El programa 08_v_de_mas (carpeta de semáforos) hace un V de más: el valor sube a 2 y se cuentan dos threads dentro a la vez sin que ninguna función devuelva un error. Con un mutex ERRORCHECK ese mismo fallo devuelve EPERM.""")

    q.d(5, "P y V en las funciones POSIX", [
        TAB([["Operación", "Mutex", "Semáforo"],
             ["Crear con S = 1", "`pthread_mutex_init`", "`sem_init(&s, 0, 1)`"],
             ["P(S)", "`pthread_mutex_lock`", "`sem_wait`"],
             ["P sin bloqueo", "`pthread_mutex_trylock`", "`sem_trywait`"],
             ["P con plazo", "`pthread_mutex_timedlock`", "`sem_timedwait`"],
             ["V(S)", "`pthread_mutex_unlock`", "`sem_post`"],
             ["Quién puede hacer V", "Solo el que hizo P (propietario)", "Cualquier thread o proceso"]], [1.6, 2.5, 2.2], 13.5, [2, 5]),
        BAND("Datos compartidos: mutex. Avisos y recuento de recursos: semáforo")],
        """Tabla de correspondencia. La última fila es la diferencia esencial: como el mutex tiene propietario, el sistema puede aplicar herencia de prioridad (sabe a quién acelerar) y detectar errores de uso. El semáforo se estudia en la segunda presentación de este tema.""")

    q.d(5, "Cómo se implementan P y V en Linux", [
        COLS([1.35, 1], [FIG("t8_futex", "Camino rápido, con una instrucción atómica sin entrar en el núcleo, y camino lento, con la llamada futex para suspender o despertar", 2.5)],
            [TAB([["Pareja P + V sin competencia", "ns"],
                  ["`lock` + `unlock`", "**12**"], ["Con herencia de prioridad", "17"], ["`sem_wait` + `sem_post`", "15"], ["Suma atómica (referencia)", "5"]], [3, .6], 12.5),
             UL(["Permiso libre: una instrucción atómica, **sin entrar en el núcleo**",
                 "Permiso ocupado: `futex` suspende al thread; dos cambios de contexto (µs)"], 13)]),
        BAND("El mutex es barato; lo caro es la competencia: secciones críticas cortas")],
        """futex significa fast userspace mutex. futex(WAIT) recibe el valor que el thread cree que tiene el contador y, antes de dormirlo, comprueba de forma atómica que sigue siendo ese; si ha cambiado, vuelve y se reintenta. Así se evita el despertar perdido: que V se ejecute justo entre la comprobación y la suspensión.
Los tiempos se midieron en Linux x86-64 sobre una máquina virtual; repetir la medida en el equipo del laboratorio y comparar órdenes de magnitud, no cifras exactas.""")

    q.d(12, "Granularidad: copiar y soltar", [
        COLS([1.45, 1], [CODE("""
/* control: copiar y soltar */
pthread_mutex_lock(&m_param);
struct param p = compartido;   /* ns dentro */
pthread_mutex_unlock(&m_param);
u = calcula_pid(&p, ref, y);   /* fuera     */

/* operador: preparar fuera y publicar */
struct param nuevo = leer_formulario();
if (valido(&nuevo)) {
    pthread_mutex_lock(&m_param);
    compartido = nuevo;
    pthread_mutex_unlock(&m_param);
}""", 12)],
            [TAB([["", "Un mutex para todo", "Un mutex por dato"],
                  ["Sencillez", "Alta", "Exige un orden"],
                  ["Concurrencia", "Baja", "Alta"],
                  ["Bloqueo de otras tareas", "Más largo", "Más corto"]], [1.35, 1, 1], 11.5),
             P("Regla práctica: un mutex por **estructura coherente** (medidas, consignas, parámetros).", 13.5)]),
        BAND("Dentro de la sección crítica solo se copia; se calcula fuera")],
        """La estructura se copia entera, de modo que el control nunca ve una mezcla de parámetros antiguos y nuevos. La sección crítica dura decenas de nanosegundos, así que el bloqueo que sufre el lazo de control es despreciable. Con mutex muy finos aumenta el riesgo de interbloqueo: al necesitar dos, hay que fijar un orden global.""")

    q.d(15, "Por qué while y no if", [
        P("Dos consumidores, C1 y C2, y un solo dato en el buffer:", 14),
        TAB([["", "Consumidor C1", "Consumidor C2", "Productor", "contador"],
             ["1", "ve 0, `cond_wait`", "", "", "0"],
             ["2", "", "", "inserta, `signal`, `unlock`", "1"],
             ["3", "despierta; espera el mutex", "llega antes: toma el mutex", "", "1"],
             ["4", "", "ve 1, extrae, `unlock`", "", "0"],
             ["5", "obtiene el mutex: ¡**vacío**!", "", "", "0"]], [.35, 2.2, 2.2, 2.1, .9], 12.5, [5]),
        CARDS(CARD("!", "Con if", "C1 extrae de un buffer vacío. También falla con los despertares espurios que permite POSIX."),
              CARD("✓", "Con while", "C1 vuelve a comprobar, ve 0 y espera de nuevo. Siempre es correcto."))],
        """signal no entrega la condición, solo un aviso de que quizá se cumpla (semántica de Mesa). Entre el signal y el momento en que C1 recupera el mutex puede colarse otro thread. En la semántica de Hoare, la de los libros clásicos, el despertado entra inmediatamente y bastaría un if; ni POSIX ni Java la usan.
Recordar también por qué cond_wait suelta el mutex y se suspende de forma atómica: para no perder una señal enviada entre los dos pasos.""")

    q.d(15, "signal o broadcast", [
        CARDS(CARD(1, "pthread_cond_signal", ["Despierta al menos a **uno**", "Suficiente si **cualquiera** de los que esperan puede aprovechar el cambio y solo **uno** puede hacerlo", "Ejemplo: hay un dato nuevo en el buffer"]),
              CARD(2, "pthread_cond_broadcast", ["Despierta a **todos**; toman el mutex de uno en uno y vuelven a comprobar", "Necesario si esperan **condiciones distintas** o el cambio sirve a **varios**", "Ejemplos: fin de programa, cambio de modo"])),
        CODE("""
pthread_mutex_lock(&m);
terminar = 1;                       /* todos los que esperan deben enterarse */
pthread_cond_broadcast(&hay_trabajo);
pthread_mutex_unlock(&m);""", 12),
        BAND("En caso de duda, broadcast con while siempre es correcto; signal es más eficiente")],
        """Si varios threads esperan condiciones distintas en la misma variable, signal podría despertar justo al que no le sirve, y el programa se quedaría parado. En tiempo real, despertar a muchos threads para que solo avance uno añade cambios de contexto y jitter: por eso conviene una variable condicional por cada condición.""")

    q.d(15, "P y V con un mutex y una condición", [
        COLS([1.4, 1], [CODE("""
static void P(sem_mon_t *s) {
    pthread_mutex_lock(&s->m);
    while (s->valor == 0)
        pthread_cond_wait(&s->hay, &s->m);
    s->valor--;
    pthread_mutex_unlock(&s->m);
}
static void V(sem_mon_t *s) {
    pthread_mutex_lock(&s->m);
    s->valor++;
    pthread_cond_signal(&s->hay);
    pthread_mutex_unlock(&s->m);
}""", 12)],
            [UL(["El **mutex** hace atómicas P y V",
                 "La **condición** suspende y despierta",
                 "El **entero** recuerda los permisos"], 14),
             CARDS(CARD("✓", "Comprobado", "Con K = 3 y ocho threads, nunca hay más de tres dentro y el valor final es 3."))]),
        BAND("Semáforo y monitor tienen la misma potencia: cada uno se construye con el otro")],
        """Programa 07_semaforo_monitor. Es la mejor forma de ver qué hay dentro de P y V, porque cada pieza está a la vista y se corresponde con una de las tres propiedades explicadas al principio. signal se envía siempre, haya o no alguien esperando: si no hay nadie se pierde, pero no importa, porque el permiso ha quedado guardado en valor. Ejercicio: modificar V para devolver n permisos de una vez; hace falta broadcast.""")

    q.d(17, "La inversión de prioridad, medida", [
        FIG("t8_herencia", "Cronogramas de H, M y L sin herencia y con herencia de prioridad", 1.9),
        TAB([["Protocolo del mutex", "Espera teórica de H", "Medida"],
             ["`PTHREAD_PRIO_NONE`", "30 (resto de L) + 100 (M) = 130 ms", "**130,2 ms**"],
             ["`PTHREAD_PRIO_INHERIT`", "30 ms (resto de L)", "**30,1 ms**"]], [1.6, 2.2, 1], 13),
        BAND("Sin herencia, la espera de H depende de M, que ni siquiera usa el mutex")],
        """Programa 09_inversion_medida: tres threads SCHED_FIFO en una CPU. L toma el mutex en t = 0 con una sección crítica de 40 ms, H lo pide en t = 10 ms y M ocupa la CPU 100 ms desde t = 20 ms. Pedir a los alumnos que predigan la espera de H si M dura 50 o 200 ms: sin protocolo, 80 y 230 ms; con herencia sigue siendo 30 ms. Se midieron 80,2 y 230,3 ms, y 30,2 y 30,1 ms. La figura es ilustrativa y no está a la escala de la medida. Basta con cambiar un atributo al inicializar el mutex.""")

    q.d(18, "Mutex robustos", [
        P("Si un proceso termina con el mutex tomado, los demás se bloquean **para siempre**. Con el atributo robusto, el siguiente `lock` lo obtiene y avisa:", 14),
        CODE("""
pthread_mutexattr_setrobust(&ma, PTHREAD_MUTEX_ROBUST);
/* ... */
int e = pthread_mutex_lock(&m);
if (e == EOWNERDEAD) {             /* el propietario murió con él tomado */
    reparar_datos();               /* p. ej. volver a valores seguros    */
    pthread_mutex_consistent(&m);  /* el mutex vuelve a ser utilizable   */
}
/* sección crítica */
pthread_mutex_unlock(&m);""", 12.5),
        BAND("Completa al proceso supervisor del tema 3: al relanzar un proceso caído, sus mutex se recuperan")],
        """Tiene sentido sobre todo con mutex en memoria compartida entre procesos (atributo pshared). EOWNERDEAD significa que el dato puede estar a medias: quien lo recibe debe repararlo. Si se hace unlock sin llamar antes a pthread_mutex_consistent, el mutex queda inutilizable y los siguientes lock devuelven ENOTRECOVERABLE.""")

    q.d(18, "Cerrojos de lectores-escritores", [
        CODE("""
pthread_rwlock_t rw = PTHREAD_RWLOCK_INITIALIZER;
pthread_rwlock_rdlock(&rw);  leer();       pthread_rwlock_unlock(&rw);   /* varios a la vez */
pthread_rwlock_wrlock(&rw);  modificar();  pthread_rwlock_unlock(&rw);   /* en solitario    */""", 12),
        COLS([1, 1.1], [TAB([["4 threads, 100 lecturas de 1 ms", "Tiempo"], ["Con mutex", "453 ms"], ["Con rwlock", "**113 ms**"]], [2.4, 1], 13.5, [2])],
            [UL(["Muchos lectores a la vez **o** un único escritor",
                 "Solo compensa con lecturas largas y frecuentes",
                 "Para copiar una estructura pequeña, el mutex es más rápido"], 14)]),
        CARDS(CARD("!", "Cuidado en tiempo real", "Un rwlock **no admite herencia de prioridad**. En los lazos críticos se prefiere un mutex con «copiar y soltar»."))],
        """Es la solución de lectores y escritores del tema 7, ya implementada. Programa 08_rwlock: con mutex las 400 lecturas se hacen una detrás de otra (unos 450 ms); con rwlock los cuatro threads leen en paralelo (unos 113 ms).""")
