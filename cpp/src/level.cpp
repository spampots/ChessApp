#include "level.h"

#include <cmath>

Move chooseCarelessly(const std::vector<SearchInfo>& lines, int carelessness, std::mt19937& random) {
    if (lines[0].score >= MATE_THRESHOLD) return lines[0].pv[0];  // or it might put off a mate forever
    std::vector<double> weights;
    for (const SearchInfo& line : lines)
        weights.push_back(std::exp(static_cast<double>(line.score - lines[0].score) / carelessness));
    std::discrete_distribution<std::size_t> pick(weights.begin(), weights.end());
    return lines[pick(random)].pv[0];
}
