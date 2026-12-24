// Keep a grid of "how far has the log drifted?" and update it with every photo.
#pragma once
#include "image.h"

double new_ground(double moved_m, double radius_m);
double vote_weight(double new_share);

class GridFilter {
 public:
  GridFilter();
  void move();
  /** Multiply in one photo's scores. (ce, cn) is the window's center, in meters of drift. */
  void vote(const Image& scores, double ce, double cn, double weight, double sx, double sy);
  void push(double de, double dn);
  void widen(double half_m);
  void mean(double& e, double& n) const;
  double spread() const;

 private:
  static const int K = 400, SIDE = 2 * K + 1;
  static constexpr double CELL = 0.5;
  Image p_;
  void settle();
};
