// Small shared types. A picture is a row-by-row block of floats.
#pragma once
#include <cstdint>
#include <vector>

struct Image {
  int w = 0, h = 0;
  std::vector<float> v;
  Image() = default;
  Image(int w, int h, float fill = 0) : w(w), h(h), v(size_t(w) * h, fill) {}
  float* row(int y) { return v.data() + size_t(y) * w; }
  const float* row(int y) const { return v.data() + size_t(y) * w; }
};

struct Bytes {  // a grey picture as it comes out of a JPEG; 0 to 255
  int w = 0, h = 0;
  std::vector<uint8_t> v;
};

/** Where the map sits: the takeoff point in map pixels, meters per pixel, and which way the log's x axis points. */
struct View {
  double x0, y0, sx, sy, heading;
};

/** Gaussian blur. Outside the picture counts as zero. */
Image blur(const Image& in, double sigma);
/** Keep rocks and ripples, drop slow changes in brightness. */
Image highpass(const Image& in, const Image& mask);
