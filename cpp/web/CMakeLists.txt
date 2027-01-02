# The engine for the website, compiled to WebAssembly. Each target becomes a .wasm file
# and a .js file that loads it. tools/build_web.py runs this with Emscripten.

# The generated files are in the folder above, as are the settings they need.
set_source_files_properties(${CMAKE_BINARY_DIR}/openings.cpp PROPERTIES GENERATED TRUE)

set(SITE_ENGINE ${CMAKE_SOURCE_DIR}/../web/engine)  # where the site expects the results

function(add_web_module name)
  add_executable(${name} ${ARGN})
  target_compile_options(${name} PRIVATE -Wall -Wextra -Wshadow -O3 -flto -fwasm-exceptions)
  set_target_properties(${name} PROPERTIES RUNTIME_OUTPUT_DIRECTORY ${SITE_ENGINE})
  target_link_options(${name} PRIVATE -O3 -flto -fwasm-exceptions
    --no-entry
    -sEXPORT_ES6                        # "import start from './engine.js'"
    -sENVIRONMENT=web,worker,node       # Node runs the tests
    -sFILESYSTEM=0
    -sEXPORTED_RUNTIME_METHODS=ccall
    # What the page may pass in. It doesn't pass noExitRuntime, but without it on this list
    # the engine would end, along with its threads, after its first message.
    -sINCOMING_MODULE_JS_API=print,printErr,wasmMemory,noExitRuntime
  )
endfunction()

add_web_module(rules rules.cpp ${RULES_SOURCES})

# The search calls itself up to MAX_PLY times, which doesn't fit on the usual 64 KB stack.
# The page provides the memory, because how much is needed depends on the settings.
set(ENGINE_OPTIONS -sSTACK_SIZE=1MB -sIMPORTED_MEMORY -sMAXIMUM_MEMORY=512MB)

# For pages that are cut off from other websites ("cross-origin isolated"). Browsers only
# create threads between messages, so the page says how many it wants and gets them all at
# the start. Asking for one more later is an error, where waiting for it could take forever.
add_web_module(engine-threads engine.cpp ${ENGINE_SOURCES})
target_compile_options(engine-threads PRIVATE -pthread)
target_link_options(engine-threads PRIVATE ${ENGINE_OPTIONS} -pthread
  -sPTHREAD_POOL_SIZE=Module.poolSize -sPTHREAD_POOL_SIZE_STRICT=2)

# For everywhere else.
add_web_module(engine-single engine.cpp ${ENGINE_SOURCES})
target_link_options(engine-single PRIVATE ${ENGINE_OPTIONS})
