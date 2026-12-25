#include "match.h"

#include <algorithm>
#include <cmath>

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

Image Matcher::slide(const Prepared& photo, int x, int y, int half, Best* best) {
  const int r = half + SIZE / 2, side = 2 * half + 1, n = good_size(2 * r);
  auto& fft = ffts_[n];
  if (!fft) fft = std::make_unique<Fft2>(n);
  const float shrink = 1 / 32.f;  // keeps the squares about as large as the values, which loses less precision

  // Map and squared map travel together as the two halves of one complex picture.
  Image region = piece(x - r, y - r, x + r, y + r);
  Complex2 z(n);
  for (int j = 0; j < region.h; j++)
    for (int i = 0; i < region.w; i++) {
      float v = region.row(j)[i];
      z.re[size_t(j) * n + i] = v, z.im[size_t(j) * n + i] = v * v * shrink;
    }
  fft->forward(z, region.w);

  Image out(side, side, -9), total[HEIGHTS], square[HEIGHTS];
  Complex2 cross(n);
  float strength[HEIGHTS], area[HEIGHTS];
  auto finish = [&](int k, const std::vector<float>& c) {
    for (int j = 0; j < side; j++)
      for (int i = 0; i < side; i++) {
        float t = total[k].row(j)[i], spread = std::max(square[k].row(j)[i] - t * t / area[k], 0.1f);
        float s = c[size_t(j) * n + i] / std::sqrt(spread * strength[k]);
        if (s > out.row(j)[i]) {
          // Compare first: at the same spot, writing s would hide that this height is better.
          if (best && (best->height < 0 || s > out.row(best->row)[best->col])) *best = {k, j, i};
          out.row(j)[i] = s;
        }
      }
  };
  if (best) *best = {-1, 0, 0};
  for (int k = 0; k < HEIGHTS; k++) {
    const Image &m = photo.mask[k], &t = photo.texture[k];
    double count = 0, sum = 0, squares = 0;
    for (size_t i = 0; i < m.v.size(); i++) count += m.v[i], sum += t.v[i] * m.v[i];
    count = std::max(count, 1.0);
    Complex2 p(n);
    for (int j = 0; j < SIZE; j++)
      for (int i = 0; i < SIZE; i++) {
        float v = (t.row(j)[i] - float(sum / count)) * m.row(j)[i];
        p.re[size_t(j) * n + i] = m.row(j)[i], p.im[size_t(j) * n + i] = v;
        squares += v * v;
      }
    area[k] = float(count), strength[k] = float(std::max(squares, 1e-6));
    fft->forward(p, SIZE);

    // Pull mask and texture apart again (a real picture's transform is mirrored), multiply with the map.
    Complex2 sums(n);
    if (k != 1) std::fill(cross.re.begin(), cross.re.end(), 0.f), std::fill(cross.im.begin(), cross.im.end(), 0.f);
    for (int j = 0; j < n; j++) {
      int mj = j ? n - j : 0;
      for (int i = 0; i < n; i++) {
        size_t a = size_t(j) * n + i, b = size_t(mj) * n + (i ? n - i : 0);
        float mr = (p.re[a] + p.re[b]) / 2, mi = (p.im[a] - p.im[b]) / 2, tr = (p.im[a] + p.im[b]) / 2, ti = (p.re[b] - p.re[a]) / 2;
        float gr = (z.re[a] + z.re[b]) / 2, gi = (z.im[a] - z.im[b]) / 2;
        sums.re[a] = z.re[a] * mr + z.im[a] * mi, sums.im[a] = z.im[a] * mr - z.re[a] * mi;
        float cr = gr * tr + gi * ti, ci = gi * tr - gr * ti;
        if (k == 1) cross.re[a] -= ci, cross.im[a] += cr;  // the second height rides along as the imaginary part
        else cross.re[a] = cr, cross.im[a] = ci;
      }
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
