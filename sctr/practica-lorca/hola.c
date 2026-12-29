/* hola.c - Primer programa: saluda e indica en qué máquina se ejecuta.
 * gcc -Wall -Wextra -o hola hola.c */
#include <stdio.h>
#include <unistd.h>

int main(int argc, char *argv[])
{
    char maquina[256] = "?";
    gethostname(maquina, sizeof maquina - 1);
    printf("Hola, %s. Soy el proceso %d y me ejecuto en %s\n",
           argc > 1 ? argv[1] : "mundo", (int)getpid(), maquina);
    return 0;
}
