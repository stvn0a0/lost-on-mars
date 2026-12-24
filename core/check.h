// Am I lost? Turns the last few photos' evidence into YES, NO or NOT SURE.
#pragma once
#include <algorithm>

enum Answer { NOT_SURE = 0, NO = 1, YES = 2 };

struct LostCheck {
  double no_at, yes_at, max_spread, average = 0.5, weight = 0;

  Answer update(double p, double spread, double w) {
    const double memory = 1.0, least = 0.1;
    w = std::max(w, least);
    average = (average * weight + p * w) / (weight + w);
    weight = std::min(weight + w, memory);
    if (average <= yes_at) return YES;
    if (average >= no_at && spread <= max_spread) return NO;
    return NOT_SURE;
  }
};
