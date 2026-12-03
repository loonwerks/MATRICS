from pathlib import Path
import mmap
import ctypes
import time

usb_path = Path("/mnt/usb")

def main():
     memory_addr = 0x50004000
     memory_size = 0xB000
     with open("/dev/mem", "r+b") as f:
          mm = mmap.mmap(f.fileno(), memory_size, offset=memory_addr, flags = mmap.MAP_SHARED | mmap.MAP_POPULATE)
          try:
               ptr = ctypes.addressof(ctypes.c_char.from_buffer(mm))
               while True:
                    ctrl =  ctypes.cast(ptr, ctypes.POINTER(ctypes.c_uint32)).contents.value
                    if ctrl == 0x01: # write
                         print("Received write command!")
                         end_of_filename = mm.find(b"\x00", 0x08)
                         if end_of_filename != -1 and end_of_filename < 64:
                              null_terminated_filename = mm[0x08:end_of_filename]
                              try:
                                   filename = null_terminated_filename.decode('utf-8')
                                   log = mm[0x300:0x1304] #4100 bytes
                                   if usb_path.is_mount():
                                        print(f"About to write {filename}")
                                        with open(usb_path/filename, "wb") as file:
                                             file.write(log)
                                             print(f"Successfully saved {filename}")
                              except Exception as e:
                                   print(f"Exception {e} occurred")
                         ctypes.cast(ptr, ctypes.POINTER(ctypes.c_uint32)).contents.value = 0x00 # set to NOP
                    elif ctrl == 0x02:
                         print("Received read command")
                         end_of_request = mm.find(b"\x00", 0x08)
                         if end_of_request != -1 and end_of_request < 64:
                              null_terminated_request = mm[0x08:end_of_request]
                              try:
                                   request = null_terminated_request.decode('utf-8')
                                   print(f"Request received {request}")
                                   parts = request.split(", ")
                                   guard_id = int(parts[0].split("=")[1])
                                   time_val = int(parts[1].split("=")[1])
                                   mm[0x08:0xA350] = b"\x00" * (0xA350 - 0x08) # zero out read memory region
                                   if usb_path.is_mount():
                                        files = [f.name for f in usb_path.rglob("*.hmdlog") if f.is_file() and f.name.startswith(f"g{guard_id}_") and int(f.stem.rsplit("_t", 1)[1]) >= time_val]
                                        files = files[:11]
                                        file_names = ""
                                        for i, file in enumerate(files[:10]):
                                             file_names += file + "\0"
                                             payload = (usb_path / file).read_bytes()
                                             if len(payload) != 4100:
                                                  raise ValueError(f"{file}: expected 4100 bytes, got {len(payload)}")

                                             start = 0x300 + i * 0x1008
                                             if start + 4100 > len(mm):
                                                  raise ValueError("Shared buffer is too small")
                                             mm[start:start + 4100] = payload
                                        data = file_names.encode("utf-8")
                                        mm[0x08:0x08 + len(data)] = data
                                        ctypes.cast(ptr, ctypes.POINTER(ctypes.c_uint32)).contents.value = 0x03 # set read complete byte
                                   else:
                                        ctypes.cast(ptr, ctypes.POINTER(ctypes.c_uint32)).contents.value = 0x04 # set read failure byte
                              except Exception as e:
                                   ctypes.cast(ptr, ctypes.POINTER(ctypes.c_uint32)).contents.value = 0x04 # set read failure byte
                                   print(f"Exception {e} occurred")
                         else:
                              ctypes.cast(ptr, ctypes.POINTER(ctypes.c_uint32)).contents.value = 0x04 # set read failure byte
                    # elif ctrl == 0x03:
                    #      if usb_path.is_mount():
                    #           files = [str(file) for file in usb_path.rglob("*") if file.is_file()]

                    #           print(f"Found {len(files)} files on the USB drive:")
                    #           for file in files:
                    #                print(file)
                    #      ctypes.cast(ptr, ctypes.POINTER(ctypes.c_uint32)).contents.value = 0x00 # set NOP byte
          except Exception as e:
               print("Couldn't access shared memory!")
          finally:
               mm.close()


     # i = 0
     # while True:
     #      if usb_path.is_mount():
     #           files = [str(file) for file in usb_path.rglob("*") if file.is_file()]
     
     #           print(f"Found {len(files)} files on the USB drive:")
     #           for file in files:
     #                print(file)
     #           time.sleep(2)
     #           file_name = f"temp_{i}.txt"
     #           with open(usb_path/file_name, "w") as file:
     #                file.write("This is the first line of content.\n")
     #                file.write("This is the second line.")
     #           print(f"Successfully saved {file_name}")
     #           i = i + 1

if __name__ == "__main__":
    main()
