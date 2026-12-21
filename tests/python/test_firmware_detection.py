"""Recognize exact boot firmware builds without conflating system and OS firmware.

The J616s units on macOS 26.6.1 report mBoot-18000.161.9, the same boot
firmware that the table lists for 26.6, so they are identified as V26_6.
"""

from pathlib import Path
import subprocess


def test_boot_firmware_detection(tmp_path):
    repo = Path(__file__).resolve().parents[2]
    source = (repo / "src/firmware.c").read_text()
    start = source.index("const struct fw_version_info fw_versions[")
    end = source.index("\n};", start) + len("\n};")
    table = source[start:end]
    start = source.index("enum fw_version firmware_os_components(")
    end = source.index("bool firmware_iboot_in_range(", start)
    detector = source[start:end]
    harness = """
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>
/* Host types instead of aura's freestanding types.h, whose uintptr_t and
 * ssize_t typedefs clash with the macOS SDK's. */
#define TYPES_H
typedef uint8_t u8;
typedef uint32_t u32;
typedef uint64_t u64;
#include "firmware.h"
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
struct fw_version_info os_firmware;
struct fw_version_info system_firmware;
""" + table + "\n" + detector + """
int main(void)
{
    struct fw_version_info info;
    detect_firmware(&info, "mBoot-18000.161.9");
    assert(info.version == V26_6);
    assert(!strcmp(info.string, "26.6"));
    assert(info.num_length == 3);
    assert(info.num[0] == 26 && info.num[1] == 6 && info.num[2] == 0);
    assert(info.version > V15_0B1);

    detect_firmware(&info, "mBoot-18000.161.10");
    assert(info.version == V26_6_2);
    assert(V26_4 < V26_6 && V26_6 < V26_6_2);

    /* 26.7 and 26.7.1 share an iBoot. Only the component version changes for ISP. */
    detect_firmware(&os_firmware, "mBoot-18000.161.10.701.1");
    assert(firmware_os_components() == V26_6_2);
    assert(os_firmware.version == V26_7);

    /* A longer numeric field is not a dotted suffix. */
    detect_firmware(&os_firmware, "mBoot-18000.161.100.701.1");
    assert(firmware_os_components() == V_UNKNOWN);

    detect_firmware(&info, "mBoot-18000.161.91");
    assert(info.version == V_UNKNOWN);
    assert(!strcmp(info.iboot, "mBoot-18000.161.91"));

    /* The J715 system build gets a diagnostic hint and no policy change. */
    const char main_273[] = "mBoot-20457.61.4";
    const char stub_272[] = "mBoot-20457.41.3";
    detect_firmware(&os_firmware, stub_272);
    detect_firmware(&system_firmware, main_273);
    assert(strstr(system_firmware_hint(main_273, sizeof(main_273)), "27.3 (26C60)"));
    assert(!strcmp(system_firmware.string, "unknown"));
    assert(!strcmp(system_firmware.iboot, main_273));
    assert(system_firmware.version == V_UNKNOWN && system_firmware.num[0] == 0);
    assert(os_firmware.version == V27_2 && firmware_os_components() == V27_2);
    assert(!strcmp(os_firmware.string, "27.2"));

    const char other[] = "mBoot-20457.61.5";
    const char suffix[] = "mBoot-20457.61.4.1";
    const char extra[] = "mBoot-20457.61.4\\0extra";
    assert(!*system_firmware_hint(other, sizeof(other)));
    assert(!*system_firmware_hint(suffix, sizeof(suffix)));
    assert(!*system_firmware_hint(extra, sizeof(extra)));

    detect_firmware(&os_firmware, main_273);
    assert(os_firmware.version == V_UNKNOWN && firmware_os_components() == V_UNKNOWN);
    assert(!strcmp(os_firmware.string, "unknown"));
    detect_firmware(&system_firmware, stub_272);
    assert(system_firmware.version == V27_2 && !strcmp(system_firmware.string, "27.2"));
    assert(!*system_firmware_hint(stub_272, sizeof(stub_272)));
    return 0;
}
"""
    program = tmp_path / "firmware-detection"
    subprocess.run(
        ["cc", "-std=c11", "-Wall", "-Wextra", "-fsanitize=address,undefined",
         "-I", str(repo / "src"), "-x", "c", "-", "-o", str(program)],
        input=harness, text=True, check=True,
    )
    subprocess.run([str(program)], check=True)
