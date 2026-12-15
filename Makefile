CC = gcc
CFLAGS = -std=c11 -O2 -Wall -Wextra -Isrc/common

ifeq ($(OS),Windows_NT)
EXE = .exe
# Fixed so that clean behaves the same from cmd, PowerShell and Git Bash
SHELL = cmd.exe
remove = del /Q $(subst /,\,$(1)) 2>nul
else
remove = rm -f $(1)
endif

MATRIX = src/common/matrix.c src/common/matrix.h

TOOLS = bin/matgen$(EXE) bin/matview$(EXE)
TESTS = bin/test_matrix$(EXE)

.PHONY: all test clean

all: $(TOOLS)

bin/matgen$(EXE): src/tools/matgen.c src/tools/args.h $(MATRIX)
	$(CC) $(CFLAGS) -o $@ $(filter %.c,$^)

bin/matview$(EXE): src/tools/matview.c src/tools/args.h $(MATRIX)
	$(CC) $(CFLAGS) -o $@ $(filter %.c,$^)

bin/test_matrix$(EXE): tests/test_matrix.c $(MATRIX)
	$(CC) $(CFLAGS) -o $@ $(filter %.c,$^)

test: bin/test_matrix$(EXE)
	bin/test_matrix$(EXE)

# Generated matrices in data/ are kept: they are inputs, not build output
clean:
	$(call remove,$(TOOLS) $(TESTS))
