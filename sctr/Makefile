# SCTR - Ejemplos de código C/POSIX de todos los temas
# Uso: make            -> compila todo
#      make DIR=tema05-threads -> compila solo ese directorio
#      make clean      -> borra los ejecutables (admite DIR=)
CC      = gcc
CFLAGS  = -Wall -Wextra -O2 -std=gnu11
LDLIBS  = -pthread -lrt -lm

SRC  = $(if $(DIR),$(wildcard $(DIR)/*.c),$(wildcard tema*/*.c ejercicios/*.c practica-pid/*.c))
BIN  = $(SRC:.c=)

all: $(BIN)

%: %.c
	$(CC) $(CFLAGS) -o $@ $< $(LDLIBS)

clean:
	rm -f $(BIN)

.PHONY: all clean
