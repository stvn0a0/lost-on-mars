#include "filter.h"

#include <algorithm>
#include <cmath>

static const double DRIFT_M = 0.4, SHARPNESS = 20;
static const float FLOOR_ = 0.02f;  // any photo may be plain wrong

double new_ground(double moved, double radius) {
  double x = std::min(moved / (2 * radius), 1.0);
  return 1 - 2 / M_PI * (std::acos(x) - x * std::sqrt(1 - x * x));
}
double vote_weight(double share) { return std::min(1.0, 4 * share); }

GridFilter::GridFilter() : p_(SIDE, SIDE) {
  for (int y = 0; y < SIDE; y++)
    for (int x = 0; x < SIDE; x++) {
      double e = (x - K) * CELL, n = (y - K) * CELL;
      p_.row(y)[x] = float(std::exp(-(e * e + n * n) / 2));
    }
  settle();
}

void GridFilter::settle() {
  double total = 0;
  for (float v : p_.v) total += v;
  if (total > 0) {
    float k = float(1 / total);
    for (float& v : p_.v) v *= k;
  } else {
    std::fill(p_.v.begin(), p_.v.end(), 1.f / p_.v.size());
  }
}

void GridFilter::move() {
  p_ = blur(p_, DRIFT_M / CELL);
  settle();
}

void GridFilter::vote(const Image& s, double ce, double cn, double weight, double sx, double sy) {
  float top = *std::max_element(s.v.begin(), s.v.end());
  Image likely(s.w, s.h);
  for (size_t i = 0; i < s.v.size(); i++) likely.v[i] = (1 - FLOOR_) * std::exp(float(SHARPNESS) * (s.v[i] - top));
  int half = s.w / 2;
  auto at = [&](int x, int y) { return x < 0 || y < 0 || x >= s.w || y >= s.h ? 0.f : likely.row(y)[x]; };
  const float outside = std::pow(FLOOR_, float(weight));
  for (int y = 0; y < SIDE; y++) {
    double row = half - ((K - y) * CELL - cn) / sy;
    int y0 = int(std::floor(row));
    float fy = float(row - y0);
    for (int x = 0; x < SIDE; x++) {
      float& p = p_.row(y)[x];
      double col = half + ((x - K) * CELL - ce) / sx;
      int x0 = int(std::floor(col));
      if (y0 < -1 || y0 >= s.h || x0 < -1 || x0 >= s.w) {
        p *= outside;
        continue;
      }
      if (p == 0) continue;
      float fx = float(col - x0);
      float v = (at(x0, y0) * (1 - fx) + at(x0 + 1, y0) * fx) * (1 - fy) + (at(x0, y0 + 1) * (1 - fx) + at(x0 + 1, y0 + 1) * fx) * fy;
      p *= weight == 1 ? v + FLOOR_ : std::pow(v + FLOOR_, float(weight));
    }
  }
  settle();
}

void GridFilter::push(double de, double dn) {
  int x = int(std::nearbyint(de / CELL)), y = int(std::nearbyint(-dn / CELL));
  Image moved(SIDE, SIDE);
  for (int j = std::max(y, 0); j < std::min(SIDE, SIDE + y); j++)
    for (int i = std::max(x, 0); i < std::min(SIDE, SIDE + x); i++) moved.row(j)[i] = p_.row(j - y)[i - x];
  p_ = std::move(moved);
  settle();
}

void GridFilter::widen(double half_m) {
  double e, n;
  mean(e, n);
  for (int y = 0; y < SIDE; y++)
    for (int x = 0; x < SIDE; x++) p_.row(y)[x] = std::abs((x - K) * CELL - e) <= half_m && std::abs((K - y) * CELL - n) <= half_m;
  settle();
}

void GridFilter::mean(double& e, double& n) const {
  e = n = 0;
  for (int y = 0; y < SIDE; y++) {
    double line = 0, side = 0;
    const float* p = p_.row(y);
    for (int x = 0; x < SIDE; x++) line += p[x], side += double(p[x]) * (x - K);
    e += side * CELL, n += line * (K - y) * CELL;
  }
}

double GridFilter::spread() const {
  double e, n, total = 0;
  mean(e, n);
  for (int y = 0; y < SIDE; y++) {
    const float* p = p_.row(y);
    double dn = (K - y) * CELL - n;
    for (int x = 0; x < SIDE; x++) {
      double de = (x - K) * CELL - e;
      total += p[x] * (de * de + dn * dn);
    }
  }
  return std::sqrt(total);
}
