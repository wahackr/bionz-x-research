# ILCE-7M3 firmware 4.03 onboarding receipt

Recorded 2026-11-28 from a contributor's Windows Mod Manager onboarding export. This receipt uses the contributor's JSON metadata and console observations.

## Live identity

| Field | Observed value |
| --- | --- |
| Model | `ILCE-7M3` |
| GetModelInfo product code | `0032829540` |
| Camera firmware | `4.03` |
| Mass Storage USB ID | `054C:0C02` |
| Sony service-mode USB ID | `054C:0336` |
| `/etc/ld.so.preload` | Absent |

The console showed the switch to service mode, authentication, and completion. The export returned the following file metadata.

| Camera file | Bytes | SHA-256 |
| --- | ---: | --- |
| `/usr/kmod/usb_extcmd.ko` | 14,796 | `e9ab051a9214879f6450f87775497564e73ab43c73090cc6003cd27e59191829` |
| `/usr/lib/libusbcmd.so` | 15,996 | `23b94deb094d31f160cfe1d46330f2425e94d4801dfccb66720c4cf4b81cfb7e` |
| `libc` | 984,292 | `bc93700df79ac8f67356e4dbf5ab5c4c656865455e18ef2860acc178f5186bc2` |

The normalized `usb_extcmd.ko` digest is `591d4eff7363b8002e30d6e41a47069983312c09c98dde2d83a12b33c64e026b`. Normalization succeeded. The normalized kernel module and the `libusbcmd.so` digest both differ from the verified baseline. The report has `existing_compat_result: null`, so target-specific debugger installation remains unvalidated.

The running camera firmware was 4.03. The offline kernel addresses and packaged descriptor inventory in [E0482](../0482-three-stubs-gain-sourced-values.md) describe Sony's 4.04 updater. A live address map for this 4.03 body would require its own evidence.
