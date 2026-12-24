cmake_minimum_required(VERSION 3.22.1)
project(gillspeak_native LANGUAGES C CXX)

add_library(needle STATIC IMPORTED)
set_target_properties(needle PROPERTIES IMPORTED_LOCATION "${CMAKE_CURRENT_SOURCE_DIR}/../../../libs/whistle/libneedle.a")
add_library(gillspeak_whistle SHARED whistle_jni.cpp)
target_compile_features(gillspeak_whistle PRIVATE cxx_std_17)
target_include_directories(gillspeak_whistle PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/../../../libs/whistle")
target_link_libraries(gillspeak_whistle PRIVATE needle)
target_link_options(gillspeak_whistle PRIVATE "-Wl,-z,max-page-size=16384" "-Wl,--exclude-libs,ALL")

# llama.cpp for S1-mini, CPU only. The source is fetched and checksummed by build.gradle.kts.
# Debug APKs build native code with no optimisation, which makes the model many times slower: a dictation clean-up
# that takes half a second never seems to finish. So the native code here is always optimised, in debug builds too.
set(CMAKE_C_FLAGS_DEBUG "-O3")
set(CMAKE_CXX_FLAGS_DEBUG "-O3")
set(BUILD_SHARED_LIBS OFF CACHE BOOL "" FORCE)
set(LLAMA_BUILD_COMMON OFF CACHE BOOL "" FORCE)
set(LLAMA_BUILD_TESTS OFF CACHE BOOL "" FORCE)
set(LLAMA_BUILD_TOOLS OFF CACHE BOOL "" FORCE)
set(LLAMA_BUILD_EXAMPLES OFF CACHE BOOL "" FORCE)
set(LLAMA_BUILD_SERVER OFF CACHE BOOL "" FORCE)
set(LLAMA_BUILD_APP OFF CACHE BOOL "" FORCE)
set(LLAMA_OPENSSL OFF CACHE BOOL "" FORCE)
set(GGML_OPENMP OFF CACHE BOOL "" FORCE)
set(GGML_NATIVE OFF CACHE BOOL "" FORCE)
# Dot-product and half-float instructions: every arm64 phone core since the Cortex-A55 (2017) has them.
set(GGML_CPU_ARM_ARCH "armv8.2-a+dotprod+fp16" CACHE STRING "" FORCE)
add_subdirectory("${CMAKE_CURRENT_SOURCE_DIR}/../../../libs/llama.cpp" llama EXCLUDE_FROM_ALL)

add_library(gillspeak_s1mini SHARED s1mini_jni.cpp)
target_compile_features(gillspeak_s1mini PRIVATE cxx_std_17)
target_link_libraries(gillspeak_s1mini PRIVATE llama log)
target_link_options(gillspeak_s1mini PRIVATE "-Wl,-z,max-page-size=16384" "-Wl,--exclude-libs,ALL")
