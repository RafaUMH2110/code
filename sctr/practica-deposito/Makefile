# Compila todos los .c del directorio
CC     = gcc
CFLAGS = -Wall -Wextra -O2 -g -std=gnu11
LDLIBS = -pthread -lrt -lm
BIN    = $(patsubst %.c,%,$(wildcard *.c))

all: $(BIN)

%: %.c
	$(CC) $(CFLAGS) -o $@ $< $(LDLIBS)

clean:
	rm -f $(BIN)

.PHONY: all clean
