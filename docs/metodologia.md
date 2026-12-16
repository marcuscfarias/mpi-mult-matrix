# Metodologia experimental

Vale para todas as versões (sequencial, gerada por IA e otimizada). Comparar versões só faz sentido
se problema, dados, máquina, compilação e forma de medir forem os mesmos.

## Ambiente

| Item | Valor |
|---|---|
| Máquina | Partição hype do PCAD. Por nó: 2 × Xeon E5-2650 v3 (Haswell, 2,3 GHz), 20 núcleos físicos, 128 GB |
| Nós | hype1, hype2, hype3 e hype5, em uso exclusivo. hype4 está em manutenção |
| Compilação | gcc do nó, `-std=c11 -O2 -gdwarf-4 -fno-omit-frame-pointer` |
| Medição | Cronômetro do próprio programa (tempo oficial) e Intel VTune 2021.1.1 (diagnóstico) |

`-gdwarf-4` permite ao VTune ligar o tempo às linhas do código, e `-fno-omit-frame-pointer`, às
chamadas de função. O nível de otimização pode ser revisto (`make OPT="-O3 -march=haswell"`), mas
mudá-lo exige medir de novo todas as versões. Por isso ele é registrado em cada linha de resultado.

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
| 4 | 80 |

A comparação entre 20 núcleos em 1 nó e em 2 nós isola o custo da rede.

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
| Speedup | S = T_seq(n) / T(n, p) |
| Eficiência | E = S / p |
| Ganho sobre a IA | T_ia / T_opt, com mesmos n, núcleos e nós |

`multiply_s` começa com A e B em memória e termina com C pronta, incluindo a alocação de C. Nas versões
MPI, A e B começam no processo 0 e C termina nele: o tempo inclui distribuir os dados, calcular e reunir
o resultado.

## Validade

- O checksum de cada execução deve ser igual ao da sequencial para o mesmo n. Na sequencial, a referência
  é a primeira execução de cada tamanho. Se divergir, o job para.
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
python3 scripts/summarize.py results/raw/seq/*/runs.csv > results/summary.csv
```

O tamanho 10000 é dividido em dois jobs, que podem rodar em nós diferentes: as execuções oficiais
(`PROFILE=no`) e as coletas do VTune (`REPS=0`). As 5 execuções oficiais de um mesmo tamanho ficam sempre
no mesmo job, e portanto no mesmo nó. O checksum dos dois jobs deve ser igual.

Todos os resultados ficam em `results/`, com uma pasta por job:

```
results/
  summary.csv              resumo de todas as versões (média, desvio, speedup)
  raw/<versão>/<jobid>/
    runs.csv               uma linha por execução, com ou sem VTune
    env.txt                nó, CPU, governor, versões, flags e commit
    *_timing_*             saída das execuções oficiais
    *_hotspots_*, *_hpc-performance_*   relatórios exportados do VTune
    vtune.tar.gz           resultado bruto do VTune, para abrir na interface (fora do Git)
```

Para abrir na interface do VTune, extrair dentro da pasta do job: `tar xzf vtune.tar.gz` cria `vtune/`,
que também fica fora do Git.
