/* file4.c */
#include <stdio.h>

void sumAndTranspose(int m1[2][2], int m2[2][2], int out[2][2]) {
    int i, j;
    for (i = 0; i < 2; i++) {
        for (j = 0; j < 2; j++) {
            out[j][i] = m1[i][j] + m2[i][j];   // combined step
        }
    }
}

void display(int m[2][2]) {
    for (int r = 0; r < 2; r++) {
        for (int c = 0; c < 2; c++) {
            printf("%d ", m[r][c]);
        }
        printf("\n");
    }
}

int main() {
    int X[2][2] = {{2, 1}, {4, 3}};
    int Y[2][2] = {{6, 5}, {8, 7}};
    int res[2][2];

    sumAndTranspose(X, Y, res);
    printf("Result after sum and transpose:\n");
    display(res);
    return 0;
}
