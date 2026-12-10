# This file will not be overwritten if HAMR codegen is rerun

ifeq ($(strip $(MICROKIT_SDK)),)
$(error MICROKIT_SDK must be specified)
endif

ifeq ($(strip $(MICROKIT_BOARD)),)
$(error MICROKIT_BOARD must be specified)
endif

cpuSw_dataManager_dataStorage_dataStorage_DIR := $(shell dirname $(shell pwd))

# @ivanv: need to have a step for putting in the initrd node into the DTB,
# 		  right now it is unfortunately hard-coded.

# @ivanv: check that the path of SDK_PATH/MICROKIT_BOARD exists
# @ivanv: Have a list of supported boards to check with, if it's not one of those
# have a helpful message that lists all the support boards.

# @ivanv: incremental builds don't work with LINUX_IMAGE_DIR changing

LIB_VMM_DIR ?= $(LIONSOS)/dep/libvmm
override LIB_VMM_DIR := $(abspath $(LIB_VMM_DIR))
ifeq ("$(wildcard $(LIB_VMM_DIR)/tools)","")
LIB_VMM_DIR := $(cpuSw_dataManager_dataStorage_dataStorage_DIR)/libvmm
ifeq ("$(wildcard $(LIB_VMM_DIR)/tools)","")
$(error Set VMM_DIR to point to a copy of https://github.com/au-ts/libvmm")
endif
endif

LIB_VMM_TOOLS_DIR := $(LIB_VMM_DIR)/tools
LIB_VMM_SRC_DIR := $(LIB_VMM_DIR)/src
export SDDF=$(LIB_VMM_DIR)/dep/sddf

ARCH := aarch64
SDDF_CUSTOM_LIBC := 1

LINUX_IMAGE_DIR := $(cpuSw_dataManager_dataStorage_dataStorage_DIR)/board/$(MICROKIT_BOARD)
LINUX := $(LINUX_IMAGE_DIR)/linux
DTS := $(LINUX_IMAGE_DIR)/linux.dts
GUEST_BUILD_DIR := $(TOP_BUILD_DIR)/storage_guest
DTB := $(GUEST_BUILD_DIR)/linux.dtb
INITRD := $(LINUX_IMAGE_DIR)/rootfs.cpio.gz
ROOTFS_PACKAGING_DIR := $(cpuSw_dataManager_dataStorage_dataStorage_DIR)/rootfs
STORAGE_VM_MALWARE ?= 0
ifneq ($(filter 0 1,$(STORAGE_VM_MALWARE)),$(STORAGE_VM_MALWARE))
$(error STORAGE_VM_MALWARE must be 0 or 1)
endif
LINUX_VER ?= 85000f3f42a882e4476e57003d53f2bbec8262b0-linux
INITRD_VER ?= 6dcd1debf64e6d69b178cd0f46b8c4ae7cebe2a5-rootfs.cpio.gz

# Toolchain flags
# FIXME: For optimisation we should consider providing the flag -mcpu.
# FIXME: We should also consider whether -mgeneral-regs-only should be
# used to avoid the use of the FPU and therefore seL4 does not have to
# context switch the FPU.
# Note we only need -Wno-unused-command-line-argument because in Nix
# passes an extra `--gcc-toolchain` flag which we do not need.
CFLAGS := \
	-mstrict-align \
	-ffreestanding \
	-g3 \
	-O3 \
	-Wno-unused-command-line-argument \
	-Wall -Wno-unused-function -Werror \
	-DMICROKIT_CONFIG_$(MICROKIT_CONFIG) \
	-DBOARD_$(MICROKIT_BOARD) \
	-I$(LIB_VMM_DIR)/include \
	-I$(MICROKIT_BOARD_DIR)/include \
	-I$(SDDF)/include \
	-I$(SDDF)/include/sddf/util \
	-I$(SDDF)/include/sddf/util/custom_libc \
	-I$(SDDF)/include/microkit \
	-MD \
	-MP \
	-target $(TARGET)

CHECK_FLAGS_BOARD_MD5:=.board_cflags-$(shell echo -- $(CFLAGS) $(MICROKIT_BOARD) $(MICROKIT_CONFIG) | shasum | sed 's/ *-//')

$(CHECK_FLAGS_BOARD_MD5):
	-rm -f .board_cflags-*
	touch $@

cpuSw_dataManager_dataStorage_dataStorage_INCLUDE = -I$(cpuSw_dataManager_dataStorage_dataStorage_DIR)/include

all: $(TOP_BUILD_DIR)/cpuSw_dataManager_dataStorage_dataStorage.a

$(LINUX):
	curl -L https://trustworthy.systems/Downloads/libvmm/images/${LINUX_VER}.tar.gz -o $@.tar.gz
	tar -xf $@.tar.gz -C $(LINUX_IMAGE_DIR)
	cp $(LINUX_IMAGE_DIR)/$(LINUX_VER)/linux $@

$(INITRD):
	curl -L https://trustworthy.systems/Downloads/libvmm/images/${INITRD_VER}.tar.gz -o $@.tar.gz
	tar xf $@.tar.gz -C $(LINUX_IMAGE_DIR)
	cp $(LINUX_IMAGE_DIR)/$(INITRD_VER)/rootfs.cpio.gz $@

$(GUEST_BUILD_DIR):
	mkdir -p $@

.PHONY: force_storage_rootfs
force_storage_rootfs:

$(GUEST_BUILD_DIR)/rootfs.cpio.gz: ${INITRD} force_storage_rootfs | $(GUEST_BUILD_DIR)
	rm -rf $(GUEST_BUILD_DIR)/rootfs_staging
	mkdir -p $(GUEST_BUILD_DIR)/rootfs_staging
	cp -R $(LINUX_IMAGE_DIR)/rootfs/. $(GUEST_BUILD_DIR)/rootfs_staging/
	@if [ "$(STORAGE_VM_MALWARE)" = "1" ]; then \
		cp -a $(LINUX_IMAGE_DIR)/rootfs_malware/. $(GUEST_BUILD_DIR)/rootfs_staging/; \
	fi
	(gunzip -dc $<; cd $(GUEST_BUILD_DIR)/rootfs_staging && find . | cpio --quiet -o -H newc) | gzip > $@

$(DTB): $(DTS) $(LINUX_IMAGE_DIR)/overlay.dts | $(GUEST_BUILD_DIR)
ifeq ("", "$(shell which $(DTC))")
	$(error "Could not find dependency: Device Tree Compiler (dtc)")
endif
	$(LIB_VMM_TOOLS_DIR)/dtscat $(DTS) $(LINUX_IMAGE_DIR)/overlay.dts > $(GUEST_BUILD_DIR)/linux.dts
	# @ivanv: Shouldn't supress warnings
	$(DTC) -q -I dts -O dtb $(GUEST_BUILD_DIR)/linux.dts > $@

$(GUEST_BUILD_DIR)/package_guest_images.o: $(LIB_VMM_TOOLS_DIR)/package_guest_images.S $(LINUX) $(GUEST_BUILD_DIR)/rootfs.cpio.gz $(DTB)
	$(CC) -c -g3 -x assembler-with-cpp \
		-DGUEST_KERNEL_IMAGE_PATH=\"$(LINUX)\" \
		-DGUEST_DTB_IMAGE_PATH=\"$(DTB)\" \
		-DGUEST_INITRD_IMAGE_PATH=\"$(GUEST_BUILD_DIR)/rootfs.cpio.gz\" \
		-target $(TARGET) \
		$< \
		-o $@

# NOTE: the type libraries will be linked in via the top level makefile so here
# we just need to include $(TOP_TYPES_INCLUDE)
$(TOP_BUILD_DIR)/%.o: $(cpuSw_dataManager_dataStorage_dataStorage_DIR)/src/%.c $(TOP_BUILD_DIR)/Makefile
	$(CC) -c $(CFLAGS) $< -o $@ $(TOP_TYPES_INCLUDE) $(cpuSw_dataManager_dataStorage_dataStorage_INCLUDE)

-include vmm.d
include $(LIB_VMM_DIR)/vmm.mk
include $(SDDF)/util/util.mk
vpath %.c $(LIB_VMM_DIR)

$(TOP_BUILD_DIR)/cpuSw_dataManager_dataStorage_dataStorage.a: libvmm.a libsddf_util_debug.a $(TOP_BUILD_DIR)/cpuSw_dataManager_dataStorage_dataStorage.o $(TOP_BUILD_DIR)/cpuSw_dataManager_dataStorage_dataStorage_user.o $(GUEST_BUILD_DIR)/package_guest_images.o Makefile
	mkdir -p libsddf_util; cd libsddf_util; $(AR) -x ../libsddf_util_debug.a
	$(AR) r libvmm.a libsddf_util/*.o $(TOP_BUILD_DIR)/cpuSw_dataManager_dataStorage_dataStorage.o $(TOP_BUILD_DIR)/cpuSw_dataManager_dataStorage_dataStorage_user.o $(GUEST_BUILD_DIR)/package_guest_images.o
	cp libvmm.a $@
