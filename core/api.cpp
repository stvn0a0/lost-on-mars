// What JavaScript can call. One Program flies one flight.
#include <cmath>
#include <cstring>
#include <memory>

#include "check.h"
#include "filter.h"
#include "match.h"
#include "net.h"

static const double LOWEST_M = 4, SEARCH_M = 60, WIDE_M = 150, FOOTPRINT = 1.5, SLIDE_M = 3;

struct Fixed {  // the same for the whole flight
  Bytes map;
  View view;
  Camera camera;
  MatchNet net;
};

struct Program {
  std::shared_ptr<const Fixed> fixed;
  std::shared_ptr<Matcher> matcher;
  GridFilter belief;
  LostCheck check{0.45, 0.40, 5.0};
  bool lost = false, started = false;
  double before_e = 0, before_n = 0;

  /** Python's round() goes to the even neighbor at .5, and so does this. */
  int px(double e) const { return int(std::nearbyint(fixed->view.x0 + e / fixed->view.sx)); }
  int py(double n) const { return int(std::nearbyint(fixed->view.y0 - n / fixed->view.sy)); }

  double judge(const Prepared& photo, double e, double n) {
    int half = int(SLIDE_M / fixed->view.sy), x = px(e), y = py(n);
    Best best;
    matcher->slide(photo, fixed->map, x, y, half, &best);
    x += best.col - half, y += best.row - half;
    const int r = SIZE / 2;
    return fixed->net(net_input(photo.texture[best.height], photo.mask[best.height], map_piece(fixed->map, x - r, y - r, x + r, y + r)).data());
  }

  void step(const uint8_t* pixels, const double quat[4], double height, double log_e, double log_n, double* out) {
    const View& v = fixed->view;
    double e, n, p = -1, weight = 0, half = lost ? WIDE_M : SEARCH_M;
    belief.move();
    Answer answer = NOT_SURE;
    if (pixels && height >= LOWEST_M) {
      weight = started ? new_ground(std::hypot(log_e - before_e, log_n - before_n), FOOTPRINT * height) : 1;
      started = true, before_e = log_e, before_n = log_n;
      Prepared photo = prepare(pixels, fixed->camera, quat, height, v);
      belief.mean(e, n);
      int x = px(log_e + e), y = py(log_n + n);
      Image s = matcher->slide(photo, fixed->map, x, y, int(half / v.sy));
      belief.vote(s, (x - v.x0) * v.sx - log_e, -(y - v.y0) * v.sy - log_n, vote_weight(weight), v.sx, v.sy);
      belief.mean(e, n);
      p = judge(photo, log_e + e, log_n + n);
      answer = check.update(p, belief.spread(), weight);
    }
    belief.mean(e, n);
    double row[7] = {log_e + e, log_n + n, belief.spread(), p, double(answer), half, weight};
    std::memcpy(out, row, sizeof row);
    if (answer == YES && !lost) belief.widen(WIDE_M);
    if (answer != NOT_SURE) lost = answer == YES;
  }
};

#define EXPORT extern "C" __attribute__((used, visibility("default")))

/** view: x0, y0, sx, sy, heading. camera: 18 numbers. Returns 0 when the weights don't fit. */
EXPORT Program* lm_new(const uint8_t* map, int w, int h, const double* view, const double* camera, const float* weights, int count) {
  auto f = std::make_shared<Fixed>();
  if (!f->net.read(weights, count)) return nullptr;
  f->map = {w, h, std::vector<uint8_t>(map, map + size_t(w) * h)};
  f->view = {view[0], view[1], view[2], view[3], view[4]};
  f->camera = read_camera(camera);
  auto* p = new Program{f, std::make_shared<Matcher>()};
  return p;
}
EXPORT Program* lm_clone(const Program* p) { return new Program(*p); }
EXPORT void lm_free(Program* p) { delete p; }
EXPORT void lm_reset(Program* p) { *p = Program{p->fixed, p->matcher}; }
EXPORT void lm_push(Program* p, double de, double dn) { p->belief.push(de, dn); }
/** photo: 640 x 480 grey pixels, or 0 when photos are off. out: e, n, spread, p (-1: none), answer, search, weight. */
EXPORT void lm_step(Program* p, const uint8_t* photo, const double* quat, double height, double log_e, double log_n, double* out) {
  p->step(photo, quat, height, log_e, log_n, out);
}

// For the tests: the parts on their own.
EXPORT void lm_flatten(Program* p, const uint8_t* photo, const double* quat, double height, float* flat, float* mask) {
  Image m, f = flatten(photo, p->fixed->camera, quat, height, p->fixed->view, SIZE, m);
  std::copy(f.v.begin(), f.v.end(), flat);
  std::copy(m.v.begin(), m.v.end(), mask);
}
EXPORT void lm_scores(Program* p, const uint8_t* photo, const double* quat, double height, int x, int y, int half, float* out) {
  Image s = p->matcher->slide(prepare(photo, p->fixed->camera, quat, height, p->fixed->view), p->fixed->map, x, y, half);
  std::copy(s.v.begin(), s.v.end(), out);
}
EXPORT float lm_net(Program* p, const float* x) { return p->fixed->net(x); }
EXPORT void lm_fft(int n, float* re, float* im, int back) {
  Complex2 a(n);
  std::copy_n(re, n * n, a.re.begin()), std::copy_n(im, n * n, a.im.begin());
  Fft2 f(n);
  back ? f.inverse(a, n) : f.forward(a, n);
  std::copy_n(a.re.begin(), n * n, re), std::copy_n(a.im.begin(), n * n, im);
}
