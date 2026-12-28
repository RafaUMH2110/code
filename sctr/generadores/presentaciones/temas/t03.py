from pptlib import *
def hacer(q):
    q.indice(6, "Señales: kill, sigaction, máscaras y espera síncrona")
    q.d(4, "errno y las llamadas interrumpidas", [
        COLS([1, 1.05], [TAB([["errno", "Significado"], ["`EAGAIN`", "Límite de procesos alcanzado"], ["`EINTR`", "Interrumpida por una señal"], ["`ECHILD`", "No quedan hijos que esperar"],
              ["`ENOENT`", "No existe el fichero (`exec`)"], ["`EACCES`", "Sin permiso de ejecución"], ["`ESRCH`", "No existe ese proceso (`kill`)"]], [1, 2.4], 12.5, [2])],
            [CODE("""
pid_t p;
do p = waitpid(hijo, &estado, 0);
while (p == -1 && errno == EINTR);""", 12),
             CARDS(CARD("!", "EINTR no es un error", "Una señal con manejador despierta a `read`, `wait` o `sem_wait` antes de tiempo: hay que **repetir** la llamada."))]),
        BAND("strace ./programa muestra todas las llamadas al sistema con sus resultados")],
        """EINTR es un fallo típico en programas que funcionaban hasta que se les añadió un temporizador. Coste de una llamada: del orden de cien nanosegundos, frente a un nanosegundo de una llamada a función; por eso printf acumula texto en un buffer y solo llama a write de vez en cuando. Demostración: strace sobre el ejemplo de fork.""")
    q.d(8, "Traza de un fork en bucle", [
        CODE("for (i = 0; i < 3; i++) fork();", 14),
        TAB([["Vuelta", "Quién ejecuta fork", "Procesos nuevos", "Total"],
             ["i = 0", "A", "B", "2"], ["i = 1", "A, B", "C (de A), D (de B)", "4"], ["i = 2", "A, B, C, D", "E (de A), F (de B), G (de C), H (de D)", "**8**"]], [.8, 1.6, 3.2, .7], 13.5),
        CARDS(CARD("?", "printf detrás de fork, en el bucle", "Se ejecuta 2 + 4 + 8 = **14** veces."),
              CARD("?", "if (fork() && fork())", "Solo el padre de la primera evalúa la segunda: **3** procesos en total.")),
        BAND("Cada hijo continúa con el valor de i que tenía su padre al crearlo", claro=True)],
        """Método para los ejercicios de examen: una tabla con los procesos vivos al final de cada vuelta. B solo da las vueltas 1 y 2, y E ninguna. En la expresión con &&, la primera llamada devuelve 0 en el hijo, que no evalúa la segunda.""")
    q.d(8, "Qué hereda el hijo: buffers y ficheros", [
        COLS([1, 1], [CODE("""
printf("inicio\\n");
fflush(stdout);   /* vaciar antes */
fork();
printf("fin\\n");""", 12.5),
             CARDS(CARD("!", "Texto duplicado", "Sin `fflush`, y con la salida a un fichero, «inicio» sale **dos** veces: se copia el buffer."))],
            [CARDS(CARD(1, "Ficheros abiertos", "Se comparten con su posición: si el hijo escribe, el padre continúa **detrás**, no encima."),
                   CARD("!", "Con threads", "El hijo tiene **un solo thread**. Un mutex tomado por otro queda tomado para siempre."), n=1)]),
        BAND("Crear los procesos antes que los threads, o llamar a exec justo después de fork")],
        """Demostrar con ./programa y ./programa > salida.txt; cat salida.txt. En el terminal el buffer se vacía en cada salto de línea; en un fichero, no. Gracias a la herencia de descriptores funcionan las tuberías entre padre e hijo (tema 7) y las redirecciones de la consola. O_CLOEXEC evita que un programa ejecutado con exec herede el descriptor.""")
    q.d(11, "Recoger a los hijos con SIGCHLD", [
        CODE("""
static void al_morir_hijo(int sig) {
    (void)sig;  int guardado = errno;         /* waitpid puede cambiarlo */
    while (waitpid(-1, NULL, WNOHANG) > 0)    /* varios hijos, una señal */
        recogidos++;
    errno = guardado;
}
/* en main */
sa.sa_handler = al_morir_hijo;
sa.sa_flags = SA_RESTART | SA_NOCLDSTOP;      /* reanuda llamadas interrumpidas */
sigaction(SIGCHLD, &sa, NULL);""", 12.5),
        CARDS(CARD("!", "Por qué while y no if", "Las señales normales **no se encolan**: si dos hijos mueren a la vez puede llegar una sola `SIGCHLD`."),
              CARD("✓", "Sin interés por el resultado", "`signal(SIGCHLD, SIG_IGN)`: el núcleo elimina a los hijos sin dejar zombies."))],
        """Para un padre que tiene su propio trabajo periódico y no puede bloquearse en wait. Programa 07_sigchld: los cuatro hijos terminan de dos en dos y se recogen todos mientras el padre completa 21 ciclos. Alternativas: waitpid de un hijo concreto si importa el orden; wait hasta que devuelva −1 si el padre no tiene otra cosa que hacer.""")
    q.d(13, "Redirecciones: entre fork y exec", [
        CODE("""
if (fork() == 0) {                            /* sort < datos.txt > salida.txt */
    int in  = open("datos.txt", O_RDONLY);
    int out = open("salida.txt", O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (in == -1 || out == -1) { perror("open"); _exit(1); }
    dup2(in, STDIN_FILENO);   close(in);      /* 0 -> datos.txt  */
    dup2(out, STDOUT_FILENO); close(out);     /* 1 -> salida.txt */
    execlp("sort", "sort", (char *)NULL);
    perror("execlp"); _exit(127);
}""", 12.5),
        TAB([["exec conserva", "exec pierde"],
             ["PID, PPID, usuario, directorio", "Código, datos, heap y pila"],
             ["Descriptores abiertos (salvo `O_CLOEXEC`)", "Los demás threads"],
             ["Política de planificación, prioridad, afinidad", "Manejadores de señal y `mlockall`"]], [1.1, 1], 12.5)],
        """Que fork y exec sean dos pasos permite preparar el entorno del nuevo programa entre uno y otro. sort no sabe nada de la redirección. En el mismo punto se puede fijar la prioridad de tiempo real, que es lo que hace la orden chrt (tema 6). Ejercicio: ls -l | wc -l con dos hijos, una tubería y dup2.""")
    q.d(13, "Ejemplo: proceso supervisor", [
        COLS([1.08, 1], [CODE("""
for (int k = 0; k <= MAX; k++) {
    pid_t p = fork();
    if (p == 0) control(k);     /* o execl */
    int e;
    waitpid(p, &e, 0);
    if (WIFEXITED(e) && WEXITSTATUS(e) == 0)
        return EXIT_SUCCESS;
    /* planta a estado seguro */
}
printf("demasiados fallos: parada\\n");""", 12)],
            [FIG("t3_supervisor", "El supervisor lanza el proceso de control, espera su terminación y lo relanza si ha sido anormal", 1.55),
             CODE("""
intento 0: terminado por la señal 11
intento 1: código de error 3
intento 2: termina correctamente""", 12, True, "Salida de 08_supervisor (resumida)")]),
        BAND("Un fallo de memoria en el control no afecta al supervisor")],
        """Aplicación directa de fork, waitpid y las macros de estado. El límite de reintentos evita relanzar indefinidamente un programa que falla siempre. En Linux, systemd ofrece lo mismo con Restart=on-failure y WatchdogSec=. En el código de la diapositiva se omite la comprobación de fork == -1 para que quepa; en el programa sí está. Se completa con los mutex robustos del tema 8.""")
    q.d(15, "Máscara de señales y sigsuspend", [
        FIG("t3_mascara", "Una señal se genera, queda pendiente si está bloqueada en la máscara, y se entrega", 1.35),
        CODE("""
sigprocmask(SIG_BLOCK, &bloq, &antes);     /* desde aquí quedan pendientes      */
while (!terminar)
    sigsuspend(&antes);                    /* desbloquea y duerme, sin hueco    */
sigprocmask(SIG_SETMASK, &antes, NULL);""", 12),
        CARDS(CARD("!", "Fallo de while (!terminar) pause();", "Si la señal llega **entre** la comprobación y `pause`, el proceso duerme sin haberla atendido."),
              CARD("✓", "Sin manejador", "Señal bloqueada y un thread que la recoge con `sigwaitinfo`. Lo recomendado con threads."))],
        """Bloquear no es ignorar: la señal bloqueada queda pendiente y se entrega al desbloquearla. El fallo de pause es el despertar perdido, que volverá a aparecer con los semáforos (tema 7) y con las variables condicionales (tema 8): la solución siempre es hacer indivisibles la comprobación y la suspensión. En programas con threads se usa pthread_sigmask.""")
    q.d(15, "Señales de tiempo real con datos", [
        TAB([["", "Normales", "De tiempo real"],
             ["Números", "1 a 31, significado fijo", "`SIGRTMIN` a `SIGRTMAX`, libres"],
             ["Varias iguales pendientes", "Se funden en una", "**Se encolan** todas"],
             ["Orden de entrega", "No especificado", "Primero la de menor número"],
             ["Datos", "No", "Un entero o un puntero"]], [1.6, 2, 2.3], 13),
        COLS([1, 1.12], [CODE("""
/* emisor: consigna 1500 */
union sigval v;
v.sival_int = 1500;
sigqueue(pid, SIGRTMIN, v);""", 12)], [CODE("""
/* receptor, con SIGRTMIN bloqueada */
siginfo_t info;
sigwaitinfo(&set, &info);
int r = info.si_value.sival_int;""", 12)]),
        BAND("Las señales avisan; para transportar datos: tuberías, colas o memoria compartida")],
        """sigqueue es el kill de las señales de tiempo real. Son las que usan los temporizadores POSIX del tema 10. si_pid indica quién la ha enviado. La cola tiene un límite: si se llena, sigqueue devuelve −1 con errno EAGAIN.""")
