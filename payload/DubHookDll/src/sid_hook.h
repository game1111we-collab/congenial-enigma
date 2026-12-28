#pragma once
// Log-only subtitle ID probe. Hooks the text resolver at GoW.exe+0x845140
// and records calls made by the subtitle builder (return address +0x754669).
#include <windows.h>
#include <intrin.h>
#include <cstdint>
#include <cstring>
#include "MinHook.h"

namespace sid_hook {

using ResolveFn = int (*)(uint32_t, const char**);
constexpr uintptr_t kResolveRva = 0x845140;
constexpr uintptr_t kSubtitleReturnRva = 0x754669;

struct Item { uint32_t id; char text[512]; };
inline ResolveFn g_original = nullptr;
inline uintptr_t g_return = 0;
inline SRWLOCK g_lock = SRWLOCK_INIT;
inline Item g_queue[64];
inline unsigned g_head = 0, g_tail = 0;
inline uint32_t g_recent[16] = {};
inline ULONGLONG g_recent_at[16] = {};

// Game thread: copy into a fixed queue only. No file or pipe I/O, no allocation.
inline void Record(uint32_t id, const char* text) {
    const ULONGLONG now = GetTickCount64();
    AcquireSRWLockExclusive(&g_lock);
    unsigned slot = 0;
    bool repeat = false;
    for (unsigned i = 0; i < 16; ++i) {
        if (g_recent[i] == id) { slot = i; repeat = now - g_recent_at[i] < 1000; break; }
        if (g_recent_at[i] < g_recent_at[slot]) slot = i;
    }
    g_recent[slot] = id;
    g_recent_at[slot] = now;
    if (!repeat && g_head - g_tail < 64) {
        Item& item = g_queue[g_head % 64];
        item.id = id;
        strncpy_s(item.text, text, _TRUNCATE);
        ++g_head;
    }
    ReleaseSRWLockExclusive(&g_lock);
}

#if defined(_MSC_VER)
#define SID_HOOK_NOINLINE __declspec(noinline)
#define SID_HOOK_CALLER() _ReturnAddress()
#else
#define SID_HOOK_NOINLINE __attribute__((noinline))
#define SID_HOOK_CALLER() __builtin_return_address(0)
#endif

SID_HOOK_NOINLINE inline int Hook(uint32_t id, const char** out) {
    const bool subtitle = reinterpret_cast<uintptr_t>(SID_HOOK_CALLER()) == g_return;
    const int result = g_original(id, out);
    if (subtitle && result && out && *out) Record(id, *out);
    return result;
}

inline bool Install(HMODULE exe) {
    auto* base = reinterpret_cast<uint8_t*>(exe);
    static const uint8_t prologue[10] = {0x48,0x89,0x5C,0x24,0x08,0x57,0x48,0x83,0xEC,0x40};
    void* target = base + kResolveRva;
    if (std::memcmp(target, prologue, sizeof(prologue)) != 0) return false;
    g_return = reinterpret_cast<uintptr_t>(base + kSubtitleReturnRva);
    return MH_CreateHook(target, reinterpret_cast<void*>(&Hook),
                         reinterpret_cast<void**>(&g_original)) == MH_OK
        && MH_EnableHook(target) == MH_OK;
}

// Worker thread: append UTF-8 lines "time<TAB>id<TAB>text".
inline void Drain() {
    for (;;) {
        Item item;
        AcquireSRWLockExclusive(&g_lock);
        const bool have = g_tail != g_head;
        if (have) item = g_queue[g_tail++ % 64];
        ReleaseSRWLockExclusive(&g_lock);
        if (!have) return;
        for (char* p = item.text; *p; ++p)
            if (*p == '\r' || *p == '\n' || *p == '\t') *p = ' ';
        SYSTEMTIME st{};
        GetLocalTime(&st);
        char line[640];
        const int len = wsprintfA(line, "%02u:%02u:%02u\t%u\t%s\r\n",
                                  st.wHour, st.wMinute, st.wSecond, item.id, item.text);
        HANDLE file = CreateFileW(
            L"C:\\Users\\admins\\Desktop\\GoW_ThaiDub\\logs\\sid_hook.tsv",
            FILE_APPEND_DATA, FILE_SHARE_READ | FILE_SHARE_WRITE, nullptr,
            OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
        if (file == INVALID_HANDLE_VALUE) return;
        DWORD written = 0;
        WriteFile(file, line, static_cast<DWORD>(len), &written, nullptr);
        CloseHandle(file);
    }
}

} // namespace sid_hook
