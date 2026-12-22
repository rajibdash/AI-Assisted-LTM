cmake_minimum_required(VERSION 3.15)
project(ltm_native_tests LANGUAGES CXX)

# This CMake project builds and runs the *native* C++ test for the
# handover scorer logic, independent of Python. It intentionally does not
# build the pybind11 extension module; that is handled by `setup.py` /
# `pip install -e .` from the repository root so a full C++ toolchain plus
# CMake is only required when working on the native code itself.
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

add_library(ltm_native_core STATIC
    src/mobility_score.cpp
    src/trajectory.cpp
)
target_include_directories(ltm_native_core PUBLIC include)

enable_testing()

add_executable(ltm_native_tests tests/test_mobility_score.cpp)
target_link_libraries(ltm_native_tests PRIVATE ltm_native_core)

add_test(NAME ltm_native_tests COMMAND ltm_native_tests)

add_executable(ltm_native_trajectory_tests tests/test_trajectory.cpp)
target_link_libraries(ltm_native_trajectory_tests PRIVATE ltm_native_core)

add_test(NAME ltm_native_trajectory_tests COMMAND ltm_native_trajectory_tests)

# Optional: also compile the pybind11 module, so CMake covers every source
# file. `pip install -e .` remains the way to install it for Python.
option(LTM_BUILD_PYTHON_MODULE "Build the ltm_native Python module" OFF)
if(LTM_BUILD_PYTHON_MODULE)
    set(PYBIND11_FINDPYTHON ON)
    find_package(pybind11 2.11 CONFIG REQUIRED)
    set_target_properties(ltm_native_core PROPERTIES POSITION_INDEPENDENT_CODE ON)
    pybind11_add_module(ltm_native src/bindings.cpp)
    target_link_libraries(ltm_native PRIVATE ltm_native_core)
endif()
