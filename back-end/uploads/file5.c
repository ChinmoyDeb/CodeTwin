/* file5.c */
#include <stdio.h>

int findMax(int *arr, int n) {
    int max = arr[0];
    for (int i = 1; i < n; i++)
        if (arr[i] > max)
            max = arr[i];
    return max;
}

int findMin(int *arr, int n) {
    int min = arr[0];
    for (int i = 1; i < n; i++)
        if (arr[i] < min)
            min = arr[i];
    return min;
}

int main() {
    int data[] = {8, 4, 6, 3, 9, 2};
    int n = sizeof(data) / sizeof(data[0]);
    printf("Max: %d\n", findMax(data, n));
    printf("Min: %d\n", findMin(data, n));
    return 0;
}
