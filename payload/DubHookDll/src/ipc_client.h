#pragma once
#include <windows.h>
#include <string>

namespace dub_ipc {

inline constexpr const wchar_t* kPipeName = L"\\\\.\\pipe\\gow_thai_dub_pipe";

inline bool SendJsonLine(const std::string& json_line) {
    // Wait for the single-instance engine pipe instead of failing immediately
    // while the server is recycling its connection.
    if (!WaitNamedPipeW(kPipeName, 1000)) {
        return false;
    }
    HANDLE hPipe = CreateFileW(
        kPipeName,
        GENERIC_WRITE,
        0,
        nullptr,
        OPEN_EXISTING,
        0,
        nullptr
    );
    if (hPipe == INVALID_HANDLE_VALUE) {
        return false;
    }

    std::string payload = json_line;
    if (payload.empty() || payload.back() != '\n') {
        payload.push_back('\n');
    }

    DWORD total_written = 0;
    const DWORD to_write = static_cast<DWORD>(payload.size());
    while (total_written < to_write) {
        DWORD written = 0;
        BOOL ok = WriteFile(
            hPipe,
            payload.data() + total_written,
            to_write - total_written,
            &written,
            nullptr
        );
        if (!ok || written == 0) {
            CloseHandle(hPipe);
            return false;
        }
        total_written += written;
    }

    // Closing the client handle terminates the byte stream. Do not call
    // FlushFileBuffers here: it can block while the server waits for EOF.
    CloseHandle(hPipe);
    return true;
}

} // namespace dub_ipc
