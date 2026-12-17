# Metodologia experimental

Vale para todas as versões (sequencial, gerada por IA e otimizada). Comparar versões só faz sentido
se problema, dados, máquina e forma de medir forem os mesmos. A compilação também é a mesma, exceto na
otimizada, em que as flags fazem parte da otimização.

## Ambiente

| Item | Valor |
|---|---|
| Máquina | Partição hype do PCAD. Por nó: 2 × Xeon E5-2650 v3 (Haswell, 2,3 GHz), 20 núcleos físicos, 128 GB |
| Nós | hype1, hype2, hype3 e hype5, em uso exclusivo. hype4 está em manutenção |
| Compilação | gcc do nó, `-std=c11 -O2 -gdwarf-4 -fno-omit-frame-pointer`. A otimizada troca `-O2` por `-O3 -march=haswell`. As versões MPI usam `mpicc`, que chama o mesmo gcc |
| MPI | Open MPI 4.1.4 do sistema, sobre TCP na rede privada dos nós (192.168.30.0/24) |
| Medição | Cronômetro do próprio programa (tempo oficial) e Intel VTune 2021.1.1 (diagnóstico) |

`-gdwarf-4` permite ao VTune ligar o tempo às linhas do código, e `-fno-omit-frame-pointer`, às
chamadas de função. O nível de otimização pode ser revisto (`make OPT="-O3 -march=haswell"`), mas
mudá-lo exige medir de novo todas as versões. Por isso ele é registrado em cada linha de resultado.

A otimizada tem flags próprias (`OPTIMIZED_FLAGS` no `Makefile`), porque `-march=haswell` é o que permite
usar AVX2. O speedup dela é calculado sobre a sequencial em `-O2`, a mesma referência da versão da IA.

## Problema

C = A × B, com matrizes quadradas de inteiros entre -50 e 50. O trabalho cresce com n³.

| Tamanho | n | Multiplicações | Memória (A + B + C) |
|---|---|---|---|
| Pequeno | 1000 | 10⁹ | 12 MB |
| Médio | 5000 | 1,25 × 10¹¹ | 300 MB |
| Grande | 10000 | 10¹² | 1,2 GB |

`matgen` gera as entradas com uma seed derivada do nome do arquivo (`A1000.bin`, `B1000.bin`, ...).
O mesmo comando produz o mesmo arquivo em qualquer máquina.

## Recursos

A sequencial usa 1 núcleo. As outras versões usam só núcleos físicos, sem hyper-threading:

| Nós | Núcleos |
|---|---|
| 1 | 1, 2, 4, 10, 20 |
| 2 | 20, 40 |

Cada processo MPI fica fixo em um núcleo físico, e um processador é preenchido antes do outro. Assim, 20
processos usam dois processadores tanto em 1 nó quanto em 2 nós, e a comparação entre esses dois casos
isola o custo da rede. `bindings.txt` registra a posição real de cada processo.

A rede é fixada porque os nós têm outras interfaces (rede pública e Docker). Sem isso, o `mpirun` tenta
antes um endereço inacessível e leva cerca de 2 minutos para iniciar em mais de um nó.

## Plano das medições oficiais

Cada versão MPI é medida com n = 1000, 5000 e 10000, 5 vezes em cada uma destas 7 configurações:

| Nós | Processos | O que mostra |
|---|---|---|
| 1 | 1, 2, 4, 10, 20 | Escalabilidade sem rede. 10 ocupam um processador; 20, os dois |
| 2 | 20, 40 | 20 em 2 nós contra 20 em 1 nó: custo da rede. 40: ganho com o segundo nó |

São 7 configurações × 3 tamanhos × 5 execuções = **105 execuções por versão**, fora as 2 coletas do VTune
por configuração e tamanho (42 por versão). O limite é de 2 nós: bastam para medir o efeito da rede, e
reservar 4 ocuparia toda a partição disponível. Cada versão é medida em jobs próprios, com as
mesmas configurações, e a otimizada é comparada com as medições já feitas da versão da IA. Execuções
piloto, que só conferem o script, ficam em
`results/raw/pilot` e não entram nos resultados.

## Versões MPI

Todas usam o mesmo programa principal (`src/mpi/main_mpi.c`), que lê as entradas, mede o tempo e calcula o
checksum. Cada versão tem a sua função `matmul_mpi()`: `src/ia/algorithm_ia.c` e `src/opt/algorithm_opt.c`.
Por enquanto, a otimizada mantém a comunicação da IA e muda o cálculo local: instruções AVX2 (8 inteiros por
vez) e as flags acima. O ganho medido é o desse conjunto, e não o das intrínsecas isoladas. As duas versões
são medidas em jobs e dias diferentes, com o mesmo script, em nós hype iguais e de uso exclusivo.

## Procedimento

1. Copiar e compilar o projeto no disco local do nó (`/scratch`) e gerar as entradas lá, porque
   `$HOME` fica na rede, com velocidade variável.
2. Pedir o governor `performance` e fixar o processo em um núcleo. O turbo fica no padrão da máquina.
   O estado real vai para `env.txt`.
3. **5 execuções oficiais** por configuração, sem VTune (`timing`). A repetição fica no laço externo,
   para que uma oscilação da máquina não afete um só tamanho.
4. **2 coletas de diagnóstico** por configuração, com VTune: uma `hotspots` (`sampling-mode=hw`, amostras
   a cada 10 ms) e uma `hpc-performance`. Elas explicam o resultado e não entram na média.

## Métricas

| Métrica | Origem |
|---|---|
| Tempo oficial T | `multiply_s`, nas execuções `timing`: média e desvio padrão amostral |
| Leitura e tempo total | `read_s` e `total_s` (leitura, multiplicação e checksum), nas mesmas execuções |
| CPU Time da função de multiplicação | `hotspots` |
| CPI (ciclos por instrução) | `hotspots` |
| Memory Bound, Cache Bound, banda de memória | `hpc-performance` |
| Distribuição, cálculo e reunião | `distribute_s`, `compute_s` e `gather_s` nas versões MPI: o maior valor entre os processos, com a espera incluída. Por isso a soma pode passar de T |
| Desbalanceamento | `compute_s` (processo mais lento) em relação a `compute_min_s` (mais rápido) |
| Speedup | S = T_seq(n) / T(n, p) |
| Eficiência | E = S / p |
| Ganho sobre a IA | T_ia / T_opt, com mesmos n, núcleos e nós, cada versão com as suas flags |

`multiply_s` começa com A e B em memória e termina com C pronta, incluindo a alocação de C. Nas versões
MPI, A e B começam no processo 0 e C termina nele: o tempo inclui distribuir os dados, calcular e reunir
o resultado. Uma barreira antes do início deixa de fora a espera pela leitura dos arquivos.

Nas versões MPI, o VTune observa só o nó do processo 0, e o CPU Time soma os processos desse nó. O CPI e
os índices de memória incluem a inicialização do `mpirun`, que pesa nas execuções curtas (n = 1000).

## Validade

- O checksum de cada execução deve ser igual ao da sequencial para o mesmo n. Na sequencial, a referência
  é a primeira execução de cada tamanho. Se divergir, o job para.
- **Origem do speedup:** a sequencial é o laço i-j-k, que percorre B por colunas. Uma versão MPI que também
  melhore o laço local pode ter speedup maior que o número de núcleos. A execução com 1 processo mostra
  quanto do ganho vem do laço; a razão entre T(n, 1) e T(n, p) da mesma versão, quanto vem do paralelismo.
- Desvio padrão acima de 5% da média: a configuração inteira é repetida. Execuções isoladas nunca são
  descartadas.
- **Banda de memória:** o VTune 2021.1.1 chega a informar média menor para o nó inteiro do que para um
  só processador, o que é inconsistente. As duas são registradas e servem só como indicação.
- **Limitação:** T não inclui a inicialização do programa, a leitura dos arquivos nem o checksum. O
  speedup descreve a multiplicação, e não a execução do programa inteiro. `read_s` e `total_s` ficam
  registrados para mostrar o peso dessas partes.

## Como reproduzir

Na raiz do projeto, no PCAD:

```
sbatch --export=ALL,SIZES="1000 5000",REPS=5 --time=01:15:00 scripts/slurm/seq.slurm
sbatch --export=ALL,SIZES=10000,REPS=5,PROFILE=no --time=07:30:00 scripts/slurm/seq.slurm
sbatch --export=ALL,SIZES=10000,REPS=0 --time=03:00:00 scripts/slurm/seq.slurm

export VERSIONS=ia SIZES="1000 5000 10000" REPS=5
CORES_LIST="1 2 4 10 20" sbatch --nodes=1 --time=03:00:00 scripts/slurm/mpi.slurm
CORES_LIST="20 40"       sbatch --nodes=2 --time=01:00:00 scripts/slurm/mpi.slurm
# De novo com VERSIONS=opt, para a otimizada

python3 scripts/summarize.py results/raw/*/*/runs.csv > results/summary.csv
```

Há um job para cada número de nós, para não reservar nós parados. Os jobs MPI exigem os resultados da
sequencial em `results/raw/seq`, de onde vem o checksum esperado.

O tamanho 10000 é dividido em dois jobs, que podem rodar em nós diferentes: as execuções oficiais
(`PROFILE=no`) e as coletas do VTune (`REPS=0`). As 5 execuções oficiais de um mesmo tamanho ficam sempre
no mesmo job, e portanto no mesmo nó. O checksum dos dois jobs deve ser igual.

Todos os resultados ficam em `results/`, com uma pasta por job:

```
results/
  summary.csv              resumo de todas as versões (média, desvio, speedup)
  raw/<seq ou mpi>/<jobid>/
    runs.csv               uma linha por execução, com ou sem VTune
    env.txt                nó, CPU, governor, versões, flags e commit
    bindings.txt           núcleo de cada processo (só MPI)
    *_timing_*             saída das execuções oficiais
    *_hotspots_*, *_hpc-performance_*   relatórios exportados do VTune
    vtune.tar.gz           resultado bruto do VTune, para abrir na interface (fora do Git)
```

Para abrir na interface do VTune, extrair dentro da pasta do job: `tar xzf vtune.tar.gz` cria `vtune/`,
que também fica fora do Git.
