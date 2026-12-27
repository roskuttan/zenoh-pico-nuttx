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

include $(APPDIR)/Make.defs

ZENOH_PICO_DIR := $(realpath $(CURDIR)/..)

ZENOH_PICO_SRCS := $(foreach dir,api collections net protocol protocol/codec protocol/definitions runtime session \
                     transport transport/common transport/multicast transport/raweth transport/unicast utils \
                     system/common link/config link/multicast link/unicast link/transport/common, \
                     $(wildcard $(ZENOH_PICO_DIR)/src/$(dir)/*.c))
ZENOH_PICO_SRCS += $(addprefix $(ZENOH_PICO_DIR)/src/, \
                     link/link.c link/endpoint.c \
                     link/transport/tcp/address.c link/transport/udp/address.c \
                     link/transport/upper/serial_protocol.c link/transport/upper/tls_stream.c)

# Keep in sync with cmake/platforms/nuttx.cmake
ZENOH_PICO_SRCS += $(addprefix $(ZENOH_PICO_DIR)/src/, \
                     system/unix/system.c system/unix/network.c system/nuttx/random.c \
                     link/transport/tcp/tcp_posix.c link/transport/udp/udp_posix.c \
                     link/transport/serial/tty_posix.c)
ifneq ($(CONFIG_ZENOH_PICO_LINK_UDP_MULTICAST),)
ZENOH_PICO_SRCS += $(ZENOH_PICO_DIR)/src/link/transport/udp/udp_multicast_posix.c
endif

# Zenoh-Pico has several source files with the same name, but NuttX puts all objects into one archive, where names must
# be unique. Each source file is therefore compiled through a generated file named after its path. This also keeps
# the objects out of the source tree.

zenoh_pico_flat = build/$(subst /,_,$(patsubst $(ZENOH_PICO_DIR)/%,%,$(1)))

CSRCS = $(foreach src,$(ZENOH_PICO_SRCS),$(call zenoh_pico_flat,$(src)))

CFLAGS += ${DEFINE_PREFIX}ZENOH_COMPILER_GCC
ifneq ($(CONFIG_ZENOH_PICO_DEBUG),0)
CFLAGS += ${DEFINE_PREFIX}ZENOH_DEBUG=$(CONFIG_ZENOH_PICO_DEBUG)
endif

ifneq ($(CONFIG_ZENOH_PICO_EXAMPLES),)
MODULE = $(CONFIG_ZENOH_PICO)
PRIORITY = $(CONFIG_ZENOH_PICO_EXAMPLES_PRIORITY)
STACKSIZE = $(CONFIG_ZENOH_PICO_EXAMPLES_STACKSIZE)

ZENOH_PICO_EXAMPLES-y += z_info
ZENOH_PICO_EXAMPLES-$(CONFIG_ZENOH_PICO_PUBLICATION) += z_pub z_put
ZENOH_PICO_EXAMPLES-$(CONFIG_ZENOH_PICO_SUBSCRIPTION) += z_sub
ZENOH_PICO_EXAMPLES-$(CONFIG_ZENOH_PICO_QUERY) += z_get
ZENOH_PICO_EXAMPLES-$(CONFIG_ZENOH_PICO_QUERYABLE) += z_queryable

PROGNAME = $(ZENOH_PICO_EXAMPLES-y)
ZENOH_PICO_EXAMPLES_SRCS = $(ZENOH_PICO_EXAMPLES-y:%=$(ZENOH_PICO_DIR)/examples/unix/c11/%.c)
MAINSRC = $(foreach src,$(ZENOH_PICO_EXAMPLES_SRCS),$(call zenoh_pico_flat,$(src)))
endif

define ZENOH_PICO_FLAT_RULE
$(call zenoh_pico_flat,$(1)): $(1)
	$$(Q) mkdir -p build
	$$(Q) echo '#include "$(1)"' > $$@
endef
$(foreach src,$(ZENOH_PICO_SRCS) $(ZENOH_PICO_EXAMPLES_SRCS),$(eval $(call ZENOH_PICO_FLAT_RULE,$(src))))

# The feature macros come from include/zenoh_generic_config.h, so only the CMake directives have to be removed.

build/include/zenoh-pico/config.h: $(ZENOH_PICO_DIR)/include/zenoh-pico/config.h.in
	$(Q) mkdir -p $(dir $@)
	$(Q) sed -e '/^#cmakedefine/d' $< > $@

context:: build/include/zenoh-pico/config.h $(CSRCS) $(MAINSRC)

distclean::
	$(Q) rm -rf build

include $(APPDIR)/Application.mk

$(COBJS) $(MAINCOBJ): | build/include/zenoh-pico/config.h
