#include "camera.h"

#include <algorithm>
#include <cmath>

static const int WIDTH = 640, HEIGHT = 480, FINE = 3;  // FINE: samples per map pixel in each direction
static const float WIDEST = 1.05f;                     // radians off axis; beyond this the lens model isn't trusted

Camera read_camera(const double* n) {
  Camera c;
  for (int i = 0; i < 3; i++) c.a[i] = n[3 + i], c.h[i] = n[6 + i], c.v[i] = n[9 + i], c.o[i] = n[12 + i], c.r[i] = n[15 + i];
  float size = std::sqrt(c.o[0] * c.o[0] + c.o[1] * c.o[1] + c.o[2] * c.o[2]);
  for (float& x : c.o) x /= size;
  return c;
}

static float dot(const float* a, const float* b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }

Image flatten(const uint8_t* photo, const Camera& cam, const double q[4], double height, const View& view, int size, Image& mask) {
  double len = std::sqrt(q[0] * q[0] + q[1] * q[1] + q[2] * q[2] + q[3] * q[3]);
  double w = q[0] / len, x = q[1] / len, y = q[2] / len, z = q[3] / len;
  const float R[3][3] = {{float(1 - 2 * (y * y + z * z)), float(2 * (x * y - w * z)), float(2 * (x * z + w * y))},
                         {float(2 * (x * y + w * z)), float(1 - 2 * (x * x + z * z)), float(2 * (y * z - w * x))},
                         {float(2 * (x * z - w * y)), float(2 * (y * z + w * x)), float(1 - 2 * (x * x + y * y))}};
  float c = std::cos(view.heading), s = std::sin(view.heading);
  Image out(size, size);
  mask = Image(size, size);
  std::vector<float> sum(size), count(size);
  for (int row = 0; row < size; row++) {
    std::fill(sum.begin(), sum.end(), 0.f);
    std::fill(count.begin(), count.end(), 0.f);
    for (int j = 0; j < FINE; j++) {
      float north = -((row * FINE + j + 0.5f) / FINE - size / 2.f) * float(view.sy);
      for (int i = 0; i < size * FINE; i++) {
        float east = ((i + 0.5f) / FINE - size / 2.f) * float(view.sx);
        // From the ground to the helicopter's own directions, then through the lens.
        float in_log[3] = {c * north + s * east, -s * north + c * east, float(height)}, d[3];
        for (int k = 0; k < 3; k++) d[k] = in_log[0] * R[0][k] + in_log[1] * R[1][k] + in_log[2] * R[2][k];
        float inv = 1 / std::sqrt(dot(d, d));
        for (float& t : d) t *= inv;
        float along = dot(d, cam.o), aside[3] = {d[0] - along * cam.o[0], d[1] - along * cam.o[1], d[2] - along * cam.o[2]};
        float wide = std::sqrt(dot(aside, aside)), angle = std::atan2(wide, along);
        if (!(angle < WIDEST)) continue;
        // In this lens the distance from the center grows with the angle itself, not its tangent.
        float a2 = angle * angle, stretch = angle * (1 + cam.r[0] + cam.r[1] * a2 + cam.r[2] * a2 * a2) / (wide + 1e-9f);
        float p[3] = {cam.o[0] + aside[0] * stretch, cam.o[1] + aside[1] * stretch, cam.o[2] + aside[2] * stretch};
        float depth = dot(p, cam.a), px = dot(p, cam.h) / depth, py = dot(p, cam.v) / depth;
        if (!(px > 2 && px < WIDTH - 3 && py > 2 && py < HEIGHT - 3)) continue;
        int x0 = int(px), y0 = int(py);
        float fx = px - x0, fy = py - y0;
        const uint8_t* at = photo + y0 * WIDTH + x0;
        sum[i / FINE] += (at[0] * (1 - fx) + at[1] * fx) * (1 - fy) + (at[WIDTH] * (1 - fx) + at[WIDTH + 1] * fx) * fy;
        count[i / FINE] += 1;
      }
    }
    for (int i = 0; i < size; i++)
      if (count[i] == FINE * FINE) out.row(row)[i] = sum[i] / (FINE * FINE) / (1 + 1e-6f), mask.row(row)[i] = 1;
  }
  return out;
}
