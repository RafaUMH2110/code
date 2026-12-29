/* deposito_rt_alumno.c - Depósito con control todo/nada: threads periódicos en tiempo real. Partes 3 y 4.
 *
 *   planta   periodo Tp = 100 ms   integra el volumen, registra y avisa si hay peligro
 *   control  periodo Tc            todo/nada con histéresis: abre si V > umbral, cierra si V < bajo
 *   alarma   aperiódico            espera en una variable condicional (o sondea, con -m)
 *
 * Uso: ./deposito_rt_alumno [opciones]
 *   -t s        duración simulada (40)          -x k   simula k veces más rápido (1)
 *   -c s        periodo de control Tc (1)       -q L/s caudal de entrada (3)
 *   -v L/s      caudal de la válvula abierta (7)
 *   -u L -b L   umbral de apertura (10) y de cierre (6)     -p L   nivel de peligro (14)
 *   -P t,d,q    perturbación: de t a t+d entra q L/s
 *   -r          retardos relativos en lugar de absolutos    -m s   alarma por sondeo cada s
 *   -s          SCHED_FIFO (necesita permisos)              -o f   fichero CSV
 * gcc -Wall -Wextra -O2 -std=gnu11 -o deposito_rt_alumno deposito_rt_alumno.c -pthread -lm */
#include <errno.h>
#include <math.h>
#include <pthread.h>
#include <signal.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>

#define NSEG 1000000000LL
#define TP   0.1                        /* s simulados, periodo de la planta */

/* ---------- parámetros: no cambian tras crear los threads ---------- */
static double dur = 40, tc = 1, qe = 3, qv = 7, umbral = 10, bajo = 6, peligro = 14;
static double pt = -1, pd = 0, pq = 0, sondeo = 0;
static int    acel = 1, relativo = 0, fifo = 0;

/* ---------- estado compartido, protegido por m ---------- */
static struct {
    double v;                           /* volumen, L */
    int    valvula;                     /* 1 = abierta */
    int    aperturas;                   /* número de aperturas de la válvula */
    int    peligro;                     /* 1 mientras v > peligro */
    int    avisos;                      /* veces que se ha entrado en peligro */
    long long t_aviso;                  /* instante del último aviso, ns */
    int    fin;
} est;
static pthread_mutex_t m;
static pthread_cond_t  c_alarma;
static atomic_int parar;                /* la activa Ctrl+C */

static struct muestra { float t, v, qe; int valvula; } *reg;   /* registro en memoria */
static int nreg;

/* ---------- tiempo ---------- */
static long long t0;                    /* origen común de todas las activaciones */

static long long ahora(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * NSEG + t.tv_nsec;
}

typedef struct {
    const char *nombre;
    long long T, prox;                  /* periodo y próxima activación, ns reales */
    long   n, rebases;
    double suma, max, ultima;           /* latencia de activación, µs */
} periodica;

static void espera_inicio(void)         /* todos los threads empiezan en t0 */
{
    struct timespec a = {t0 / NSEG, t0 % NSEG};
    while (clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &a, NULL) == EINTR) { }
}

static void espera_activacion(periodica *p)
{
    /* TODO 1: suma T a prox y duerme HASTA prox (clock_nanosleep con TIMER_ABSTIME;
     * repite si devuelve EINTR). Con la opción -r (relativo), duerme T con nanosleep.
     * Después actualiza ultima (retraso respecto a prox, en µs), suma, max, n y rebases. */
    struct timespec d = {p->T / NSEG, p->T % NSEG};
    nanosleep(&d, NULL);
    p->prox += p->T; p->n++;
}

static long long real_ns(double s) { return llround(s / acel * NSEG); }

/* ---------- threads ---------- */
static void *planta(void *arg)
{
    periodica *p = arg;
    int pasos = (int)lround(dur / TP);

    espera_inicio();
    for (int k = 0; k <= pasos && !parar; k++) {
        double t = k * TP;
        double q = (t >= pt && t < pt + pd) ? pq : qe;

        pthread_mutex_lock(&m);
        reg[nreg++] = (struct muestra){t, est.v, q, est.valvula};
        est.v += (q - (est.valvula ? qv : 0)) * TP;             /* balance de masa (Euler) */
        if (est.v < 0) est.v = 0;
        int hay = est.v > peligro;
        if (hay && !est.peligro) {                              /* flanco: entra en peligro */
            est.avisos++;
            est.t_aviso = ahora();
            /* TODO 3a: despierta al thread de alarma */
        }
        est.peligro = hay;
        pthread_mutex_unlock(&m);

        espera_activacion(p);
    }
    pthread_mutex_lock(&m);
    est.fin = 1;
    est.valvula = 1;                    /* estado seguro: válvula de evacuación abierta */
    pthread_cond_broadcast(&c_alarma);
    pthread_mutex_unlock(&m);
    return NULL;
}

static void *control(void *arg)
{
    periodica *p = arg;
    espera_inicio();
    for (;;) {
        pthread_mutex_lock(&m);
        if (est.fin) { pthread_mutex_unlock(&m); break; }
        /* TODO 2: todo/nada con histéresis. Abre (y cuenta la apertura) si v > umbral;
         * cierra si v < bajo; entre los dos umbrales, la válvula no cambia. */
        pthread_mutex_unlock(&m);
        espera_activacion(p);
    }
    return NULL;
}

static double lat_alarma_ms = 0;        /* peor retardo del aviso, ms reales */

static void *alarma(void *arg)
{
    periodica *p = arg;
    int vistos = 0;

    espera_inicio();
    pthread_mutex_lock(&m);
    while (!est.fin) {
        if (sondeo > 0) {               /* sondeo: puede tardar hasta un periodo en verlo */
            pthread_mutex_unlock(&m);
            espera_activacion(p);
            pthread_mutex_lock(&m);
        } else {
            /* TODO 3b: espera en c_alarma mientras no haya avisos nuevos ni sea el fin.
             * Quita el sondeo cada 100 ms de las tres líneas siguientes. */
            pthread_mutex_unlock(&m);
            usleep(100000);
            pthread_mutex_lock(&m);
        }
        if (est.avisos == vistos) continue;
        vistos = est.avisos;
        double v = est.v, lat = (ahora() - est.t_aviso) / 1e6;
        double t = (double)(est.t_aviso - t0) / NSEG * acel;
        if (lat > lat_alarma_ms) lat_alarma_ms = lat;
        pthread_mutex_unlock(&m);       /* printf, siempre fuera de la sección crítica */
        printf("[%5.1f s] ALARMA: volumen = %.1f L (aviso atendido en %.3f ms)\n", t, v, lat);
        pthread_mutex_lock(&m);
    }
    pthread_mutex_unlock(&m);
    return NULL;
}

/* ---------- creación, resultados y main ---------- */
static void crea(pthread_t *t, void *(*f)(void *), periodica *p, int prio)
{
    pthread_attr_t a;
    pthread_attr_init(&a);
    if (fifo) {
        struct sched_param sp = {.sched_priority = prio};
        pthread_attr_setinheritsched(&a, PTHREAD_EXPLICIT_SCHED);
        pthread_attr_setschedpolicy(&a, SCHED_FIFO);
        pthread_attr_setschedparam(&a, &sp);
    }
    int e = pthread_create(t, &a, f, p);
    if (e == EPERM) {
        fprintf(stderr, "aviso: sin permiso para SCHED_FIFO; sigo con SCHED_OTHER\n");
        fifo = 0;
        e = pthread_create(t, NULL, f, p);
    }
    pthread_attr_destroy(&a);
    if (e) { fprintf(stderr, "pthread_create: %s\n", strerror(e)); exit(1); }
}

static void imprime(const periodica *p)
{
    printf("%-8s T = %6.1f ms  n = %5ld  latencia media %7.1f, máx. %8.1f, última %8.1f µs  rebases %ld\n",
           p->nombre, p->T / 1e6, p->n, p->n ? p->suma / p->n : 0, p->max, p->ultima, p->rebases);
}

static void ctrl_c(int s) { (void)s; parar = 1; }

int main(int argc, char *argv[])
{
    const char *fich = NULL;
    int o;
    while ((o = getopt(argc, argv, "t:x:c:q:v:u:b:p:P:rm:so:")) != -1)
        switch (o) {
        case 't': dur = atof(optarg); break;      case 'x': acel = atoi(optarg); break;
        case 'c': tc = atof(optarg); break;       case 'q': qe = atof(optarg); break;
        case 'v': qv = atof(optarg); break;       case 'u': umbral = atof(optarg); break;
        case 'b': bajo = atof(optarg); break;     case 'p': peligro = atof(optarg); break;
        case 'P': if (sscanf(optarg, "%lf,%lf,%lf", &pt, &pd, &pq) != 3) return 1;
                  break;
        case 'r': relativo = 1; break;            case 'm': sondeo = atof(optarg); break;
        case 's': fifo = 1; break;                case 'o': fich = optarg; break;
        default: return 1;
        }
    if (dur <= 0 || acel < 1 || tc <= 0 || bajo > umbral) {
        fprintf(stderr, "Parámetros no válidos\n");
        return 1;
    }
    reg = calloc((size_t)lround(dur / TP) + 2, sizeof *reg);
    if (!reg) { perror("calloc"); return 1; }
    signal(SIGINT, ctrl_c);
    if (fifo && mlockall(MCL_CURRENT | MCL_FUTURE) == -1) perror("aviso: mlockall");

    pthread_mutexattr_t ma;
    pthread_mutexattr_init(&ma);
    pthread_mutexattr_setprotocol(&ma, PTHREAD_PRIO_INHERIT);
    pthread_mutex_init(&m, &ma);
    pthread_mutexattr_destroy(&ma);
    pthread_cond_init(&c_alarma, NULL);

    t0 = ahora() + 10 * 1000000;        /* primera activación común, dentro de 10 ms */
    periodica pp = {.nombre = "planta",  .T = real_ns(TP), .prox = t0};
    periodica pc = {.nombre = "control", .T = real_ns(tc), .prox = t0};
    periodica pa = {.nombre = "alarma",  .T = real_ns(sondeo > 0 ? sondeo : 1), .prox = t0};
    pthread_t h[3];
    crea(&h[0], planta, &pp, 30);
    crea(&h[1], control, &pc, 20);
    crea(&h[2], alarma, &pa, 10);
    for (int i = 0; i < 3; i++) pthread_join(h[i], NULL);

    double vmin = INFINITY, vmax = 0;   /* extremos tras la primera apertura */
    int ciclo = 0;
    for (int i = 0; i < nreg; i++) {
        if (reg[i].valvula) ciclo = 1;
        if (!ciclo) continue;
        if (reg[i].v > vmax) vmax = reg[i].v;
        if (reg[i].v < vmin) vmin = reg[i].v;
    }
    printf("%s, %s\n", fifo ? "SCHED_FIFO" : "SCHED_OTHER", relativo ? "retardo relativo" : "retardo absoluto");
    imprime(&pp); imprime(&pc);
    if (ciclo) printf("Volumen entre %.1f y %.1f L", vmin, vmax);
    else printf("La válvula no se ha abierto");
    printf("; %d aperturas; %d avisos de alarma (peor retardo %.3f ms)\n",
           est.aperturas, est.avisos, lat_alarma_ms);

    if (fich) {
        FILE *f = fopen(fich, "w");
        if (!f) { perror(fich); return 1; }
        fprintf(f, "t,volumen,entrada,valvula\n");
        for (int i = 0; i < nreg; i++)
            fprintf(f, "%.1f,%.3f,%.2f,%d\n", reg[i].t, reg[i].v, reg[i].qe, reg[i].valvula);
        fclose(f);
    }
    free(reg);
    pthread_cond_destroy(&c_alarma);
    pthread_mutex_destroy(&m);
    return 0;
}
