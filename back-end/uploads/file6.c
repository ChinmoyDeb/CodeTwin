/* file6.c */
#include <stdio.h>

int findMax(int *arr, int n) {
    int max = arr[0];
    for (int i = 1; i < n; i++) {
        if (arr[i] > max)
            max = arr[i];
    }
    return max;
}

int findMin(int *arr, int n) {
    int min = arr[0];
    for (int i = 1; i < n; i++) {
        if (arr[i] < min)
            min = arr[i];
    }
    return min;
}

int main() {
    int values[] = {8, 4, 6, 3, 9, 2};
    int n = sizeof(values) / sizeof(values[0]);
    printf("Max value: %d\n", findMax(values, n));
    printf("Min value: %d\n", findMin(values, n));
    return 0;
}
