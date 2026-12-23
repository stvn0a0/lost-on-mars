// The helicopter's wide-angle lens, and turning its bent photo into a flat piece of map.
#pragma once
#include "image.h"

struct Camera {
  float a[3], h[3], v[3], o[3], r[3];  // axis, columns, rows, optical axis, how the lens bends
};
Camera read_camera(const double* numbers);  // 18 numbers: position, a, h, v, o, r

/** The ground under the helicopter seen from straight above, north up. mask is 1 where the photo shows it. */
Image flatten(const uint8_t* photo, const Camera&, const double quat[4], double height, const View&, int size, Image& mask);
