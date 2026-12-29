cmake_minimum_required(VERSION 3.20)
project(ChronoBenchCpp VERSION 1.0.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

option(CHRONOBENCH_BUILD_TESTS "Build C++ unit tests" ON)
option(CHRONOBENCH_FETCH_GTEST "Fetch GoogleTest via FetchContent" OFF)

add_library(chronobench_cpp STATIC
    src/cron.cpp
)
target_include_directories(chronobench_cpp PUBLIC include)
if(MSVC)
    target_compile_options(chronobench_cpp PRIVATE /W4 /O2)
else()
    target_compile_options(chronobench_cpp PRIVATE -Wall -Wextra -Wpedantic -O3)
endif()

find_package(Threads REQUIRED)
target_link_libraries(chronobench_cpp PUBLIC Threads::Threads)

add_executable(chronobench_cli src/cli.cpp)
target_link_libraries(chronobench_cli PRIVATE chronobench_cpp)

add_executable(chronobench_bench src/bench_cli.cpp)
target_link_libraries(chronobench_bench PRIVATE chronobench_cpp)

if(CHRONOBENCH_BUILD_TESTS)
    enable_testing()
    if(CHRONOBENCH_FETCH_GTEST)
        include(FetchContent)
        FetchContent_Declare(
            googletest
            URL https://github.com/google/googletest/archive/refs/tags/v1.14.0.zip
        )
        set(gtest_force_shared_crt ON CACHE BOOL "" FORCE)
        FetchContent_MakeAvailable(googletest)
        add_executable(chronobench_tests tests/test_cron.cpp)
        target_compile_definitions(chronobench_tests PRIVATE CHRONOBENCH_USE_GTEST=1)
        target_link_libraries(chronobench_tests PRIVATE chronobench_cpp GTest::gtest_main)
    else()
        find_package(GTest QUIET)
        add_executable(chronobench_tests tests/test_cron.cpp)
        if(GTest_FOUND)
            target_compile_definitions(chronobench_tests PRIVATE CHRONOBENCH_USE_GTEST=1)
            target_link_libraries(chronobench_tests PRIVATE chronobench_cpp GTest::gtest_main)
        else()
            target_link_libraries(chronobench_tests PRIVATE chronobench_cpp)
        endif()
    endif()
    add_test(NAME chronobench_unit_tests COMMAND chronobench_tests)
endif()
