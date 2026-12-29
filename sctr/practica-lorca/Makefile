# Compila todos los .c. averiado.c da avisos a propósito.
CC     = gcc
CFLAGS = -Wall -Wextra -g -std=gnu11
LDLIBS = -pthread -lrt -lm
BIN    = $(patsubst %.c,%,$(wildcard *.c))

all: $(BIN)

%: %.c
	$(CC) $(CFLAGS) -o $@ $< $(LDLIBS)

clean:
	rm -f $(BIN)

.PHONY: all clean
