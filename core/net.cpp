#include "net.h"

#include <algorithm>
#include <cmath>

bool MatchNet::read(const float* at, int count) {
  const int shape[4][3] = {{4, 32, 5}, {32, 48, 3}, {48, 64, 3}, {64, 96, 3}};
  int need = 193;
  for (auto& s : shape) need += s[0] * s[1] * s[2] * s[2] + 4 * s[1];
  if (count != need) return false;
  auto take = [&](int n) {
    std::vector<float> v(at, at + n);
    at += n;
    return v;
  };
  for (auto& s : shape) {
    Layer l{s[0], s[1], s[2], {}, {}, {}, {}, {}};
    l.weight = take(l.in * l.out * l.size * l.size);
    l.gain = take(l.out), l.shift = take(l.out), l.mean = take(l.out), l.var = take(l.out);
    layers_.push_back(std::move(l));
  }
  last_ = take(192), bias_ = take(1);
  return true;
}

float MatchNet::operator()(const float* x) const {
  int side = SIDE;
  const size_t area = SIDE * SIDE;
  std::vector<float> a(x, x + 3 * area);
  a.resize(4 * area);
  for (size_t i = 0; i < area; i++) a[3 * area + i] = x[i] * x[area + i];  // bright where both agree
  for (auto& l : layers_) {
    int half = l.size / 2, small = side / 2;
    std::vector<float> next(size_t(l.out) * small * small), sum(size_t(side) * side);
    for (int o = 0; o < l.out; o++) {
      std::fill(sum.begin(), sum.end(), 0.f);
      for (int i = 0; i < l.in; i++)
        for (int ky = 0; ky < l.size; ky++)
          for (int kx = 0; kx < l.size; kx++) {
            float w = l.weight[((size_t(o) * l.in + i) * l.size + ky) * l.size + kx];
            int dy = ky - half, dx = kx - half;
            for (int y = std::max(0, -dy); y < std::min(side, side - dy); y++) {
              const float* from = &a[(size_t(i) * side + y + dy) * side];
              float* to = &sum[size_t(y) * side];
              for (int c = std::max(0, -dx); c < std::min(side, side - dx); c++) to[c] += w * from[c + dx];
            }
          }
      float gain = l.gain[o] / std::sqrt(l.var[o] + 1e-5f), shift = l.shift[o] - l.mean[o] * gain;
      for (int y = 0; y < small; y++)
        for (int c = 0; c < small; c++) {
          const float* s = &sum[size_t(2 * y) * side + 2 * c];
          float m = std::max(std::max(s[0] * gain + shift, s[1] * gain + shift), std::max(s[side] * gain + shift, s[side + 1] * gain + shift));
          next[(size_t(o) * small + y) * small + c] = std::max(m, 0.f);
        }
    }
    a = std::move(next);
    side = small;
  }
  int n = side * side, kinds = int(last_.size()) / 2;
  float total = bias_[0];
  for (int o = 0; o < kinds; o++) {
    const float* v = &a[size_t(o) * n];
    float sum = 0, top = v[0];
    for (int i = 0; i < n; i++) sum += v[i], top = std::max(top, v[i]);
    total += last_[o] * sum / n + last_[kinds + o] * top;
  }
  return 1 / (1 + std::exp(-total));
}

std::vector<float> net_input(const Image& texture, const Image& mask, const Image& ground) {
  const int S = MatchNet::SIDE, n = S * S, from = SIZE / 2 - S;
  std::vector<float> x(3 * n);
  float* m = &x[2 * n];
  auto small = [&](const Image& t, int r, int c) {
    const float *a = t.row(from + 2 * r) + from + 2 * c, *b = t.row(from + 2 * r + 1) + from + 2 * c;
    return (a[0] + a[1] + b[0] + b[1]) / 4;
  };
  double count = 0;
  for (int i = 0; i < n; i++) count += m[i] = small(mask, i / S, i % S) > 0.99f;
  count = std::max(count, 1.0);
  auto even = [&](const Image& t, float* out) {
    double sum = 0, squares = 0;
    for (int i = 0; i < n; i++) sum += out[i] = small(t, i / S, i % S) * m[i];
    for (int i = 0; i < n; i++) out[i] = (out[i] - float(sum / count)) * m[i], squares += out[i] * out[i];
    float k = float(1 / std::sqrt(squares / count + 1e-3));
    for (int i = 0; i < n; i++) out[i] *= k;
  };
  even(texture, &x[0]);
  even(ground, &x[n]);
  return x;
}
