#
# Copyright (c) 2026 ZettaScale Technology
#
# This program and the accompanying materials are made available under the
# terms of the Eclipse Public License 2.0 which is available at
# http://www.eclipse.org/legal/epl-2.0, or the Apache License, Version 2.0
# which is available at https://www.apache.org/licenses/LICENSE-2.0.
#
# SPDX-License-Identifier: EPL-2.0 OR Apache-2.0
#
# Contributors:
#   ZettaScale Zenoh Team, <zenoh@zettascale.tech>
#

if(CONFIG_ZENOH_PICO)
  get_filename_component(ZENOH_PICO_DIR "${CMAKE_CURRENT_LIST_DIR}" REALPATH)
  get_filename_component(ZENOH_PICO_DIR "${ZENOH_PICO_DIR}/.." ABSOLUTE)

  file(GLOB_RECURSE ZENOH_PICO_SRCS
    "${ZENOH_PICO_DIR}/src/api/*.c"
    "${ZENOH_PICO_DIR}/src/collections/*.c"
    "${ZENOH_PICO_DIR}/src/net/*.c"
    "${ZENOH_PICO_DIR}/src/protocol/*.c"
    "${ZENOH_PICO_DIR}/src/runtime/*.c"
    "${ZENOH_PICO_DIR}/src/session/*.c"
    "${ZENOH_PICO_DIR}/src/transport/*.c"
    "${ZENOH_PICO_DIR}/src/utils/*.c"
    "${ZENOH_PICO_DIR}/src/system/common/*.c"
    "${ZENOH_PICO_DIR}/src/link/config/*.c"
    "${ZENOH_PICO_DIR}/src/link/multicast/*.c"
    "${ZENOH_PICO_DIR}/src/link/unicast/*.c"
    "${ZENOH_PICO_DIR}/src/link/transport/common/*.c")
  list(APPEND ZENOH_PICO_SRCS
    "${ZENOH_PICO_DIR}/src/link/link.c"
    "${ZENOH_PICO_DIR}/src/link/endpoint.c"
    "${ZENOH_PICO_DIR}/src/link/transport/tcp/address.c"
    "${ZENOH_PICO_DIR}/src/link/transport/udp/address.c"
    "${ZENOH_PICO_DIR}/src/link/transport/upper/serial_protocol.c"
    "${ZENOH_PICO_DIR}/src/link/transport/upper/tls_stream.c")

  # The platform profile provides the remaining sources and the platform definition.
  set(PROJECT_SOURCE_DIR "${ZENOH_PICO_DIR}")
  set(ZP_UDP_MULTICAST_ENABLED ${CONFIG_ZENOH_PICO_LINK_UDP_MULTICAST})
  include("${ZENOH_PICO_DIR}/cmake/platforms/nuttx.cmake")
  list(APPEND ZENOH_PICO_SRCS ${ZP_PLATFORM_SOURCE_FILES})

  # The feature macros come from include/zenoh_generic_config.h, so only the CMake directives have to be removed.
  file(READ "${ZENOH_PICO_DIR}/include/zenoh-pico/config.h.in" ZENOH_PICO_CONFIG)
  string(REGEX REPLACE "#cmakedefine[^\n]*\n" "" ZENOH_PICO_CONFIG "${ZENOH_PICO_CONFIG}")
  file(GENERATE OUTPUT "${CMAKE_CURRENT_BINARY_DIR}/include/zenoh-pico/config.h" CONTENT "${ZENOH_PICO_CONFIG}")

  set(ZENOH_PICO_INCDIR
    "${CMAKE_CURRENT_LIST_DIR}/include"
    "${CMAKE_CURRENT_BINARY_DIR}/include"
    "${ZENOH_PICO_DIR}/include")
  set(ZENOH_PICO_DEFS ${ZP_PLATFORM_COMPILE_DEFINITIONS} ZENOH_GENERIC $<$<COMPILE_LANGUAGE:C>:ZENOH_C_STANDARD=11>)

  nuttx_add_library(zenohpico STATIC)
  target_sources(zenohpico PRIVATE ${ZENOH_PICO_SRCS})
  target_include_directories(zenohpico PUBLIC ${ZENOH_PICO_INCDIR})
  target_compile_definitions(zenohpico PUBLIC ${ZENOH_PICO_DEFS} PRIVATE ZENOH_COMPILER_GCC)
  if(CONFIG_ZENOH_PICO_DEBUG GREATER 0)
    target_compile_definitions(zenohpico PRIVATE ZENOH_DEBUG=${CONFIG_ZENOH_PICO_DEBUG})
  endif()

  # Every application that uses Zenoh-Pico needs these flags.
  set_property(TARGET nuttx APPEND PROPERTY NUTTX_INCLUDE_DIRECTORIES ${ZENOH_PICO_INCDIR})

  if(CONFIG_ZENOH_PICO_EXAMPLES)
    set(ZENOH_PICO_EXAMPLES z_info)
    if(CONFIG_ZENOH_PICO_PUBLICATION)
      list(APPEND ZENOH_PICO_EXAMPLES z_pub z_put)
    endif()
    if(CONFIG_ZENOH_PICO_SUBSCRIPTION)
      list(APPEND ZENOH_PICO_EXAMPLES z_sub)
    endif()
    if(CONFIG_ZENOH_PICO_QUERY)
      list(APPEND ZENOH_PICO_EXAMPLES z_get)
    endif()
    if(CONFIG_ZENOH_PICO_QUERYABLE)
      list(APPEND ZENOH_PICO_EXAMPLES z_queryable)
    endif()
    foreach(example IN LISTS ZENOH_PICO_EXAMPLES)
      nuttx_add_application(
        NAME ${example}
        SRCS "${ZENOH_PICO_DIR}/examples/unix/c11/${example}.c"
        PRIORITY ${CONFIG_ZENOH_PICO_EXAMPLES_PRIORITY}
        STACKSIZE ${CONFIG_ZENOH_PICO_EXAMPLES_STACKSIZE}
        INCLUDE_DIRECTORIES ${ZENOH_PICO_INCDIR}
        DEFINITIONS ${ZENOH_PICO_DEFS}
        DEPENDS zenohpico)
    endforeach()
  endif()
endif()
