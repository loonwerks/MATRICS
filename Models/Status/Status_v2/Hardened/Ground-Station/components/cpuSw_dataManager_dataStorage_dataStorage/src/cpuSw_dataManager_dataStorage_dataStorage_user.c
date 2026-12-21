#include <cpuSw_dataManager_dataStorage_dataStorage.h>
#include <cpuSw_dataManager_dataStorage_dataStorage_user.h>
#include <libvmm/guest.h>
#include <libvmm/guest_ram.h>
#include <libvmm/virq.h>
#include <libvmm/util/util.h>
#include <libvmm/arch/aarch64/linux.h>
#include <libvmm/arch/aarch64/fault.h>
#include <stdio.h>
#include <sddf/util/printf.h>
#include <string.h>

// This file will not be overwritten if HAMR codegen is rerun

// Data for the guest's kernel image.
extern char _guest_kernel_image[];
extern char _guest_kernel_image_end[];

// Data for the device tree to be passed to the kernel.
extern char _guest_dtb_image[];
extern char _guest_dtb_image_end[];

// Data for the initial RAM disk to be passed to the kernel.
extern char _guest_initrd_image[];
extern char _guest_initrd_image_end[];

// Microkit will set this variable to the start of the guest RAM memory region.
uintptr_t GroundStation_Impl_Instance_cpuSw_dataManager_dataStorage_dataStorage_VM_Guest_RAM_vaddr;

// Microkit will set this variable to the start of the Log memory buffer
uintptr_t GroundStation_Impl_Instance_cpuSw_dataManager_dataStorage_dataStorage_VM_Guest_Log_Buffer_vaddr;

static bool is_passthrough_irq_ch(microkit_channel ch);

static Common_AnalysisRequest_Impl last_request;

static bool parse_log_name(const char *name, Common_LogFileMetadata_Impl *meta);
static bool zeroize_cmd;

void cpuSw_dataManager_dataStorage_dataStorage_initialize(void) {
     zeroize_cmd = false;

     // Initialise the VMM, the VCPU(s), and start the guest
     LOG_VMM("starting \"%s\"\n", microkit_name);

     // Declare the guest's RAM layout before anything else. guest_init brings up
     // the architectural subsystems everything below depends on, in particular the
     // virtual GIC, and registers the RAM regions that guest physical addresses are
     // resolved against.
     arch_guest_init_t guest_args = {
     .pci_init.mmio_aperature_size = 0, // no virtual PCI bus
     .num_vcpus = 1,
     .num_guest_ram_regions = 1,
     .guest_ram_regions = { (struct guest_ram_region) {
          .gpa_start = GUEST_RAM_START_VADDR,
          .size = GUEST_RAM_SIZE,
          .vmm_vaddr = (void *) GroundStation_Impl_Instance_cpuSw_dataManager_dataStorage_dataStorage_VM_Guest_RAM_vaddr } }
     };

     bool success = guest_init(guest_args);
     if (!success) {
     LOG_VMM_ERR("Failed to initialise guest\n");
     return;
     }

     // Place all the binaries in the right locations before starting the guest

     size_t kernel_size = _guest_kernel_image_end - _guest_kernel_image;
     size_t dtb_size = _guest_dtb_image_end - _guest_dtb_image;
     size_t initrd_size = _guest_initrd_image_end - _guest_initrd_image;

     uintptr_t kernel_pc = linux_setup_images(GUEST_RAM_START_VADDR,
                                             (uintptr_t) _guest_kernel_image,
                                             kernel_size,
                                             (uintptr_t) _guest_dtb_image,
                                             GUEST_DTB_VADDR,
                                             dtb_size,
                                             (uintptr_t) _guest_initrd_image,
                                             GUEST_INIT_RAM_DISK_VADDR,
                                             initrd_size);

     if (!kernel_pc) {
     LOG_VMM_ERR("Failed to initialise guest images\n");
     return;
     }

     // Register the pass-through device IRQs. libvmm acks the hardware IRQ itself
     // once the guest acks the virtual one, so no ack handler is needed here.
     for(int i=0; i < MAX_IRQS; i++) {
     success = virq_register_passthrough(ARM_GIC_IRQ_ROUTE(GUEST_BOOT_VCPU_ID, mk_irqs[i].irq), mk_irqs[i].channel);
     if (!success) {
          LOG_VMM_ERR("Failed to register pass-through IRQ %d\n", mk_irqs[i].irq);
          return;
     }
     // Just in case there are already interrupts available to handle, we ack them here.
     microkit_irq_ack(mk_irqs[i].channel);
     }

     // Finally start the guest
     success = guest_start(kernel_pc, GUEST_DTB_VADDR, GUEST_INIT_RAM_DISK_VADDR);
     if (!success) {
     LOG_VMM_ERR("Failed to start guest\n");
     return;
     }

     LOG_VMM("Guest started, leaving cpuSw_dataManager_dataStorage_dataStorage_initialize\n");
}

static void print_hex(const char *label, const uint8_t *data, size_t length)
{
    printf("%s (%u bytes):\n", label, (unsigned)length);

    for (size_t i = 0; i < length; ++i) {
        printf("%02x%s",
               (unsigned)data[i],
               ((i + 1) % 32 == 0 || i + 1 == length) ? "\n" : " ");
    }
}

// Uncached ARM mappings require naturally aligned accesses. Keep each shared
// buffer transfer to aligned 32-bit words, including the fixed-size fields.
static void copy_words_to_shared(uint32_t *destination, const void *source, size_t bytes)
{
    const uint8_t *input = source;
    for (size_t i = 0; i < bytes / sizeof(uint32_t); ++i) {
        uint32_t word;
        memcpy(&word, input + i * sizeof(word), sizeof(word));
        destination[i] = word;
    }
}

static void copy_words_from_shared(void *destination, const uint32_t *source, size_t bytes)
{
    uint8_t *output = destination;
    for (size_t i = 0; i < bytes / sizeof(uint32_t); ++i) {
        uint32_t word = source[i];
        memcpy(output + i * sizeof(word), &word, sizeof(word));
    }
}

void cpuSw_dataManager_dataStorage_dataStorage_timeTriggered(void) {
     if (get_zeroize()){
          zeroize_cmd = true;
     }

     if (zeroize_cmd) {
          *(uint32_t *)GroundStation_Impl_Instance_cpuSw_dataManager_dataStorage_dataStorage_VM_Guest_Log_Buffer_vaddr = 0xFF; // Zeroize
     }

     Common_AnalysisRequest_Impl storage_request;
     Common_StoredLogFile_Impl encrypted_log;

     uint32_t status = *(uint32_t *)GroundStation_Impl_Instance_cpuSw_dataManager_dataStorage_dataStorage_VM_Guest_Log_Buffer_vaddr;
     if (status == 0x0){ // dataStorage is not busy
          if (get_storage_request(&storage_request)) {
               char *request = (char *)(GroundStation_Impl_Instance_cpuSw_dataManager_dataStorage_dataStorage_VM_Guest_Log_Buffer_vaddr + 0x08);
               int written = sddf_snprintf(request, 64, "guardID=%u, time=%llu",
                         (unsigned)storage_request.payload.guardID,
                         (unsigned long long)storage_request.payload.startTime);
               if (written < 0 || written >= 64){
                    printf("Write failed due to error with filename!");
               }
               last_request = storage_request;
               *(uint32_t *)GroundStation_Impl_Instance_cpuSw_dataManager_dataStorage_dataStorage_VM_Guest_Log_Buffer_vaddr = 0x02; // Read
          } else if (get_encrypted_log(&encrypted_log)) {
               char *file_to_write = (char *)(GroundStation_Impl_Instance_cpuSw_dataManager_dataStorage_dataStorage_VM_Guest_Log_Buffer_vaddr + 0x08);
               int written = sddf_snprintf(file_to_write, 64, "g%u_d%u_t%llu.hmdlog",
                                        (unsigned)encrypted_log.metadata.guardID,
                                        (unsigned)encrypted_log.metadata.deviceID,
                                        (unsigned long long)encrypted_log.metadata.timestamp);
               if (written < 0 || written >= 64){
                    printf("Write failed due to error with filename!");
               }
               char *log_file = (char *)(GroundStation_Impl_Instance_cpuSw_dataManager_dataStorage_dataStorage_VM_Guest_Log_Buffer_vaddr + 0x300);
               copy_words_to_shared((uint32_t *)log_file, &encrypted_log.encryptedLog, sizeof(encrypted_log.encryptedLog));
               *(uint32_t *)GroundStation_Impl_Instance_cpuSw_dataManager_dataStorage_dataStorage_VM_Guest_Log_Buffer_vaddr = 0x01; // Write
          }
     } else if (status == 0x03){ // A successful read has completed
          Common_EncryptedAnalysisResponse_Impl response = {0};
          response.header = last_request.header;
          response.payload.request = last_request.payload;
          response.payload.validLogCount = 0;
          response.payload.moreAvailable = false;
          response.payload.nextStartTime = 0;
          
          uint32_t name_words[(0x300 - 0x08) / sizeof(uint32_t)] = {0};
          copy_words_from_shared(name_words,
               (const uint32_t *)(GroundStation_Impl_Instance_cpuSw_dataManager_dataStorage_dataStorage_VM_Guest_Log_Buffer_vaddr + 0x08),
               sizeof(name_words));
          char *name = (char *)name_words;
          for (int i = 0; i < Common_EncryptedResponseLog_Impl_DIM_0+1 && *name; ++i) {
               if (i < Common_EncryptedResponseLog_Impl_DIM_0) {
                    if (!parse_log_name(name, &response.payload.logs[i].metadata)) {
                         printf("Invalid log filename: %s\n", name);
                         break;
                    }
                    if (response.payload.logs[i].metadata.timestamp > last_request.payload.endTime) {
                         break;
                    }
                    copy_words_from_shared(&response.payload.logs[i].encryptedLog,
                         (const uint32_t *)(GroundStation_Impl_Instance_cpuSw_dataManager_dataStorage_dataStorage_VM_Guest_Log_Buffer_vaddr + 0x300 + i * 0x1008),
                         sizeof(response.payload.logs[i].encryptedLog));
                    response.payload.validLogCount++;
               } else {
                    Common_LogFileMetadata_Impl meta;
                    if (!parse_log_name(name, &meta)) {
                         printf("Invalid log filename: %s\n", name);
                         break;
                    }
                    if (meta.timestamp <= last_request.payload.endTime) {
                         response.payload.moreAvailable = true;
                         response.payload.nextStartTime = meta.timestamp;
                         break;
                    }
               }
               name += strlen(name) + 1;
          }
          put_encrypted_response(&response);
          *(uint32_t *)GroundStation_Impl_Instance_cpuSw_dataManager_dataStorage_dataStorage_VM_Guest_Log_Buffer_vaddr = 0x00; // Clear the read
     } else if (status == 0x04) { // An unsuccessful read was completed
          Common_EncryptedAnalysisResponse_Impl dummy_response = {0};
          dummy_response.header = last_request.header;
          dummy_response.payload.request = last_request.payload;
          dummy_response.payload.validLogCount = 0;
          dummy_response.payload.moreAvailable = false;
          dummy_response.payload.nextStartTime = 0;
          put_encrypted_response(&dummy_response);
          *(uint32_t *)GroundStation_Impl_Instance_cpuSw_dataManager_dataStorage_dataStorage_VM_Guest_Log_Buffer_vaddr = 0x00; // Clear the read
     }
}

void cpuSw_dataManager_dataStorage_dataStorage_notify(microkit_channel ch) {
  if (is_passthrough_irq_ch(ch)) {
    if (!virq_handle_passthrough(ch)) {
      LOG_VMM_ERR("IRQ dropped on channel 0x%x\n", ch);
    }
    return;
  }

  printf("Unexpected channel, ch: 0x%x\n", ch);
}

/*
 * The primary purpose of the VMM after initialisation is to act as a fault-handler.
 * Whenever our guest causes an exception, it gets delivered to this entry point for
 * the VMM to handle.
 */
seL4_Bool fault(microkit_child child, microkit_msginfo msginfo, microkit_msginfo *reply_msginfo) {
    bool success = fault_handle(child, msginfo);
    if (success) {
        // Now that we have handled the fault successfully, we reply to it so
        // that the guest can resume execution.
        *reply_msginfo = microkit_msginfo_new(0, 0);
        return seL4_True;
    }

    return seL4_False;
}

static bool is_passthrough_irq_ch(microkit_channel ch) {
  for(int i=0; i < MAX_IRQS; i++) {
    if (mk_irqs[i].channel == ch) {
      return true;
    }
  }

  return false;
}

bool parse_number(const char **p, uint64_t limit, uint64_t *out) {
    uint64_t n = 0;
    const char *s = *p;
    if (*s < '0' || *s > '9') return false;

    do {
        uint64_t digit = (uint64_t)(*s - '0');
        if (n > (limit - digit) / 10) return false;
        n = n * 10 + digit;
        ++s;
    } while (*s >= '0' && *s <= '9');

    *p = s;
    *out = n;
    return true;
}

static bool parse_log_name(const char *name, Common_LogFileMetadata_Impl *meta) {
    const char *p = name;
    uint64_t guard, device, timestamp;

    if (*p++ != 'g' || !parse_number(&p, UINT32_MAX, &guard) ||
        strncmp(p, "_d", 2) != 0) return false;
    p += 2;
    if (!parse_number(&p, UINT32_MAX, &device) ||
        strncmp(p, "_t", 2) != 0) return false;
    p += 2;
    if (!parse_number(&p, UINT64_MAX, &timestamp) ||
        strcmp(p, ".hmdlog") != 0) return false;

    meta->guardID = (uint32_t)guard;
    meta->deviceID = (uint32_t)device;
    meta->timestamp = timestamp;
    return true;
}
