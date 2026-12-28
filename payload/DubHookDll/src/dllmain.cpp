#include <windows.h>
#include <atomic>
#include <cstdint>
#include <cstring>
#include <string>
#include <cwchar>
#include "MinHook.h"
#include "ipc_client.h"
#include "sid_hook.h"
#include "dub_mod.h"

namespace {
struct IFFHeader {
    uint16_t m_Type;
    uint16_t m_Flags;
    uint32_t m_Length;
    char _pad8[0x10];
    char m_WadContext[72];
};
static_assert(sizeof(IFFHeader) == 0x60, "IFFHeader layout mismatch");

struct IFFLuaScriptChunkHeader {
    char m_Path[256];
    char m_Context[256];
    uint32_t m_Unknown200;
};
static_assert(sizeof(IFFLuaScriptChunkHeader) == 0x204, "Lua script chunk layout mismatch");

using IFFProcessLuaScriptChunkFn = void (*)(const IFFHeader*, const IFFLuaScriptChunkHeader*);
constexpr uintptr_t kIffProcessLuaScriptChunkRva = 0x466de0;
constexpr DWORD kExpectedPeTimestamp = 0x628e8031;

std::atomic<bool> g_running{false};
std::atomic<bool> g_hook_installed{false};
std::atomic<bool> g_dumped_uicalls{false};
IFFProcessLuaScriptChunkFn g_original_iff_process = nullptr;

void AppendLog(const wchar_t* msg) {
    HANDLE hFile = CreateFileW(
        L"C:\\Users\\admins\\Desktop\\GoW_ThaiDub\\logs\\dub_hook_dll.log",
        FILE_APPEND_DATA,
        FILE_SHARE_READ | FILE_SHARE_WRITE,
        nullptr,
        OPEN_ALWAYS,
        FILE_ATTRIBUTE_NORMAL,
        nullptr
    );
    if (hFile == INVALID_HANDLE_VALUE) return;

    SYSTEMTIME st{};
    GetLocalTime(&st);
    wchar_t line[768];
    int len = wsprintfW(
        line,
        L"[%04u-%02u-%02u %02u:%02u:%02u] %s\r\n",
        st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute, st.wSecond, msg
    );
    DWORD written = 0;
    WriteFile(hFile, line, static_cast<DWORD>(len * sizeof(wchar_t)), &written, nullptr);
    CloseHandle(hFile);
}

std::string JsonEscape(const char* value) {
    std::string out;
    if (!value) return out;
    for (const unsigned char* p = reinterpret_cast<const unsigned char*>(value); *p; ++p) {
        switch (*p) {
        case '"': out += "\\\""; break;
        case '\\': out += "\\\\"; break;
        case '\b': out += "\\b"; break;
        case '\f': out += "\\f"; break;
        case '\n': out += "\\n"; break;
        case '\r': out += "\\r"; break;
        case '\t': out += "\\t"; break;
        default:
            if (*p < 0x20) {
                char escaped[7];
                wsprintfA(escaped, "\\u%04x", static_cast<unsigned int>(*p));
                out += escaped;
            } else {
                out.push_back(static_cast<char>(*p));
            }
        }
    }
    return out;
}

bool IsSupportedGoWBuild(HMODULE module) {
    if (!module) return false;

    wchar_t exePath[MAX_PATH]{};
    GetModuleFileNameW(nullptr, exePath, MAX_PATH);
    const wchar_t* fileName = wcsrchr(exePath, L'\\');
    fileName = fileName ? fileName + 1 : exePath;
    if (_wcsicmp(fileName, L"GoW.exe") != 0) {
        AppendLog(L"Not running inside GoW.exe; DLL is in IPC-only mode.");
        return false;
    }

    const auto* dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(module);
    if (dos->e_magic != IMAGE_DOS_SIGNATURE) {
        AppendLog(L"GoW.exe DOS header invalid; hook refused.");
        return false;
    }

    const auto* nt = reinterpret_cast<const IMAGE_NT_HEADERS64*>(
        reinterpret_cast<const uint8_t*>(module) + dos->e_lfanew
    );
    if (nt->Signature != IMAGE_NT_SIGNATURE ||
        nt->FileHeader.Machine != IMAGE_FILE_MACHINE_AMD64 ||
        nt->FileHeader.TimeDateStamp != kExpectedPeTimestamp) {
        AppendLog(L"Unsupported GoW.exe build; hook refused.");
        return false;
    }

    return true;
}

void DumpUicallsChunk(const IFFHeader* header, const IFFLuaScriptChunkHeader* chunk) {
    if (!header || !chunk || header->m_Type != 0x24 ||
        header->m_Length < sizeof(IFFLuaScriptChunkHeader)) {
        return;
    }

    char path[257]{};
    std::memcpy(path, chunk->m_Path, 256);
    path[256] = '\0';

    if (!std::strstr(path, "uicalls.lua")) return;
    if (g_dumped_uicalls.exchange(true)) return;

    const uint32_t bytecodeLength =
        header->m_Length - static_cast<uint32_t>(sizeof(IFFLuaScriptChunkHeader));
    const auto* bytecode = reinterpret_cast<const uint8_t*>(chunk) + sizeof(IFFLuaScriptChunkHeader);

    HANDLE hFile = CreateFileW(
        L"C:\\Users\\admins\\Desktop\\GoW_ThaiDub\\logs\\ui_uicalls_runtime.luac",
        GENERIC_WRITE,
        FILE_SHARE_READ,
        nullptr,
        CREATE_ALWAYS,
        FILE_ATTRIBUTE_NORMAL,
        nullptr
    );
    if (hFile == INVALID_HANDLE_VALUE) {
        g_dumped_uicalls.store(false);
        AppendLog(L"Could not create runtime uicalls Lua dump.");
        return;
    }

    DWORD written = 0;
    const BOOL ok = WriteFile(hFile, bytecode, bytecodeLength, &written, nullptr);
    CloseHandle(hFile);

    if (ok && written == bytecodeLength) {
        AppendLog(L"Captured runtime ui.uicalls.lua bytecode to logs.");
    } else {
        g_dumped_uicalls.store(false);
        AppendLog(L"Runtime uicalls Lua dump was incomplete.");
    }
}

void Hook_IFFProcessLuaScriptChunk(
    const IFFHeader* header,
    const IFFLuaScriptChunkHeader* chunk
) {
    DumpUicallsChunk(header, chunk);

    if (g_original_iff_process) {
        g_original_iff_process(header, chunk);
    }
}

bool InstallGameHook() {
    HMODULE exe = GetModuleHandleW(nullptr);
    if (!IsSupportedGoWBuild(exe)) return false;

    const auto target = reinterpret_cast<void*>(
        reinterpret_cast<uint8_t*>(exe) + kIffProcessLuaScriptChunkRva
    );

    MH_STATUS status = MH_Initialize();
    if (status != MH_OK && status != MH_ERROR_ALREADY_INITIALIZED) {
        AppendLog(L"MinHook initialization failed.");
        return false;
    }

    status = MH_CreateHook(
        target,
        reinterpret_cast<void*>(&Hook_IFFProcessLuaScriptChunk),
        reinterpret_cast<void**>(&g_original_iff_process)
    );
    if (status != MH_OK) {
        AppendLog(L"Could not create IFFProcessLuaScriptChunk hook.");
        return false;
    }

    status = MH_EnableHook(target);
    if (status != MH_OK) {
        AppendLog(L"Could not enable IFFProcessLuaScriptChunk hook.");
        return false;
    }

    g_hook_installed.store(true);
    AppendLog(L"Installed IFFProcessLuaScriptChunk hook at GoW.exe+0x466DE0.");
    return true;
}

DWORD WINAPI WorkerThread(LPVOID param) {
    (void)param;
    g_running.store(true);
    AppendLog(L"DLL worker started; subtitle event pipe=\\\\.\\pipe\\gow_thai_dub_pipe");

    if (InstallGameHook()) {
        AppendLog(sid_hook::Install(GetModuleHandleW(nullptr))
            ? L"Installed log-only subtitle ID hook at GoW.exe+0x845140."
            : L"Subtitle ID hook at GoW.exe+0x845140 was not installed.");
        AppendLog(dub_mod::InstallMute()
            ? L"Voice redirect installed." : L"Voice redirect was not installed.");
        if (GetFileAttributesW(L"D:\\SteamLibrary\\steamapps\\common\\GodOfWar\\exec\\sound\\pc_le\\english(us).original")
                == INVALID_FILE_ATTRIBUTES) {
            AppendLog(dub_mod::StartEngine()
                ? L"Dub engine started." : L"Dub engine did not start.");
        }
    }
    bool helloSent = false;
    ULONGLONG nextHelloAttempt = 0;
    while (g_running.load()) {
        const ULONGLONG now = GetTickCount64();
        if (!helloSent && now >= nextHelloAttempt) {
            helloSent = dub_ipc::SendJsonLine(
                R"({"type":"hello","source":"DubHookDll","mode":"lua_chunk_probe"})"
            );
            AppendLog(
                helloSent
                    ? L"IPC hello sent to DubEngine"
                    : L"IPC hello unavailable; retrying in 1 second"
            );
            nextHelloAttempt = now + 1000;
        }
        sid_hook::Drain();
        static bool redirectLogged = false;
        if (!redirectLogged && dub_mod::g_redirected.load() > 0) {
            redirectLogged = true;
            AppendLog(L"First voice file redirected to silent copy.");
        }
        Sleep(100);
    }

    AppendLog(L"DLL worker stopping");
    return 0;
}
} // namespace

extern "C" __declspec(dllexport) int DubHook_SendSubtitleId(const char* subtitle_id) {
    if (!subtitle_id || !*subtitle_id) return 0;
    std::string json = "{\"type\":\"subtitle\",\"subtitle_id\":\"";
    json += JsonEscape(subtitle_id);
    json += "\"}";
    return dub_ipc::SendJsonLine(json) ? 1 : 0;
}

extern "C" __declspec(dllexport) int DubHook_SendSubtitleEvent(
    const char* subtitle_id,
    const char* speaker,
    const char* text_en
) {
    if (!subtitle_id || !*subtitle_id) return 0;
    std::string json = "{\"type\":\"subtitle\",\"subtitle_id\":\"";
    json += JsonEscape(subtitle_id);
    json += "\",\"speaker\":\"";
    json += JsonEscape(speaker);
    json += "\",\"text_en\":\"";
    json += JsonEscape(text_en);
    json += "\"}";
    return dub_ipc::SendJsonLine(json) ? 1 : 0;
}

BOOL APIENTRY DllMain(HMODULE hModule, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(hModule);
        HANDLE thread = CreateThread(nullptr, 0, WorkerThread, hModule, 0, nullptr);
        if (thread) CloseHandle(thread);
    } else if (reason == DLL_PROCESS_DETACH) {
        g_running.store(false);
    }
    return TRUE;
}
