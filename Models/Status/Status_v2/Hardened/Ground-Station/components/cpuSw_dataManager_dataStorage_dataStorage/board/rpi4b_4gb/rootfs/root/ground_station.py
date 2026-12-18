from pathlib import Path
import heapq
import mmap
import ctypes
import os
import subprocess
import time

usb_path = Path("/mnt/usb")

def read_filename_or_request(mm, offset):
     data = bytearray()
     for index in range(offset, offset + 64):
          value = mm[index]
          if value == 0:
               return bytes(data)
          data.append(value)
     return None

def write_shared_bytes(ptr, offset, data):
     padded = data + b"\x00" * (-len(data) % 4)
     for index in range(0, len(padded), 4):
          word = int.from_bytes(padded[index:index + 4], "little")
          ctypes.cast(ptr + offset + index, ctypes.POINTER(ctypes.c_uint32)).contents.value = word
def warm_usb():
     """Scan the mounted USB once and read one log before serving requests."""
     try:
          with os.scandir(usb_path) as it:
                for file in it:
                    if file.is_file() and file.name.endswith(".hmdlog"):
                         with open(file.path, "rb") as log_file:
                              log_file.read(4096)
                         break
     except OSError:
          pass

def find_log_files(guard_id, time_val):
     """Return the next 11 log names in timestamp order."""
     prefix = f"g{guard_id}_"

     def matching_files(entries):
          for entry in entries:
               name = entry.name
               if not (name.startswith(prefix) and name.endswith(".hmdlog")):
                    continue
               try:
                    timestamp = int(name.rsplit("_t", 1)[1][:-7])
               except (IndexError, ValueError):
                    continue
               if timestamp >= time_val and entry.is_file():
                    yield timestamp, name

     with os.scandir(usb_path) as entries:
          return [name for _, name in heapq.nsmallest(11, matching_files(entries))]

def main():
     warm_usb()
     memory_addr = 0xA000B000
     memory_size = 0xB000
     first_mapping = True
     while True:
          with open("/dev/mem", "r+b") as f:
               mm = mmap.mmap(f.fileno(), memory_size, offset=memory_addr, flags = mmap.MAP_SHARED | mmap.MAP_POPULATE)
               if first_mapping:
                    print("mmap is complete")
                    first_mapping = False
               try:
                    ptr = ctypes.addressof(ctypes.c_char.from_buffer(mm))
                    ctrl =  ctypes.cast(ptr, ctypes.POINTER(ctypes.c_uint32)).contents.value
                    if ctrl == 0x01: # write
                         null_terminated_filename = read_filename_or_request(mm, 0x08)
                         if null_terminated_filename is not None:
                              try:
                                   filename = null_terminated_filename.decode('utf-8')
                                   log = mm[0x300:0x1300] #4096 bytes
                                   if usb_path.is_mount():
                                        with open(usb_path/filename, "wb") as file:
                                             file.write(log)
                                             print("Wrote HMD log to USB storage")
                              except Exception as e:
                                   print(f"Exception {e} occurred")
                         ctypes.cast(ptr, ctypes.POINTER(ctypes.c_uint32)).contents.value = 0x00 # set to NOP
                    elif ctrl == 0x02: # read
                         null_terminated_request = read_filename_or_request(mm, 0x08)
                         if null_terminated_request is not None:
                              try:
                                   request = null_terminated_request.decode('utf-8')
                                   parts = request.split(", ")
                                   guard_id = int(parts[0].split("=")[1])
                                   time_val = int(parts[1].split("=")[1])
                                   write_shared_bytes(ptr, 0x08, b"\x00" * (0x300 - 0x08)) # clear the filename list
                                   if usb_path.is_mount():
                                        files = find_log_files(guard_id, time_val)
                                        file_names = ""
                                        for i, file in enumerate(files[:10]):
                                             file_names += file + "\0"
                                             payload = (usb_path / file).read_bytes()
                                             if len(payload) != 4096:
                                                  raise ValueError(f"{file}: expected 4096 bytes, got {len(payload)}")
                                             start = 0x300 + i * 0x1008
                                             if start + 4096 > len(mm):
                                                  raise ValueError("Shared buffer is too small")
                                             write_shared_bytes(ptr, start, payload)
                                        data = file_names.encode("utf-8")
                                        write_shared_bytes(ptr, 0x08, data)
                                        print("Read HMD logs from USB storage")
                                        ctypes.cast(ptr, ctypes.POINTER(ctypes.c_uint32)).contents.value = 0x03 # set read complete byte
                                   else:
                                        ctypes.cast(ptr, ctypes.POINTER(ctypes.c_uint32)).contents.value = 0x04 # set read failure byte
                              except Exception as e:
                                   ctypes.cast(ptr, ctypes.POINTER(ctypes.c_uint32)).contents.value = 0x04 # set read failure byte
                                   print(f"Exception {e} occurred")
                         else:
                              ctypes.cast(ptr, ctypes.POINTER(ctypes.c_uint32)).contents.value = 0x04 # set read failure byte
                    elif ctrl == 0xFF: # zeroize
                         write_shared_bytes(ptr, 0x04, b"\x00" * (memory_size - 0x04))
                         try:
                              if usb_path.is_mount():
                                   subprocess.run(["umount", str(usb_path)], check=True)
                              with open("/dev/sda1", "r+b", buffering=0) as device:
                                   remaining = device.seek(0, os.SEEK_END)
                                   if remaining <= 0:
                                        raise OSError("USB device has no readable size")
                                   device.seek(0)
                                   zeros = b"\x00" * (1024 * 1024)
                                   while remaining:
                                        written = device.write(zeros[:min(remaining, len(zeros))])
                                        if written <= 0:
                                             raise OSError("USB zeroization write failed")
                                        remaining -= written
                                   os.fsync(device.fileno())
                              print("USB zeroized")
                         except (OSError, subprocess.CalledProcessError) as e:
                              print(f"USB zeroization failed: {e}")
                         finally:
                              # The VMM reposts 0xFF on its next period for another pass.
                              ctypes.cast(ptr, ctypes.POINTER(ctypes.c_uint32)).contents.value = 0xFE
               except Exception as e:
                    print("Couldn't access shared memory!")
               finally:
                    mm.close()
          time.sleep(0.01)

if __name__ == "__main__":
    main()
