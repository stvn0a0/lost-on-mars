#include "fft.h"

#include <algorithm>
#include <cmath>

static const int BATCH = 16;  // columns done together, so the processor can work on several at once

int good_size(int n) {
  for (;; n++) {
    int m = n;
    for (int f : {2, 3, 5})
      while (m % f == 0) m /= f;
    if (m == 1) return n;
  }
}

Fft2::Fft2(int n) : n_(n), other_(n) {
  int left = n, stride = 1;
  while (left > 1) {
    int r = left % 4 == 0 ? 4 : left % 2 == 0 ? 2 : left % 3 == 0 ? 3 : 5;
    Stage st{r, left, stride, {}, {}};
    int m = left / r;
    for (int p = 0; p < m; p++)
      for (int k = 0; k < r; k++) {
        double turn = -2 * M_PI * p * k / left;
        st.c.push_back(float(std::cos(turn)));
        st.s.push_back(float(std::sin(turn)));
      }
    stages_.push_back(std::move(st));
    left = m;
    stride *= r;
  }
  for (auto& w : work_) w.resize(size_t(n) * BATCH);
}

/** One step (Stockham's way, which needs no reordering at the end): split into `radix` parts and combine them. */
template <int R>
static void butterfly(const float* __restrict xr, const float* __restrict xi, float* __restrict yr, float* __restrict yi, int m, int run, const float* c, const float* s) {
  static const float s3 = float(std::sqrt(3.0) / 2);
  static const float c1 = float(std::cos(2 * M_PI / 5)), c2 = float(std::cos(4 * M_PI / 5)), s1 = float(std::sin(2 * M_PI / 5)), s2 = float(std::sin(4 * M_PI / 5));
  for (int p = 0; p < m; p++) {
    const float *a[R], *b[R], *wc = c + p * R, *ws = s + p * R;
    float *u[R], *v[R];
    for (int k = 0; k < R; k++) {
      a[k] = xr + size_t(run) * (p + m * k), b[k] = xi + size_t(run) * (p + m * k);
      u[k] = yr + size_t(run) * (R * p + k), v[k] = yi + size_t(run) * (R * p + k);
    }
    for (int q = 0; q < run; q++) {
      float fr[R], fi[R];
      if constexpr (R == 2) {
        fr[0] = a[0][q] + a[1][q], fi[0] = b[0][q] + b[1][q];
        fr[1] = a[0][q] - a[1][q], fi[1] = b[0][q] - b[1][q];
      } else if constexpr (R == 3) {
        float tr = a[1][q] + a[2][q], ti = b[1][q] + b[2][q], dr = s3 * (a[1][q] - a[2][q]), di = s3 * (b[1][q] - b[2][q]);
        float mr = a[0][q] - 0.5f * tr, mi = b[0][q] - 0.5f * ti;
        fr[0] = a[0][q] + tr, fi[0] = b[0][q] + ti;
        fr[1] = mr + di, fi[1] = mi - dr;
        fr[2] = mr - di, fi[2] = mi + dr;
      } else if constexpr (R == 4) {
        float pr = a[0][q] + a[2][q], pi = b[0][q] + b[2][q], mr = a[0][q] - a[2][q], mi = b[0][q] - b[2][q];
        float qr = a[1][q] + a[3][q], qi = b[1][q] + b[3][q], nr = a[1][q] - a[3][q], ni = b[1][q] - b[3][q];
        fr[0] = pr + qr, fi[0] = pi + qi;
        fr[1] = mr + ni, fi[1] = mi - nr;
        fr[2] = pr - qr, fi[2] = pi - qi;
        fr[3] = mr - ni, fi[3] = mi + nr;
      } else {
        float t1r = a[1][q] + a[4][q], t1i = b[1][q] + b[4][q], d1r = a[1][q] - a[4][q], d1i = b[1][q] - b[4][q];
        float t2r = a[2][q] + a[3][q], t2i = b[2][q] + b[3][q], d2r = a[2][q] - a[3][q], d2i = b[2][q] - b[3][q];
        float m1r = a[0][q] + c1 * t1r + c2 * t2r, m1i = b[0][q] + c1 * t1i + c2 * t2i;
        float m2r = a[0][q] + c2 * t1r + c1 * t2r, m2i = b[0][q] + c2 * t1i + c1 * t2i;
        float n1r = s1 * d1r + s2 * d2r, n1i = s1 * d1i + s2 * d2i, n2r = s2 * d1r - s1 * d2r, n2i = s2 * d1i - s1 * d2i;
        fr[0] = a[0][q] + t1r + t2r, fi[0] = b[0][q] + t1i + t2i;
        fr[1] = m1r + n1i, fi[1] = m1i - n1r;
        fr[2] = m2r + n2i, fi[2] = m2i - n2r;
        fr[3] = m2r - n2i, fi[3] = m2i + n2r;
        fr[4] = m1r - n1i, fi[4] = m1i + n1r;
      }
      u[0][q] = fr[0], v[0][q] = fi[0];
      for (int k = 1; k < R; k++) u[k][q] = fr[k] * wc[k] - fi[k] * ws[k], v[k][q] = fr[k] * ws[k] + fi[k] * wc[k];
    }
  }
}

void Fft2::lines(float*& re, float*& im, float*& re2, float*& im2, int side_by_side) {
  for (auto& st : stages_) {
    int m = st.length / st.radix, run = st.stride * side_by_side;
    auto step = st.radix == 4 ? butterfly<4> : st.radix == 2 ? butterfly<2> : st.radix == 3 ? butterfly<3> : butterfly<5>;
    step(re, im, re2, im2, m, run, st.c.data(), st.s.data());
    std::swap(re, re2);
    std::swap(im, im2);
  }
}

void Fft2::pass(const float* re, const float* im, float* out_re, float* out_im, int count) {
  for (int first = 0; first < count; first += BATCH) {
    int b = std::min(BATCH, count - first);
    float *r = work_[0].data(), *i = work_[1].data(), *r2 = work_[2].data(), *i2 = work_[3].data();
    for (int y = 0; y < n_; y++)
      for (int x = 0; x < b; x++) r[y * b + x] = re[size_t(y) * n_ + first + x], i[y * b + x] = im[size_t(y) * n_ + first + x];
    lines(r, i, r2, i2, b);
    for (int y = 0; y < n_; y++)
      for (int x = 0; x < b; x++) out_re[size_t(first + x) * n_ + y] = r[y * b + x], out_im[size_t(first + x) * n_ + y] = i[y * b + x];
  }
}

void Fft2::forward(Complex2& a, int filled) {
  pass(a.re.data(), a.im.data(), other_.re.data(), other_.im.data(), filled);
  std::fill(other_.re.begin() + size_t(filled) * n_, other_.re.end(), 0.f);
  std::fill(other_.im.begin() + size_t(filled) * n_, other_.im.end(), 0.f);
  pass(other_.re.data(), other_.im.data(), a.re.data(), a.im.data(), n_);
}

void Fft2::inverse(Complex2& a, int wanted) {
  // Swapping real and imaginary parts before and after turns the forward transform into the inverse.
  pass(a.im.data(), a.re.data(), other_.im.data(), other_.re.data(), n_);
  pass(other_.im.data(), other_.re.data(), a.im.data(), a.re.data(), wanted);
  float scale = 1.f / (float(n_) * n_);
  for (size_t i = 0; i < size_t(wanted) * n_; i++) a.re[i] *= scale, a.im[i] *= scale;
}
