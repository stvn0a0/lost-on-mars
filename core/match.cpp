#include "match.h"

#include <algorithm>
#include <cmath>
#include <type_traits>

Prepared prepare(const uint8_t* photo, const Camera& cam, const double q[4], double height, const View& view) {
  static const double factors[HEIGHTS] = {0.9, 1.0, 1.1};
  Prepared p;
  for (int k = 0; k < HEIGHTS; k++) {
    Image flat = flatten(photo, cam, q, height * factors[k], view, SIZE, p.mask[k]);
    p.texture[k] = highpass(flat, p.mask[k]);
  }
  return p;
}

Image map_piece(const Bytes& map, int x0, int y0, int x1, int y1) {
  const int edge = 36;  // the wide blur reaches this far
  int w = x1 - x0 + 2 * edge, h = y1 - y0 + 2 * edge;
  Image raw(w, h), there(w, h), out(x1 - x0, y1 - y0);
  for (int y = 0; y < h; y++) {
    int my = y0 - edge + y;
    if (my < 0 || my >= map.h) continue;
    int from = std::max(0, edge - x0), to = std::min(w, map.w - x0 + edge);
    const uint8_t* line = map.v.data() + size_t(my) * map.w;
    for (int x = from; x < to; x++) raw.row(y)[x] = line[x0 - edge + x], there.row(y)[x] = 1;
  }
  Image hp = highpass(raw, there);
  for (int y = 0; y < out.h; y++) std::copy_n(hp.row(y + edge) + edge, out.w, out.row(y));
  return out;
}

Matcher::Matcher(Bytes map) : map_(std::move(map)), across_((map_.w + SQUARE - 1) / SQUARE), down_((map_.h + SQUARE - 1) / SQUARE), squares_(size_t(across_) * down_) {}

Image Matcher::piece(int x0, int y0, int x1, int y1) {
  Image out(x1 - x0, y1 - y0);  // whatever hangs over the edge stays empty
  calls_++;
  for (int j = std::max(y0, 0) / SQUARE; j < down_ && j * SQUARE < y1; j++)
    for (int i = std::max(x0, 0) / SQUARE; i < across_ && i * SQUARE < x1; i++) {
      const int left = i * SQUARE, top = j * SQUARE;
      Square& s = squares_[size_t(j) * across_ + i];
      if (s.numbers.v.empty()) {
        if (kept_ == KEEP) {
          Square* oldest = nullptr;
          for (Square& o : squares_)
            if (!o.numbers.v.empty() && (!oldest || o.used < oldest->used)) oldest = &o;
          oldest->numbers = {};
        } else {
          kept_++;
        }
        s.numbers = map_piece(map_, left, top, left + SQUARE, top + SQUARE);
      }
      s.used = calls_;
      const int from = std::max(x0, left), to = std::min(x1, left + SQUARE);
      for (int y = std::max(y0, top); y < std::min(y1, top + SQUARE); y++) std::copy_n(s.numbers.row(y - top) + from - left, to - from, out.row(y - y0) + from - x0);
    }
  return out;
}

/** count numbers from a on, together with their mirror images, which run backward from b. */
static void multiply(const Complex2& p, const Complex2& z, Complex2& sums, Complex2& cross, size_t a, size_t b, int count, bool second) {
  const float *pr = &p.re[a], *pi = &p.im[a], *zr = &z.re[a], *zi = &z.im[a], *pr2 = &p.re[b], *pi2 = &p.im[b], *zr2 = &z.re[b], *zi2 = &z.im[b];
  float *__restrict sr = &sums.re[a], *__restrict si = &sums.im[a], *__restrict xr = &cross.re[a], *__restrict xi = &cross.im[a];
  auto go = [&](auto rides_along) {
    for (int i = 0; i < count; i++) {
      float mr = (pr[i] + pr2[-i]) / 2, mi = (pi[i] - pi2[-i]) / 2, tr = (pi[i] + pi2[-i]) / 2, ti = (pr2[-i] - pr[i]) / 2;
      float gr = (zr[i] + zr2[-i]) / 2, gi = (zi[i] - zi2[-i]) / 2;
      sr[i] = zr[i] * mr + zi[i] * mi, si[i] = zi[i] * mr - zr[i] * mi;
      float cr = gr * tr + gi * ti, ci = gi * tr - gr * ti;
      if constexpr (rides_along) xr[i] -= ci, xi[i] += cr;
      else xr[i] = cr, xi[i] = ci;
    }
  };
  second ? go(std::true_type{}) : go(std::false_type{});  // the second height rides along as the imaginary part
}

/** One row of scores: how well the photo fits, in units of how rough the map is there. */
static void score(float* __restrict out, const float* cross, const float* total, const float* square, float area, float strength, int count) {
  for (int i = 0; i < count; i++) out[i] = cross[i] / std::sqrt(std::max(square[i] - total[i] * total[i] / area, 0.1f) * strength);
}

Image Matcher::slide(const Prepared& photo, int x, int y, int half, Best* best) {
  const int r = half + SIZE / 2, side = 2 * half + 1, n = good_size(2 * r);
  auto& fft = ffts_[n];
  if (!fft) fft = std::make_unique<Fft2>(n);
  const float shrink = 1 / 32.f;  // keeps the squares about as large as the values, which loses less precision

  // Map and squared map travel together as the two halves of one complex picture.
  Image region = piece(x - r, y - r, x + r, y + r);
  Complex2 &z = z_, &p = photo_, &sums = sums_, &cross = cross_;
  for (Complex2* c : {&z, &p, &sums, &cross}) c->fit(n);
  for (int j = 0; j < region.h; j++)
    for (int i = 0; i < region.w; i++) {
      float v = region.row(j)[i];
      z.re[size_t(j) * n + i] = v, z.im[size_t(j) * n + i] = v * v * shrink;
    }
  fft->forward(z, region.w);

  Image out(side, side, -9), total[HEIGHTS], square[HEIGHTS];
  float strength[HEIGHTS], area[HEIGHTS];
  std::vector<float> line(side);
  auto finish = [&](int k, const std::vector<float>& c) {
    for (int j = 0; j < side; j++) {
      score(line.data(), c.data() + size_t(j) * n, total[k].row(j), square[k].row(j), area[k], strength[k], side);
      float* top = out.row(j);
      if (!best) {
        for (int i = 0; i < side; i++) top[i] = line[i] > top[i] ? line[i] : top[i];
        continue;
      }
      for (int i = 0; i < side; i++)
        if (line[i] > top[i]) {
          // Compare first: at the same spot, writing the score would hide that this height is better.
          if (best->height < 0 || line[i] > out.row(best->row)[best->col]) *best = {k, j, i};
          top[i] = line[i];
        }
    }
  };
  if (best) *best = {-1, 0, 0};
  for (int k = 0; k < HEIGHTS; k++) {
    const Image &m = photo.mask[k], &t = photo.texture[k];
    double count = 0, sum = 0, squares = 0;
    for (size_t i = 0; i < m.v.size(); i++) count += m.v[i], sum += t.v[i] * m.v[i];
    count = std::max(count, 1.0);
    for (int j = 0; j < SIZE; j++)
      for (int i = 0; i < SIZE; i++) {
        float v = (t.row(j)[i] - float(sum / count)) * m.row(j)[i];
        p.re[size_t(j) * n + i] = m.row(j)[i], p.im[size_t(j) * n + i] = v;
        squares += v * v;
      }
    area[k] = float(count), strength[k] = float(std::max(squares, 1e-6));
    fft->forward(p, SIZE);

    // Pull mask and texture apart again (a real picture's transform is mirrored), multiply with the map.
    for (int j = 0; j < n; j++) {
      const size_t a = size_t(j) * n, b = size_t(j ? n - j : 0) * n;
      multiply(p, z, sums, cross, a, b, 1, k == 1);
      multiply(p, z, sums, cross, a + 1, b + n - 1, n - 1, k == 1);
    }
    fft->inverse(sums, side);
    total[k] = Image(side, side), square[k] = Image(side, side);
    for (int j = 0; j < side; j++)
      for (int i = 0; i < side; i++) total[k].row(j)[i] = sums.re[size_t(j) * n + i], square[k].row(j)[i] = sums.im[size_t(j) * n + i] / shrink;
    if (k == 0) continue;
    fft->inverse(cross, side);
    if (k == 1) finish(0, cross.re), finish(1, cross.im);
    else finish(2, cross.re);
  }
  return out;
}
