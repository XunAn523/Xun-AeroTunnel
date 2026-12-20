// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <vector>

struct Device
{
    struct Impl;
    Impl* impl;
    double *input, *rhs, *solution;
    int count, nnz, n;
    Device(int n, int count, const std::vector<int>& rows, const std::vector<int>& cols,
           const std::vector<int>& offsets, const std::vector<int>& indices);
    Device(const Device&)=delete;
    Device& operator=(const Device&)=delete;
    ~Device();
#ifdef XUN_ASYNC
    void stage();
    int mapBytes=0;
    float transferMs=0,expandMs=0;
#endif
    int solve(bool setup);
};
