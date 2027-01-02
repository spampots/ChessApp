cmake_minimum_required(VERSION 3.16)
project(ChessEngine CXX)

if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
  set(CMAKE_BUILD_TYPE Release CACHE STRING "Build type" FORCE)
endif()

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

# Build the opening book into the program, so the engine stays a single file.
# Changing openings.txt makes the next build pick it up.
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS openings.txt)
file(READ openings.txt OPENINGS)
configure_file(src/openings.cpp.in openings.cpp @ONLY)

set(RULES_SOURCES
  ${CMAKE_CURRENT_SOURCE_DIR}/src/bitboard.cpp
  ${CMAKE_CURRENT_SOURCE_DIR}/src/movegen.cpp
  ${CMAKE_CURRENT_SOURCE_DIR}/src/position.cpp
)
set(ENGINE_SOURCES
  ${RULES_SOURCES}
  ${CMAKE_CURRENT_BINARY_DIR}/openings.cpp
  ${CMAKE_CURRENT_SOURCE_DIR}/src/book.cpp
  ${CMAKE_CURRENT_SOURCE_DIR}/src/endgame.cpp
  ${CMAKE_CURRENT_SOURCE_DIR}/src/level.cpp
  ${CMAKE_CURRENT_SOURCE_DIR}/src/parallel_search.cpp
  ${CMAKE_CURRENT_SOURCE_DIR}/src/search.cpp
  ${CMAKE_CURRENT_SOURCE_DIR}/src/uci.cpp
)
include_directories(src)

if(EMSCRIPTEN)  # for the website: see tools/build_web.py
  add_subdirectory(web)
  return()
endif()

find_package(Threads REQUIRED)
add_executable(chess-engine src/main.cpp ${ENGINE_SOURCES})
target_link_libraries(chess-engine PRIVATE Threads::Threads)

if(MSVC)
  target_compile_options(chess-engine PRIVATE /W4)
else()
  target_compile_options(chess-engine PRIVATE -Wall -Wextra -Wshadow)
  # x86-64-v2 (any x86 server since about 2009) gives hardware popcount. Not
  # -march=native, because the machine that builds it may not be the one that runs it.
  if(CMAKE_SYSTEM_PROCESSOR MATCHES "^(x86_64|AMD64|amd64)$")
    target_compile_options(chess-engine PRIVATE -march=x86-64-v2)
  endif()
endif()

# Without this, the Windows build needs the MinGW DLLs on PATH to start.
if(MINGW)
  target_link_options(chess-engine PRIVATE -static)
endif()
