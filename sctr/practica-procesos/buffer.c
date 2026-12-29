/* buffer.c - ¿Cuántas líneas escribe? Compara ./buffer con ./buffer > salida.txt
 * gcc -Wall -Wextra -o buffer buffer.c */
#include <stdio.h>
#include <sys/wait.h>
#include <unistd.h>

int main(void)
{
    printf("Antes de fork\n");
    if (fork() == 0) {
        printf("Hijo\n");
        return 0;
    }
    wait(NULL);
    printf("Padre\n");
    return 0;
}
