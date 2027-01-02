// The engine as the website uses it. A web page can't write to a program's standard
// input, so it calls send() for each UCI command instead. The answers go to standard
// output as usual, which Emscripten hands to the page line by line.
#include <emscripten.h>

#include <memory>

#include "bitboard.h"
#include "uci.h"

namespace {
std::unique_ptr<Uci> engine;
}

extern "C" {

// Call this once, before send().
EMSCRIPTEN_KEEPALIVE void start(int hashMb) {
    initBitboards();
    engine = std::make_unique<Uci>(hashMb);
}

EMSCRIPTEN_KEEPALIVE void send(const char* command) { engine->handle(command); }

}
