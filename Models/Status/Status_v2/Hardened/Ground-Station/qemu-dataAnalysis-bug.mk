# Application build configuration with the dataAnalysis bug: make CONFIG=qemu-dataAnalysis-bug.mk qemu
include qemu.mk
export DATA_ANALYSIS_BUG := 1
