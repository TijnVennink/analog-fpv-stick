# Run through ../build.py
cmake_minimum_required(VERSION 3.22)
project(analog_adapter C CXX)
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

if(WIN32)
  add_compile_definitions(NOMINMAX WIN32_LEAN_AND_MEAN _FILE_OFFSET_BITS=64)
  add_compile_definitions(SIGPIPE=SIGTERM)  # kp_live: Windows has no SIGPIPE
endif()

if(NOT CMAKE_SYSTEM_NAME STREQUAL "Linux")  # for devourer's <libusb-1.0/libusb.h> (Homebrew, MSYS2)
  find_package(PkgConfig REQUIRED)
  pkg_get_variable(LIBUSB_INCLUDE libusb-1.0 includedir)
  include_directories(SYSTEM ${LIBUSB_INCLUDE})
endif()

add_subdirectory(../fpvDROID/native fpvdroid EXCLUDE_FROM_ALL)

add_executable(usb3 usb3.cpp)
target_link_libraries(usb3 PRIVATE wsdrcore)

set_target_properties(kp_live kp_sim kp_gen usb3 PROPERTIES RUNTIME_OUTPUT_DIRECTORY ${CMAKE_BINARY_DIR}/bin)
