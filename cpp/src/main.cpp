// chess-engine               speak UCI on standard input and output
// chess-engine bench [N] [T] search six positions to depth N on T threads and report speed
#include <cstdlib>
#include <string>

#include "bitboard.h"
#include "uci.h"

int main(int argc, char** argv) {
    initBitboards();
    if (argc > 1 && std::string(argv[1]) == "bench") {
        runBench(argc > 2 ? std::atoi(argv[2]) : 5, argc > 3 ? std::atoi(argv[3]) : 1);
        return 0;
    }
    Uci().run();
    return 0;
}
