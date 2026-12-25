// The fast Fourier transform for square pictures. It turns "try every shift" into one multiplication per number.
#pragma once
#include <vector>

/** Smallest size from n up that is made only of 2s, 3s and 5s. */
int good_size(int n);

struct Complex2 {  // an n x n picture of complex numbers, real and imaginary parts apart
  int n = 0;
  std::vector<float> re, im;
  explicit Complex2(int n = 0) : n(n), re(size_t(n) * n), im(size_t(n) * n) {}
  /** Room for an m x m picture. What it holds is left over from before. */
  void fit(int m) {
    n = m;
    if (re.size() < size_t(m) * m) re.resize(size_t(m) * m), im.resize(size_t(m) * m);
  }
};

class Fft2 {
 public:
  explicit Fft2(int n);
  /** Only the first `filled` rows and columns are read. The rest counts as zero, whatever it holds. */
  void forward(Complex2& a, int filled);
  /** Afterwards only the first `wanted` rows are right. */
  void inverse(Complex2& a, int wanted);

 private:
  struct Stage {
    int radix, length, stride;
    std::vector<float> c, s;  // turning factors
  };
  int n_;
  std::vector<Stage> stages_;
  Complex2 other_;
  std::vector<float> work_[4];
  /** Transform along the first index of the first `lines` columns. The result comes out transposed. Rows from `filled` on count as zero. */
  void pass(const float* re, const float* im, float* out_re, float* out_im, int lines, int filled);
  void lines(float*& re, float*& im, float*& re2, float*& im2, int side_by_side);
};
