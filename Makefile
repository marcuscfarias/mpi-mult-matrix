CC = gcc
# Same level for every version, so that a difference in time comes from the code.
# To try another one: make clean && make OPT="-O3 -march=haswell"
OPT = -O2
# For VTune: source lines (its 2021.1.1 release on PCAD cannot read the DWARF 5
# that plain -g gives) and complete call stacks.
PROFILING = -gdwarf-4 -fno-omit-frame-pointer
CFLAGS = -std=c11 $(OPT) $(PROFILING) -Wall -Wextra -Isrc/common

ifeq ($(OS),Windows_NT)
EXE = .exe
# Fixed so that clean behaves the same from cmd, PowerShell and Git Bash
SHELL = cmd.exe
remove = del /Q $(subst /,\,$(1)) 2>nul
else
remove = rm -f $(1)
endif

MATRIX = src/common/matrix.c src/common/matrix.h
SEQ = src/seq/algorithm_seq.c src/seq/algorithm_seq.h

PROGRAMS = bin/matmul_seq$(EXE)
TOOLS = bin/matgen$(EXE) bin/matview$(EXE)
TESTS = bin/test_matrix$(EXE) bin/test_matmul$(EXE)

.PHONY: all test clean

all: $(PROGRAMS) $(TOOLS)

bin/matmul_seq$(EXE): src/seq/main_seq.c src/common/timer.h $(SEQ) $(MATRIX)
	$(CC) $(CFLAGS) -o $@ $(filter %.c,$^)

bin/matgen$(EXE): src/tools/matgen.c src/tools/args.h $(MATRIX)
	$(CC) $(CFLAGS) -o $@ $(filter %.c,$^)

bin/matview$(EXE): src/tools/matview.c src/tools/args.h $(MATRIX)
	$(CC) $(CFLAGS) -o $@ $(filter %.c,$^)

bin/test_matrix$(EXE): tests/test_matrix.c $(MATRIX)
	$(CC) $(CFLAGS) -o $@ $(filter %.c,$^)

bin/test_matmul$(EXE): tests/test_matmul.c $(SEQ) $(MATRIX)
	$(CC) $(CFLAGS) -Isrc/seq -o $@ $(filter %.c,$^)

test: $(TESTS)
	bin/test_matrix$(EXE)
	bin/test_matmul$(EXE)

# Generated matrices in data/ are kept: they are inputs, not build output
clean:
	$(call remove,$(PROGRAMS) $(TOOLS) $(TESTS))
