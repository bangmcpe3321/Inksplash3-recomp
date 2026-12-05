#pragma once
#ifdef __cplusplus
extern "C" {
#endif
// Installed by the Win32 window backend; null for headless runs.
// Returns nonzero while mouse capture is active and consumes accumulated raw deltas.
typedef int (*HostMouseReader)(int *dx, int *dy);
void host_mouse_set_reader(HostMouseReader reader);
int host_mouse_read(int *dx, int *dy);
#ifdef __cplusplus
}
#endif
