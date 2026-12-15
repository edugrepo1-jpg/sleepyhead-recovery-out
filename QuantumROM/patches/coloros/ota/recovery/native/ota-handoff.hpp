#pragma once

#include <string_view>

namespace sleepyhead {

inline constexpr std::string_view kStagedOtaDirectory = "/data/oplus_ota_package/sleepyhead/";
inline constexpr std::string_view kUpdateArgument = "--update_package=";

inline constexpr bool IsStagedOtaPath(std::string_view path) {
  if (path.substr(0, kStagedOtaDirectory.size()) != kStagedOtaDirectory) return false;
  const auto filename = path.substr(kStagedOtaDirectory.size());
  if (filename.size() < 9 || filename.size() > 28 || filename.substr(0, 4) != "ota-" ||
      filename.substr(filename.size() - 4) != ".zip") {
    return false;
  }
  for (const char character : filename.substr(4, filename.size() - 8)) {
    if (character < '0' || character > '9') return false;
  }
  return true;
}

}  // namespace sleepyhead
