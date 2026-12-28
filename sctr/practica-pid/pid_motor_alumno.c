/*
 * pid_motor_alumno.c: CÓDIGO BASE de la práctica de SCTR (versión del alumno).
 * Control de velocidad de un motor de corriente continua simulado, con un
 * regulador PID discreto. Completa las partes marcadas con TODO.
 *
 * Cuatro threads POSIX comparten el estado de la planta:
 *   planta    (T = 1 ms)   integra el modelo del motor (Runge-Kutta 4)
 *   control   (T = 10 ms)  lee la velocidad, calcula el PID y aplica la tensión
 *   eventos   (aperiódico) cambia la consigna y el par de carga en instantes fijos
 *   registro  (sin plazo)  vuelca a un fichero CSV las muestras del control
 * Los threads periódicos usan clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME)
 * y miden su latencia de activación (jitter) y su tiempo de ejecución.
 *
 * Compilar: gcc -Wall -Wextra -O2 -o pid_motor_alumno pid_motor_alumno.c -pthread -lm
 * Uso:      ./pid_motor_alumno [-s] [-w] [-t seg] [-p Kp] [-i Ti] [-d Td] [-a Tt] [-o fichero.csv]
 *   -s  SCHED_FIFO y mlockall (requiere privilegios: sudo ./pid_motor_alumno -s)
 *   -w  desactiva el anti-windup (para comparar)
 *   -a  constante de seguimiento Tt del anti-windup (por defecto Tt = Ti)
 */
#define _GNU_SOURCE
#include <errno.h>
#include <math.h>
#include <pthread.h>
#include <sched.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>

/* ------------------------------------------------------------------ */
/* Parámetros del motor de CC (modelo eléctrico + mecánico)            */
/* ------------------------------------------------------------------ */
#define R_A   1.0      /* resistencia del inducido (ohm)               */
#define L_A   0.01     /* inductancia del inducido (H)                 */
#define K_M   0.05     /* constante de par = constante de fcem (N·m/A) */
#define J_M   5e-4     /* inercia (kg·m²)                              */
#define B_M   1e-4     /* rozamiento viscoso (N·m·s/rad)               */
#define U_MAX 12.0     /* tensión máxima del accionamiento (V)         */

#define T_PLANTA_NS   1000000L    /* periodo de simulación: 1 ms        */
#define T_CONTROL_NS 10000000L    /* periodo de muestreo:  10 ms        */
#define NS 1000000000L

/* Perfil del experimento: consigna (rad/s) y par de carga (N·m) */
struct evento { double t, ref, carga; };
static const struct evento perfil[] = {
    { 0.20, 150.0, 0.00 },   /* escalón de consigna 0 -> 150 rad/s   */
    { 1.50, 150.0, 0.05 },   /* perturbación: par de carga 0,05 N·m  */
    { 2.50,  80.0, 0.05 },   /* escalón de consigna 150 -> 80 rad/s  */
};
#define N_EVENTOS (int)(sizeof perfil / sizeof perfil[0])

/* ------------------------------------------------------------------ */
/* Datos compartidos                                                   */
/* ------------------------------------------------------------------ */
struct planta {                 /* protegido por m_planta              */
    double i, w;                /* estado: corriente (A), velocidad (rad/s) */
    double u;                   /* tensión aplicada (V)                */
    double carga;               /* par de carga (N·m)                  */
    double ref;                 /* consigna de velocidad (rad/s)       */
};
static struct planta pl;
static pthread_mutex_t m_planta;

struct muestra { double t, ref, w, u, v, carga, lat_us, ejec_us; };
#define TAM_BUF 128
static struct muestra buf[TAM_BUF];          /* buffer circular        */
static int b_ent, b_sal, b_n, b_perdidas, control_fin;
static pthread_mutex_t m_buf = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t  c_buf = PTHREAD_COND_INITIALIZER;

struct estad { double min, max, suma, suma2, ejec_max; long n, rebases; };
static struct estad est_planta, est_control;

static struct timespec t0;                   /* instante común de arranque */
static double dur = 3.5;                     /* duración del experimento (s) */
static double Kp = 0.3, Ti = 0.18, Td = 0.005, N_D = 10.0, Tt = 0.18;
static int anti_windup = 1;
static const char *fichero = "respuesta.csv";

/* ------------------------------------------------------------------ */
/* Utilidades de tiempo                                                */
/* ------------------------------------------------------------------ */
static void suma_ns(struct timespec *t, long ns)
{
    t->tv_nsec += ns;
    while (t->tv_nsec >= NS) { t->tv_nsec -= NS; t->tv_sec++; }
}

static double dif_us(const struct timespec *a, const struct timespec *b)
{
    return (b->tv_sec - a->tv_sec) * 1e6 + (b->tv_nsec - a->tv_nsec) / 1e3;
}

static void dormir_hasta(const struct timespec *t)
{
    while (clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, t, NULL) == EINTR)
        ;
}

static void anota(struct estad *e, double lat, double ejec, int rebase)
{
    if (e->n == 0 || lat < e->min) e->min = lat;
    if (e->n == 0 || lat > e->max) e->max = lat;
    if (ejec > e->ejec_max) e->ejec_max = ejec;
    e->suma += lat; e->suma2 += lat * lat; e->n++;
    e->rebases += rebase;
}

/* ------------------------------------------------------------------ */
/* Modelo del motor: dx/dt = f(x, u, carga)                            */
/* ------------------------------------------------------------------ */
static void derivadas(double i, double w, double u, double tl,
                      double *di, double *dw)
{
    *di = (u - R_A * i - K_M * w) / L_A;
    *dw = (K_M * i - B_M * w - tl) / J_M;
}

static void paso_rk4(double *i, double *w, double u, double tl, double h)
{
    double k1i, k1w, k2i, k2w, k3i, k3w, k4i, k4w;
    derivadas(*i, *w, u, tl, &k1i, &k1w);
    derivadas(*i + h / 2 * k1i, *w + h / 2 * k1w, u, tl, &k2i, &k2w);
    derivadas(*i + h / 2 * k2i, *w + h / 2 * k2w, u, tl, &k3i, &k3w);
    derivadas(*i + h * k3i, *w + h * k3w, u, tl, &k4i, &k4w);
    *i += h / 6 * (k1i + 2 * k2i + 2 * k3i + k4i);
    *w += h / 6 * (k1w + 2 * k2w + 2 * k3w + k4w);
}

static void *th_planta(void *arg)
{
    (void)arg;
    const double h = T_PLANTA_NS / 1e9;
    long n = (long)(dur * NS / T_PLANTA_NS);
    struct timespec sig = t0, ini, fin;
    for (long k = 0; k < n; k++) {
        dormir_hasta(&sig);
        clock_gettime(CLOCK_MONOTONIC, &ini);
        double lat = dif_us(&sig, &ini);         /* latencia de activación */

        pthread_mutex_lock(&m_planta);
        paso_rk4(&pl.i, &pl.w, pl.u, pl.carga, h);
        pthread_mutex_unlock(&m_planta);

        clock_gettime(CLOCK_MONOTONIC, &fin);
        suma_ns(&sig, T_PLANTA_NS);              /* siguiente activación */
        anota(&est_planta, lat, dif_us(&ini, &fin), dif_us(&sig, &fin) > 0);
    }
    return NULL;
}

/* ------------------------------------------------------------------ */
/* Regulador PID discreto (forma posicional)                           */
/*   P = Kp·e                                                          */
/*   I += Kp·h/Ti·e + h/Tt·(u - v)          (anti-windup, back-calculation) */
/*   D = ad·D - bd·(y - y_ant)              (derivada de la salida, filtrada) */
/* ------------------------------------------------------------------ */
struct pid {
    double kp, ti, td, n, tt, h, umin, umax;
    double I, D, y_ant;
};

static double satura(double x, double lo, double hi)
{
    return x < lo ? lo : x > hi ? hi : x;
}

static double pid_calcula(struct pid *c, double r, double y, double *v_sin_sat)
{
    /* TODO 2: implementa el PID discreto del enunciado (apartado 3):
     *  - acción proporcional sobre el error e = r - y
     *  - acción derivativa sobre la salida y, filtrada (coeficientes ad y bd)
     *  - saturación de la salida entre umin y umax
     *  - actualización de la integral y, si anti_windup, término h/Tt·(u - v)
     * Devuelve u (saturada) y deja en *v_sin_sat la salida sin saturar. */
    (void)c; (void)r; (void)y; (void)satura;
    *v_sin_sat = 0.0;
    return 0.0;
}

static void *th_control(void *arg)
{
    (void)arg;
    struct pid c = { Kp, Ti, Td, N_D, Tt, T_CONTROL_NS / 1e9,
                     -U_MAX, U_MAX, 0, 0, 0 };
    long n = (long)(dur * NS / T_CONTROL_NS);
    struct timespec sig = t0, ini, fin;
    for (long k = 0; k < n; k++) {
        dormir_hasta(&sig);
        clock_gettime(CLOCK_MONOTONIC, &ini);
        double lat = dif_us(&sig, &ini);

        /* TODO 3: lazo de control.
         *  1. Lee pl.w, pl.ref y pl.carga protegidos por m_planta.
         *  2. Calcula u con pid_calcula().
         *  3. Escribe pl.u protegido por m_planta.
         *  4. Mide el tiempo de ejecución (ejec) y deposita una struct muestra
         *     en el buffer circular SIN bloquearse si está lleno (b_perdidas++)
         *     y avisa al thread de registro con pthread_cond_signal. */
        double v, u = pid_calcula(&c, 0.0, 0.0, &v);   /* provisional */
        (void)u;
        double ejec = 0.0;

        suma_ns(&sig, T_CONTROL_NS);
        clock_gettime(CLOCK_MONOTONIC, &fin);
        anota(&est_control, lat, ejec, dif_us(&sig, &fin) > 0);
    }
    pthread_mutex_lock(&m_buf);
    control_fin = 1;
    pthread_cond_signal(&c_buf);
    pthread_mutex_unlock(&m_buf);
    return NULL;
}

static void *th_eventos(void *arg)
{
    (void)arg;
    for (int k = 0; k < N_EVENTOS; k++) {
        struct timespec t = t0;
        suma_ns(&t, (long)(perfil[k].t * NS));
        dormir_hasta(&t);
        pthread_mutex_lock(&m_planta);
        pl.ref = perfil[k].ref;
        pl.carga = perfil[k].carga;
        pthread_mutex_unlock(&m_planta);
    }
    return NULL;
}

static void *th_registro(void *arg)
{
    FILE *f = arg;
    fprintf(f, "t,ref,w,u,v,carga,lat_us,ejec_us\n");
    /* TODO 4: extrae muestras del buffer circular (esperando con
     * pthread_cond_wait mientras esté vacío) y escríbelas en f, una línea por
     * muestra, fuera de la sección crítica. Termina cuando control_fin == 1
     * y el buffer esté vacío. */
    (void)buf; (void)b_ent; (void)b_sal; (void)b_n;
    return NULL;
}

/* ------------------------------------------------------------------ */
/* Creación de threads con política y prioridad                        */
/* ------------------------------------------------------------------ */
static int tiempo_real;

static void crea(pthread_t *th, void *(*f)(void *), void *arg, int prio)
{
    pthread_attr_t at;
    pthread_attr_init(&at);
    if (tiempo_real && prio > 0) {
        /* TODO 5: política SCHED_FIFO con prioridad prio y planificación
         * explícita (no heredada del thread creador). */
    }
    int r = pthread_create(th, &at, f, arg);
    if (r == EPERM) {                /* sin privilegios: política por defecto */
        fprintf(stderr, "aviso: sin permiso para SCHED_FIFO, "
                        "se usa SCHED_OTHER\n");
        tiempo_real = 0;
        pthread_attr_destroy(&at);
        pthread_attr_init(&at);
        r = pthread_create(th, &at, f, arg);
    }
    if (r != 0) { fprintf(stderr, "pthread_create: %s\n", strerror(r)); exit(EXIT_FAILURE); }
    pthread_attr_destroy(&at);
}

static void informe(const char *nombre, const struct estad *e)
{
    double media = e->suma / e->n;
    double sd = sqrt(fmax(0, e->suma2 / e->n - media * media));
    printf("%-8s %6ld act.  latencia (us): min %7.1f  media %7.1f  max %8.1f  desv %6.1f"
           "  | ejec. max %6.1f us  rebases %ld\n",
           nombre, e->n, e->min, media, e->max, sd, e->ejec_max, e->rebases);
}

int main(int argc, char *argv[])
{
    int op;
    while ((op = getopt(argc, argv, "swt:p:i:d:a:o:")) != -1) {
        switch (op) {
        case 's': tiempo_real = 1; break;
        case 'w': anti_windup = 0; break;
        case 't': dur = atof(optarg); break;
        case 'p': Kp = atof(optarg); break;
        case 'i': Ti = atof(optarg); break;
        case 'd': Td = atof(optarg); break;
        case 'a': Tt = atof(optarg); break;
        case 'o': fichero = optarg; break;
        default:
            fprintf(stderr, "uso: %s [-s] [-w] [-t seg] [-p Kp] [-i Ti] [-d Td] [-a Tt] [-o fich.csv]\n", argv[0]);
            return EXIT_FAILURE;
        }
    }
    FILE *f = fopen(fichero, "w");
    if (!f) { perror(fichero); return EXIT_FAILURE; }

    if (tiempo_real && mlockall(MCL_CURRENT | MCL_FUTURE) != 0)
        perror("aviso: mlockall");

    /* mutex de la planta con herencia de prioridad */
    /* TODO 1: inicializa m_planta con el protocolo PTHREAD_PRIO_INHERIT. */
    pthread_mutex_init(&m_planta, NULL);

    printf("PID: Kp = %g V·s/rad, Ti = %g s, Td = %g s, N = %g, anti-windup ", Kp, Ti, Td, N_D);
    if (anti_windup) printf("SÍ (Tt = %g s)\n", Tt); else printf("NO\n");

    clock_gettime(CLOCK_MONOTONIC, &t0);
    suma_ns(&t0, 50 * 1000000L);                 /* arranque común dentro de 50 ms */

    pthread_t hp, hc, he, hr;
    crea(&hr, th_registro, f, 0);                /* el registro nunca es de tiempo real */
    crea(&hp, th_planta, NULL, 80);
    crea(&hc, th_control, NULL, 70);
    crea(&he, th_eventos, NULL, 60);

    pthread_join(hp, NULL);
    pthread_join(hc, NULL);
    pthread_join(he, NULL);
    pthread_join(hr, NULL);
    fclose(f);

    printf("Política: %s\n", tiempo_real ? "SCHED_FIFO (planta 80, control 70, eventos 60)" : "SCHED_OTHER");
    informe("planta", &est_planta);
    informe("control", &est_control);
    printf("Muestras perdidas por buffer lleno: %d. Datos en %s\n", b_perdidas, fichero);
    pthread_mutex_destroy(&m_planta);
    return EXIT_SUCCESS;
}
