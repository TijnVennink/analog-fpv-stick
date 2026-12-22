// SPDX-License-Identifier: GPL-2.0-only
// usb3: switches the first adapter found to USB 3. Exit 0: at USB 3 or switch requested.
#include <libusb.h>

#include <cstdint>
#include <cstdio>
#include <string>

#include "session.h"
#include "usbmode.h"

int main() {
  libusb_context *ctx = nullptr;
  if (libusb_init(&ctx) != 0) {
    std::puts("usb3: libusb_init failed");
    return 1;
  }
  libusb_device **list = nullptr;
  const ssize_t n = libusb_get_device_list(ctx, &list);
  int bus = -1;
  std::string port;
  for (ssize_t i = 0; i < n && bus < 0; i++) {
    libusb_device_descriptor d{};
    if (libusb_get_device_descriptor(list[i], &d) != 0)
      continue;
    const uint32_t id = static_cast<uint32_t>(d.idVendor) << 16 | d.idProduct;
    if (id != 0x23570115 && id != 0x2357012d && id != 0x23570138 && id != 0x0bdab812)
      continue;
    uint8_t p[8];
    const int np = libusb_get_port_numbers(list[i], p, sizeof p);
    for (int k = 0; k < np; k++)
      port += (k ? "." : "") + std::to_string(p[k]);
    bus = libusb_get_bus_number(list[i]);
  }
  if (n >= 0)
    libusb_free_device_list(list, 1);
  libusb_exit(ctx);
  if (bus < 0) {
    std::puts("usb3: no adapter found");
    return 1;
  }

  std::string detail;
  switch (wsdr::request_usb3(wsdr::kPid8812bu, bus, port, &detail)) {
  case wsdr::Usb3Switch::NotNeeded:
    std::puts("usb3: already at USB 3");
    return 0;
  case wsdr::Usb3Switch::Requested:
    std::puts("usb3: switching to USB 3, the adapter reconnects in a few seconds");
    return 0;
  case wsdr::Usb3Switch::AlreadyTried:
    std::puts("usb3: already tried, still USB 2: this cable, hub or port has no USB 3 wires. "
              "Use a USB 3 one, replug and run again.");
    return 1;
  case wsdr::Usb3Switch::Unsupported:
    std::puts("usb3: this adapter cannot switch");
    return 1;
  case wsdr::Usb3Switch::Failed:
    break;
  }
  std::printf("usb3: failed: %s\n", detail.c_str());
  return 1;
}
