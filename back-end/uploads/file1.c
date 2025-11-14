/* file1.c */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int factorial(int n) {
    if (n == 0) return 1;
    return n * factorial(n - 1);
}

int fibonacci(int n) {
    if (n <= 1) return n;
    return fibonacci(n - 1) + fibonacci(n - 2);
}

void printPatterns(int rows) {
    for (int i = 1; i <= rows; i++) {
        for (int j = 1; j <= i; j++) printf("*");
        printf("\n");
    }
}

int main() {
    int n;
    printf("Enter a number: ");
    scanf("%d", &n);
    printf("Factorial: %d\n", factorial(n));
    printf("Fibonacci(%d): %d\n", n, fibonacci(n));
    printf("Pattern:\n");
    printPatterns(n);
    return 0;
}
