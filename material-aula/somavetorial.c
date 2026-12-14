
#include <stdio.h>

#define N 16

int main() {
    int A[N], B[N], C[N];

    // Inicializa os vetores
    for (int i = 0; i < N; i++) {
        A[i] = i;
        B[i] = i * 2;
    }

    // Soma vetorial sequencial
    for (int i = 0; i < N; i++) {
        C[i] = A[i] + B[i];
    }

    // Imprime o resultado
    for (int i = 0; i < N; i++) {
        printf("C[%d] = %d\n", i, C[i]);
    }

    return 0;
}
