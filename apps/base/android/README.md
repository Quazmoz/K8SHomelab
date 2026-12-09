# android (redroid)

Headless Android 14 (arm64, [redroid](https://github.com/remote-android/redroid-doc))
devices on `orangepi6plus` for AI agents on the Mac to test against over adb.
They are native arm64 containers, not emulators, so arm64 APKs run at full speed.
Rendering is software-only (no GPU).

- One device per pod: `android-0`, `android-1`, and so on. To get more, change `replicas` in `android.yaml`. Each device needs about 2 GiB of RAM.
- `/data` is an `emptyDir`. A pod restart gives you a factory-fresh device.
- ADB is reachable only through `kubectl port-forward`, which needs your kube credentials. A NetworkPolicy blocks every in-cluster client.

## Connect from the Mac

```sh
# Device N -> localhost:1555N. Stay outside 5555-5585, which adb scans for emulators.
kubectl -n apps port-forward pod/android-0 15550:5555 >/dev/null &
adb connect localhost:15550
adb -s localhost:15550 shell getprop ro.build.version.release   # prints 14
```

Watch or drive a device by hand with `brew install scrcpy`, then `scrcpy -s localhost:15550`.

If adb says `offline` or the connection drops, the port-forward died. Restart it, then run `adb connect` again.

## Prerequisites on the host

orangepi6plus needs two settings. Both are persistent; neither needs a reboot.

- **binder:** `/etc/modules-load.d/redroid.conf` contains `binder_linux`. Don't pass `devices=` to the module, so each pod mounts its own binderfs.
- **MTE off for Android:** `/etc/sysctl.d/90-redroid.conf` contains `abi.tagged_addr_disabled = 1`.

Without the second setting, Android turns on ARM memory tagging (MTE) and it faults on this SoC. bpfloader dies, init logs `received signal 38` and then `reboot,bpfloader-failed`, and the pod goes into CrashLoopBackOff. Setting `MEMTAG_OPTIONS` or the `arm64.memtag.*` properties inside the container does not help. Nothing on the Ubuntu host uses MTE.

If a pod keeps restarting, run `sudo dmesg -T | grep -E "init:|bpfloader"` on orangepi6plus. Android's init logs to the host kernel ring buffer.

Android 16 (`16.0.0_64only`) gets past bpfloader, then surfaceflinger aborts in Skia's software renderer. Stay on 14 until a newer redroid image fixes that.
