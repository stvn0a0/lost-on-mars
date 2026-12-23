#include "image.h"

#include <algorithm>
#include <cmath>

static std::vector<float> bell(double sigma) {
  int half = int(3 * sigma);
  std::vector<float> k(2 * half + 1);
  double total = 0;
  for (int i = -half; i <= half; i++) total += std::exp(-i * i / (2 * sigma * sigma));
  for (int i = -half; i <= half; i++) k[i + half] = float(std::exp(-i * i / (2 * sigma * sigma)) / total);
  return k;
}

Image blur(const Image& in, double sigma) {
  auto k = bell(sigma);
  int half = int(k.size()) / 2, w = in.w, h = in.h;
  Image side(w, h), out(w, h);
  for (int y = 0; y < h; y++) {
    const float* a = in.row(y);
    float* b = side.row(y);
    for (int j = -half; j <= half; j++) {
      float f = k[j + half];
      int from = std::max(0, -j), to = std::min(w, w - j);
      for (int x = from; x < to; x++) b[x] += f * a[x + j];
    }
  }
  for (int y = 0; y < h; y++) {
    float* b = out.row(y);
    for (int j = std::max(-half, -y); j <= std::min(half, h - 1 - y); j++) {
      const float* a = side.row(y + j);
      float f = k[j + half];
      for (int x = 0; x < w; x++) b[x] += f * a[x];
    }
  }
  return out;
}

Image highpass(const Image& in, const Image& mask) {
  Image cut(in.w, in.h), out(in.w, in.h);
  for (size_t i = 0; i < cut.v.size(); i++) cut.v[i] = in.v[i] * mask.v[i];
  Image a = blur(cut, 1), b = blur(cut, 12), ma = blur(mask, 1), mb = blur(mask, 12);
  for (size_t i = 0; i < out.v.size(); i++) out.v[i] = (a.v[i] / (ma.v[i] + 1e-4f) - b.v[i] / (mb.v[i] + 1e-4f)) * mask.v[i];
  return out;
}
