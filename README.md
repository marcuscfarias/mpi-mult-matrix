# Multiplicação de matrizes com MPI

Implementações sequencial (`seq`), MPI gerada com IA (`ia`), MPI com AVX2 (`opt`) e MPI + OpenMP + AVX2 (`hybrid`).

## Requisitos

- GNU/Linux, `make`, GCC e Open MPI (`mpicc`, `mpirun`).
- CPU AVX2 para `opt` e `hybrid`.
- Experimentos: acesso ao PCAD/Hype, Slurm e VTune 2021.1.1.

## Compilar

```bash
make all mpi
```

Compila os programas e ferramentas. Padrões: `-O2` para `seq`/`ia`; `-O3 -march=haswell` para `opt`/`hybrid`. Limpe antes de trocar flags:

```bash
make clean
make OPT=-O3
make mpi OPT=-O3 OPTIMIZED_FLAGS="-O3 -march=haswell"
```

## Gerar matrizes

`matgen` grava matrizes reprodutíveis em `data/`. Use dimensões compatíveis (`m × n` e `n × p`):

```bash
bin/matgen 128 256 A.bin
bin/matgen 256 64 B.bin
```

Os nomes são relativos a `data/`. Visualize com `matview`:

```bash
bin/matview A.bin                 # mostra até 8 linhas/colunas
bin/matview A.bin 16              # define o limite exibido
```

## Rodar o programa

Passe os nomes das entradas:

```bash
bin/matmul_seq A.bin B.bin
mpirun -np 4 bin/matmul_ia A.bin B.bin
mpirun -np 4 bin/matmul_opt A.bin B.bin
mpirun -np 4 bin/matmul_hybrid A.bin B.bin
```

Se necessário, use `--oversubscribe` com Open MPI local. Configure as threads do híbrido assim:

```bash
OMP_NUM_THREADS=2 OMP_PLACES=cores OMP_PROC_BIND=close \
  mpirun --oversubscribe -np 4 bin/matmul_hybrid A.bin B.bin
```

Os programas exibem dimensões, checksum e tempos; MPI também exibe tempos por fase. Use `--print` para mostrar o resultado. Os checksums devem coincidir.

## Reproduzir experimentos no PCAD

Scripts em `scripts/slurm/` são para PCAD/Hype. Submeta primeiro a referência sequencial:

```bash
sbatch --export=ALL,SIZES="1000 5000 10000",REPS=5 scripts/slurm/seq.slurm
```

Depois, submeta as versões MPI. Exemplo: `ia` em dois nós, com 20 e 40 cores:

```bash
sbatch --nodes=2 \
  --export=ALL,VERSIONS=ia,SIZES="1000 5000 10000",CORES_LIST="20 40",REPS=5 \
  scripts/slurm/mpi.slurm
```

Use `VERSIONS="ia opt hybrid"` para comparar versões. `SIZES`, `REPS` e `CORES_LIST` são obrigatórios; cada total de cores deve ser divisível pelo número de nós. `PROCESSES_PER_NODE` define os layouts híbridos (padrão: `1 2`). Os resultados ficam em `results/raw/`.

VTune é ativado por padrão; `PROFILE=no` coleta apenas tempos. O script MPI precisa de resultados sequenciais para validar checksums e calcular speedup. Use `WITHOUT_SEQUENTIAL` para tamanhos sem referência (sem speedup sequencial).

Use ao menos cinco repetições por configuração.

## Organização

- `src/`: implementações e utilitários.
- `scripts/slurm/`: jobs PCAD; `scripts/collect.sh`: coleta de resultados.
- `prompts.txt`: prompts da versão IA.
- `Report.pdf`: relatório.
