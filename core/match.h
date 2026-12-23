// Slide a flattened photo over the orbital map and score every place.
#pragma once
#include <map>
#include <memory>

#include "camera.h"
#include "fft.h"

const int SIZE = 144;  // map pixels, about 36 m
const int HEIGHTS = 3;

struct Prepared {  // one photo as pieces of map, at three heights, because the logged height is a bit off
  Image texture[HEIGHTS], mask[HEIGHTS];
};
Prepared prepare(const uint8_t* photo, const Camera&, const double quat[4], double height, const View&);

/** The map with slow brightness changes removed, worked out only where it's needed. */
Image map_piece(const Bytes& map, int x0, int y0, int x1, int y1);

struct Best {
  int height, row, col;
};

class Matcher {
 public:
  /** Agreement (at most 1) at every map pixel within half of (x, y): the best of the three heights. */
  Image slide(const Prepared&, const Bytes& map, int x, int y, int half, Best* best = nullptr);

 private:
  std::map<int, std::unique_ptr<Fft2>> ffts_;
};
