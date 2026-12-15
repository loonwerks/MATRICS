# Application build configuration with malware on dataAnalysis: make CONFIG=qemu-dataAnalysis-change.mk qemu
include qemu.mk
export DATA_ANALYSIS_BUG := 1
