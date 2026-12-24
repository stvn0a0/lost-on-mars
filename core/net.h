// The small network that looks at a photo and a piece of map and says whether they show the same place.
#pragma once
#include <vector>

#include "match.h"

class MatchNet {
 public:
  static const int SIDE = 64;
  /** Numbers in the order pack.py writes them. False when the count is wrong. */
  bool read(const float* numbers, int count);
  /** x: photo, map and mask, each 64 x 64. Returns the chance that they match. */
  float operator()(const float* x) const;

 private:
  struct Layer {
    int in, out, size;
    std::vector<float> weight, gain, shift, mean, var;
  };
  std::vector<Layer> layers_;
  std::vector<float> last_, bias_;
};

/** The network's three pictures: both at 0.5 m per pixel, each scaled to the same strength of texture. */
std::vector<float> net_input(const Image& texture, const Image& mask, const Image& ground);
