from pptlib import *
def hacer(q):
    q.indice(4, "Semáforos: operaciones P y V, por qué funcionan y usos")
    q.d(6, "Qué hay que proteger en un programa", [
        TAB([["Dato compartido", "Escribe", "Lee", "¿Proteger?"],
             ["Medida y su marca de tiempo", "Adquisición", "Control, registro", "Sí, **juntas**"],
             ["Consigna", "Interfaz de operador", "Control", "Sí"],
             ["Parámetros Kp, Ti, Td del PID", "Interfaz de operador", "Control", "Sí, **los tres juntos**"],
             ["Tabla de calibración", "`main`, antes de crear threads", "Adquisición", "No: solo lectura"],
             ["Error anterior e integral", "Control", "Control", "No: dato privado"]], [2.4, 2.4, 1.7, 1.8]),
        UL(["Método: listar los datos compartidos, anotar quién lee y quién escribe, y buscar las **relaciones entre datos** que siempre deben cumplirse",
            "Leer a la vez no es peligroso; el problema aparece en cuanto **alguien escribe** (condiciones de Bernstein)"], 13.5),
        BAND("La sección crítica es el fragmento mínimo que deja los datos incoherentes")],
        """Antes de elegir un mecanismo hay que saber qué proteger. Pedir a los alumnos que rellenen la última columna antes de mostrarla. El caso de los parámetros del PID es el más interesante: si la interfaz cambia Kp y Ti sin protección, el control puede calcular un periodo con el Kp nuevo y el Ti antiguo, una combinación que nadie ha diseñado y que podría ser inestable. Las variables ligadas por una relación se protegen juntas, con el mismo mecanismo.
Condiciones de Bernstein (1966): dos fragmentos A y B pueden ejecutarse en paralelo si lo que lee A no lo escribe B, lo que escribe A no lo lee B, y no escriben las mismas variables.""")

    q.d(9, "Qué hacen las operaciones P y V", [
        FIG("t7_pv", "Diagrama de flujo de P (decrementa S; si queda negativo, el proceso se suspende en la cola) y de V (incrementa S; si no es positivo, activa a un proceso de la cola)", 2.2),
        CARDS(CARD("P", "Pedir un permiso", "Resta 1 a S. Si no quedaban permisos (S < 0), el proceso se **suspende** en la cola, sin gastar CPU."),
              CARD("V", "Devolver un permiso", "Suma 1 a S. Si alguien esperaba (S ≤ 0), **activa a uno** y le cede el permiso. V nunca suspende."))],
        """Esta es la diapositiva central del tema. Leer el semáforo como una caja de permisos: P toma un permiso y, si no hay, espera a que alguien devuelva uno; V devuelve un permiso y, si hay alguien esperando, se lo entrega directamente.
Los nombres vienen del holandés, la lengua de Dijkstra (1965): V de verhogen, incrementar; P de prolaag, palabra inventada a partir de probeer te verlagen, intentar decrementar.
Aquí se usa la convención de Dijkstra: S se decrementa siempre y puede ser negativa; su valor absoluto es entonces el número de procesos que esperan. En POSIX (tema 8) S no baja de cero. Las dos definiciones son equivalentes.""")

    q.d(9, "Las mismas operaciones con otros nombres", [
        TAB([["Dónde", "P: pedir permiso", "V: devolver permiso"],
             ["Dijkstra", "`P(S)`", "`V(S)`"],
             ["Libros de sistemas operativos", "`wait(S)`, `down(S)`", "`signal(S)`, `up(S)`"],
             ["Semáforos POSIX", "`sem_wait(&s)`", "`sem_post(&s)`"],
             ["Mutex POSIX", "`pthread_mutex_lock(&m)`", "`pthread_mutex_unlock(&m)`"],
             ["FreeRTOS", "`xSemaphoreTake`", "`xSemaphoreGive`"]], [2.3, 2.7, 2.9], 13),
        BAND("En algunos textos V se escribe S, de signal: «operaciones P y S» son P y V"),
        P("Todas siguen el mismo esquema de uso:", 13.5),
        CODE("""
P(S);                 /* sección de entrada: pido permiso  */
  sección crítica     /* solo hay un proceso aquí (S = 1)  */
V(S);                 /* sección de salida: devuelvo permiso */""")],
        """Tabla de traducción para que el alumno reconozca P y V en cualquier libro o sistema. Insistir en que wait y signal de un semáforo no son lo mismo que wait y signal de una variable de condición de un monitor: la señal de una condición se pierde si nadie espera; el V de un semáforo queda guardado en el contador.""")

    q.d(9, "Traza de P y V con tres procesos", [
        FIG("t7_traza", "Cronograma de T1, T2 y T3 que entran por turno en la sección crítica y evolución del valor de S: 1, 0, menos 1, menos 2, menos 1, 0 y 1", 3.2),
        P("Cada V despierta a **uno solo**, por orden de llegada. El valor negativo de S indica cuántos esperan.", 13.5, algn="ctr")],
        """Dibujarla en la pizarra a la vez que se explica. T1 hace P y entra; T2 y T3 hacen P y quedan suspendidos. Cada V despierta a uno solo. Preguntar antes de cada paso cuánto vale S y quién está dentro. En la siguiente diapositiva está la misma traza en forma de tabla.""")

    q.d(9, "La misma traza, paso a paso", [
        TAB([["Operación", "S antes", "S después", "Efecto", "Cola", "Dentro"],
             ["T1: P(S)", "1", "0", "No es < 0: entra", "vacía", "T1"],
             ["T2: P(S)", "0", "−1", "Es < 0: se suspende", "T2", "T1"],
             ["T3: P(S)", "−1", "−2", "Es < 0: se suspende", "T2, T3", "T1"],
             ["T1: V(S)", "−2", "−1", "Es ≤ 0: activa a T2", "T3", "T2"],
             ["T2: V(S)", "−1", "0", "Es ≤ 0: activa a T3", "vacía", "T3"],
             ["T3: V(S)", "0", "1", "Es > 0: nadie esperaba", "vacía", "nadie"]], [1.2, .9, 1, 2.4, 1, .9], 13),
        CARDS(CARD("!", "Nadie se cuela", "T2 no vuelve a comprobar S al despertar: el V de T1 le ha **cedido** el permiso. Si llega T4 en ese momento, se pone en la cola detrás de T3."))],
        """Hacer siempre esta tabla en los ejercicios: valor antes, valor después, cola y quién está dentro. Observar la columna «Dentro»: nunca aparecen dos procesos a la vez. Ejercicio rápido para clase: S inicial 2 y la secuencia P(T1), P(T2), P(T3), V(T1), P(T4), V(T2). Solución: S vale 1, 0, −1, 0, −1, 0; al final están dentro T3 y T4.""")

    q.d(9, "Por qué funcionan: la invariante", [
        BAND("S = S₀ + (nº de V) − (nº de P)          procesos en la cola = máx(0, −S)", 15),
        P("Con S₀ = 1, los procesos que han hecho P y todavía no V son 1 − S. Quitando los de la cola:", 13.5),
        CARDS(CARD(1, "Exclusión mutua", "Si S = 1, no hay nadie dentro. Si S ≤ 0, hay (1 − S) − (−S) = **1**. Nunca puede haber dos."),
              CARD(2, "Progreso", "Si no hay nadie dentro, S = 1 y la cola está vacía: el siguiente P entra **sin esperar**."),
              CARD(3, "Espera limitada", "Con cola FIFO y k procesos delante, se entra tras k + 1 operaciones V como máximo.")),
        P("La demostración solo exige dos cosas: que P y V sean **atómicas** y que todo el que entra acabe haciendo V.", 13.5, DK)],
        """Aquí se responde a «por qué funcionan». Cada P resta uno y cada V suma uno, y como son atómicas no se pierde ninguna: de ahí la invariante. Hacer la cuenta en la pizarra con la traza anterior: tras las tres primeras operaciones nP = 3 y nV = 0, S = −2, hay dos en la cola y 3 − 2 = 1 dentro.
La espera limitada depende de la disciplina de la cola: FIFO (semáforo fuerte) la garantiza. En tiempo real la cola se ordena por prioridad, de modo que solo está acotada para las tareas más prioritarias y hay que calcularla (tema 4).
Generalización: con S₀ = K nunca hay más de K dentro.""")

    q.d(9, "Por qué P y V tienen que ser atómicas", [
        COLS([1.35, 1], [
            P("Si P fuese código normal, con S = 1:", 13.5, DK, True),
            TAB([["", "T1", "T2", "S"],
                 ["1", "lee S (1)", "", "1"], ["2", "", "lee S (1)", "1"],
                 ["3", "calcula 0, escribe", "", "0"], ["4", "", "calcula 0, escribe", "0"],
                 ["5", "0 no es < 0: **entra**", "0 no es < 0: **entra**", "0"]], [.35, 1.9, 1.9, .4], 12, [5])],
            [CARDS(CARD("!", "La carrera se traslada", "Es el mismo fallo que al incrementar un contador: P y V son a su vez secciones críticas sobre el contador y la cola."),
                   CARD("!", "Despertar perdido", "Si V se ejecuta entre «comprobar S» y «suspenderse», no ve a nadie en la cola y el proceso duerme **para siempre**."), n=1)]),
        BAND("Comprobar, decrementar y suspenderse deben ser una única acción indivisible")],
        """Dos fallos distintos si se pierde la atomicidad. A la izquierda, dos procesos en la sección crítica. A la derecha, el despertar perdido, que volverá a salir con sigsuspend (tema 3), con las variables condicionales y con futex (tema 8). Preguntar qué tiene de malo implementar P como while (S <= 0); S--; : no es atómica y además espera de forma activa.""")

    q.d(9, "Cómo se consigue la atomicidad", [
        COLS([1.45, 1], [CODE("""
static void P(semaforo_t *s) {
    nodo_t yo = { 0, NULL };
    entra(s);              /* cerrojo test-and-set */
    s->contador--;
    if (s->contador < 0) { /* no hay permiso       */
        encola(s, &yo);
        sale(s);           /* soltar ANTES de dormir */
        suspender(&yo);
    } else sale(s);
}
static void V(semaforo_t *s) {
    nodo_t *p = NULL;
    entra(s);
    s->contador++;
    if (s->contador <= 0) p = desencola(s);
    sale(s);
    if (p) activar(p);     /* le cede el permiso   */
}""", 11.5)],
            [CARDS(CARD(1, "El hardware", "Una instrucción atómica protege las pocas instrucciones de P y de V."),
                   CARD(2, "El núcleo", "Suspende y activa procesos: la espera larga no gasta CPU."),
                   CARD("✓", "Comprobado", "4 threads × 200 000 incrementos: siempre 800 000. S mínimo −3; S final 1."), n=1)])],
        """Versión resumida de codigo/tema07.../06_semaforo_propio. En un monoprocesador basta con inhibir las interrupciones durante P y V; en un multiprocesador hace falta además un cerrojo con espera activa. Pero esa espera solo dura unas instrucciones, no toda la sección crítica del usuario: ese es el avance del semáforo sobre el cerrojo.
El despertar perdido se evita porque cada nodo tiene un indicador «despierto»: si V llega entre sale(s) y suspender(&yo), el indicador ya vale 1 y el proceso no llega a dormirse. El mínimo de −3 se explica con la invariante: uno dentro y tres en la cola.""")

    q.d(10, "Grafos de precedencia con semáforos", [
        P("Un semáforo a **0** por cada flecha del grafo: V al terminar la tarea de origen, P al empezar la de destino", 14),
        CODE("""
sem ac = 0, bc = 0, cd = 0;            /*   A --ac--> C --cd--> D   */
                                       /*   B --bc--> C             */
A: adquirir_1();  V(ac);
B: adquirir_2();  V(bc);
C: P(ac); P(bc);  calcular();   V(cd);
D: P(cd);         registrar();""", 12.5),
        CARDS(CARD("✓", "El aviso se recuerda", "Si A termina antes de que C llegue a P(ac), S vale 1 y C no espera. El orden de llegada no importa."),
              CARD("!", "Cita de dos procesos", "Cada uno hace **V del otro y después P del suyo**. Si ambos hacen primero P, se bloquean para siempre."))],
        """Generaliza la secuenciación. A y B son dos adquisiciones en paralelo; C es el control, que necesita las dos medidas; D es el registro. Preguntar cuántos semáforos hacen falta para un lazo con dos sensores, un filtro por sensor, un regulador y dos actuadores (respuesta: seis, uno por flecha).""")

    q.d(11, "Lectores y escritores", [
        COLS([1.5, 1], [CODE("""
sem mutex = 1, escribir = 1;
int nlect = 0;

/* lector */
P(mutex);
if (++nlect == 1) P(escribir);  /* el primero */
V(mutex);
leer();               /* varios a la vez      */
P(mutex);
if (--nlect == 0) V(escribir);  /* el último  */
V(mutex);

/* escritor */
P(escribir);  modificar();  V(escribir);""", 12)],
            [UL(["Muchas lecturas a la vez, o **una** escritura en solitario",
                 "El primer lector cierra y el último abre",
                 "P(escribir) lo hace un lector y el V **otro distinto**: un mutex no lo permite"], 13.5),
             CARDS(CARD("!", "Inanición", "Si llegan lectores sin parar, el escritor puede no entrar nunca")),
             BAND("Ya hecho en POSIX: pthread_rwlock_t", claro=True)])],
        """Solución clásica de Courtois (1971). Datos típicos: tabla de parámetros, configuración, mapa. El semáforo mutex solo protege nlect, no la lectura. El programa 07_lectores_escritores, con cuatro lectores y dos escritores, termina con cero lecturas incoherentes y hasta cuatro lectores simultáneos. Ejercicio: añadir un semáforo por el que pasen todos para que un escritor en espera frene a los nuevos lectores.""")

    q.d(12, "Ejemplo: los cinco filósofos", [
        COLS([1, 1.35], [FIG("t7_filosofos", "Mesa redonda con cinco filósofos y cinco tenedores, uno entre cada dos", 2.6)],
            [UL(["Cada filósofo necesita los **dos** tenedores de sus lados",
                 "Si todos toman el izquierdo y se expulsan justo ahí, cada uno espera al vecino: **ciclo de cinco esperas**"], 14),
             TAB([["Condición de Coffman", "Cómo romperla"],
                  ["Exclusión mutua", "Usar copias de los datos"],
                  ["Retención y espera", "Pedir todo de una vez"],
                  ["No expropiación", "`trylock`: soltar y reintentar"],
                  ["Espera circular", "**Orden global** de adquisición"]], [1.3, 1.7], 12, [4])]),
        BAND("Solución: tomar primero el tenedor de menor número, o admitir a cuatro con un semáforo a 4")],
        """Modelo de cualquier sistema en el que cada tarea necesita varios recursos. Con el orden global, el filósofo 4 toma t0 antes que t4 y el ciclo no puede cerrarse. El programa ejercicios/ej7_1_filosofos compara la versión ingenua con la corregida. En tiempo real se usa la prevención, porque la evitación (algoritmo del banquero) y la detección con recuperación no dan tiempos acotados.""")

    q.d(13, "Herencia y techo de prioridad", [
        FIG("t7_techo", "Cronograma: L toma el recurso R y sube al techo; H se activa en t igual a 2 y espera hasta t igual a 3, cuando L libera R; después H ejecuta sin interrupciones", 1.5),
        TAB([["", "Herencia", "Techo inmediato"],
             ["Cuándo sube la prioridad", "Al bloquearse una tarea más prioritaria", "Siempre, al tomar el recurso"],
             ["Bloqueos por activación", "Hasta uno por recurso", "Como mucho **uno**, antes de empezar"],
             ["Interbloqueo (una CPU)", "No lo evita", "Lo evita"],
             ["POSIX", "`PTHREAD_PRIO_INHERIT`", "`PTHREAD_PRIO_PROTECT`"]], [1.6, 2.4, 2.4], 12),
        BAND("El bloqueo máximo B es la sección crítica más larga de las tareas menos prioritarias")],
        """En la figura, L toma R y sube de inmediato al techo, que es la prioridad de H. H se activa en t = 2 pero no expulsa a L hasta que esta libera R en t = 3; a partir de ahí ejecuta seguida, porque cuando pide R está necesariamente libre. Ese B se suma al tiempo de respuesta en el análisis del tema 4. Precisión sobre la banda: solo cuentan las secciones críticas de recursos cuyo techo sea igual o superior a la prioridad de la tarea que se analiza.""")

    q.d(16, "Qué mecanismo elegir", [
        TAB([["Necesidad", "Mecanismo recomendado"],
             ["Contador o indicador compartido", "Variable atómica (`stdatomic.h`)"],
             ["Estructura compartida entre threads", "**Mutex** con herencia de prioridad"],
             ["Esperar a que se cumpla una condición", "Mutex y **variable condicional**"],
             ["Avisar de un evento, también desde una señal", "**Semáforo** a 0"],
             ["K recursos iguales", "**Semáforo** a K"],
             ["Muchos lectores y pocos escritores", "Cerrojo de lectores-escritores"],
             ["Flujo de datos u órdenes entre procesos", "Tubería o **cola de mensajes**"],
             ["Gran volumen de datos entre procesos", "**Memoria compartida** y semáforo"]], [1.2, 1.2], 13),
        BAND("Empezar por el mecanismo de más alto nivel que resuelva el problema")],
        """Sirve de guía para las prácticas y de repaso del tema. Un paso de mensajes bien diseñado, en el que cada dato tiene un único dueño, elimina la mayoría de las secciones críticas; la memoria compartida se reserva para cuando el volumen o la latencia lo exigen.""")
