CC = gcc
# Open MPI's wrapper: calls gcc, adding only the MPI paths and libraries
MPICC = mpicc
# Level of every version except the optimized one.
# To try another one: make clean && make OPT="-O3 -march=haswell"
OPT = -O2
# Part of the optimized version, which needs AVX2. The programs compiled with it
# only run on a Haswell processor or newer.
OPTIMIZED_FLAGS = -O3 -march=haswell
# The hybrid version is the optimized one plus threads
HYBRID_FLAGS = $(OPTIMIZED_FLAGS) -fopenmp
# For VTune: source lines (its 2021.1.1 release on PCAD cannot read the DWARF 5
# that plain -g gives) and complete call stacks.
PROFILING = -gdwarf-4 -fno-omit-frame-pointer
COMMON_CFLAGS = -std=c11 $(PROFILING) -Wall -Wextra -Isrc/common
CFLAGS = $(COMMON_CFLAGS) $(OPT)
OPTIMIZED_CFLAGS = $(COMMON_CFLAGS) $(OPTIMIZED_FLAGS)
HYBRID_CFLAGS = $(COMMON_CFLAGS) $(HYBRID_FLAGS)

ifeq ($(OS),Windows_NT)
EXE = .exe
# Without it, the program may load an old winpthread DLL of Git for Windows and die
OPENMP_LDFLAGS = -static
# Fixed so that clean behaves the same from cmd, PowerShell and Git Bash
SHELL = cmd.exe
remove = del /Q $(subst /,\,$(1)) 2>nul
make-dir = if not exist $(1) mkdir $(1)
else
remove = rm -f $(1)
make-dir = mkdir -p $(1)
endif

MATRIX = src/common/matrix.c src/common/matrix.h
SEQ = src/seq/algorithm_seq.c src/seq/algorithm_seq.h
# Every MPI version is this driver plus its own matmul_mpi()
MPI_DRIVER = src/mpi/main_mpi.c src/mpi/matmul_mpi.h src/common/timer.h
IA_KERNEL = src/ia/kernel_ia.c src/ia/kernel_ia.h
IA = src/ia/algorithm_ia.c $(IA_KERNEL)
OPTIMIZED_KERNEL = src/opt/kernel_opt.c src/opt/kernel_opt.h
OPTIMIZED = src/opt/algorithm_opt.c $(OPTIMIZED_KERNEL)
HYBRID_KERNEL = src/hybrid/kernel_hybrid.c src/hybrid/kernel_hybrid.h $(OPTIMIZED_KERNEL)
HYBRID = src/hybrid/algorithm_hybrid.c $(HYBRID_KERNEL)

PROGRAMS = bin/matmul_seq$(EXE)
MPI_PROGRAMS = bin/matmul_ia$(EXE) bin/matmul_opt$(EXE) bin/matmul_hybrid$(EXE)
TOOLS = bin/matgen$(EXE) bin/matview$(EXE)
TESTS = bin/test_matrix$(EXE) bin/test_matmul$(EXE) bin/test_kernel_ia$(EXE) \
        bin/test_kernel_opt$(EXE) bin/test_kernel_hybrid$(EXE)

.PHONY: all mpi test clean

# The MPI versions are a separate target, so that the rest builds without MPI
all: $(PROGRAMS) $(TOOLS)

mpi: $(MPI_PROGRAMS)

bin data:
	$(call make-dir,$@)

$(PROGRAMS) $(MPI_PROGRAMS) $(TOOLS) $(TESTS): | bin
$(TOOLS): | data

bin/matmul_seq$(EXE): src/seq/main_seq.c src/common/timer.h $(SEQ) $(MATRIX)
	$(CC) $(CFLAGS) -o $@ $(filter %.c,$^)

bin/matmul_ia$(EXE): $(MPI_DRIVER) $(IA) $(MATRIX)
	$(MPICC) $(CFLAGS) -Isrc/mpi -Isrc/ia -o $@ $(filter %.c,$^)

bin/matmul_opt$(EXE): $(MPI_DRIVER) $(OPTIMIZED) $(MATRIX)
	$(MPICC) $(OPTIMIZED_CFLAGS) -Isrc/mpi -Isrc/opt -o $@ $(filter %.c,$^)

bin/matmul_hybrid$(EXE): $(MPI_DRIVER) $(HYBRID) $(MATRIX)
	$(MPICC) $(HYBRID_CFLAGS) -Isrc/mpi -Isrc/hybrid -Isrc/opt -o $@ $(filter %.c,$^)

bin/matgen$(EXE): src/tools/matgen.c src/tools/args.h $(MATRIX)
	$(CC) $(CFLAGS) -o $@ $(filter %.c,$^)

bin/matview$(EXE): src/tools/matview.c src/tools/args.h $(MATRIX)
	$(CC) $(CFLAGS) -o $@ $(filter %.c,$^)

bin/test_matrix$(EXE): tests/test_matrix.c $(MATRIX)
	$(CC) $(CFLAGS) -o $@ $(filter %.c,$^)

bin/test_matmul$(EXE): tests/test_matmul.c $(SEQ) $(MATRIX)
	$(CC) $(CFLAGS) -Isrc/seq -o $@ $(filter %.c,$^)

bin/test_kernel_ia$(EXE): tests/test_kernel_ia.c $(IA_KERNEL) $(SEQ) $(MATRIX)
	$(CC) $(CFLAGS) -Isrc/ia -Isrc/seq -o $@ $(filter %.c,$^)

bin/test_kernel_opt$(EXE): tests/test_kernel_opt.c $(OPTIMIZED_KERNEL) $(SEQ) $(MATRIX)
	$(CC) $(OPTIMIZED_CFLAGS) -Isrc/opt -Isrc/seq -o $@ $(filter %.c,$^)

bin/test_kernel_hybrid$(EXE): tests/test_kernel_hybrid.c $(HYBRID_KERNEL) $(SEQ) $(MATRIX)
	$(CC) $(HYBRID_CFLAGS) -Isrc/hybrid -Isrc/opt -Isrc/seq -o $@ $(filter %.c,$^) $(OPENMP_LDFLAGS)

test: $(TESTS)
	bin/test_matrix$(EXE)
	bin/test_matmul$(EXE)
	bin/test_kernel_ia$(EXE)
	bin/test_kernel_opt$(EXE)
	bin/test_kernel_hybrid$(EXE)

# Generated matrices in data/ are kept: they are inputs, not build output
clean:
	$(call remove,$(PROGRAMS) $(MPI_PROGRAMS) $(TOOLS) $(TESTS))
