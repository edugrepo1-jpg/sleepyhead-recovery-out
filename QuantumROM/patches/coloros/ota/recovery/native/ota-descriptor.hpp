#pragma once

#include <algorithm>
#include <string>
#include <string_view>

namespace sleepyhead {

inline bool IsRevision(std::string_view revision) {
  return revision.size() == 40 && std::all_of(revision.begin(), revision.end(), [](char c) {
    return (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f');
  });
}

// Match the canonical descriptor emitted by build-zip.py and verified by Android.
inline bool MatchesOtaDescriptor(std::string_view contents, std::string_view target,
                                 std::string_view model) {
  if (model.empty()) return false;
  const std::string prefix = "{\"schema\":2,\"device\":\"" + std::string(target) +
      "\",\"model\":\"" + std::string(model) + "\",\"sourceBuild\":\"";
  constexpr std::string_view next = "\",\"targetBuild\":\"";
  constexpr std::string_view end = "\"}\n";
  constexpr size_t revision_size = 40;
  if (contents.size() != prefix.size() + next.size() + end.size() + 2 * revision_size ||
      contents.substr(0, prefix.size()) != prefix) {
    return false;
  }
  contents.remove_prefix(prefix.size());
  const auto source_revision = contents.substr(0, revision_size);
  const auto target_revision = contents.substr(revision_size + next.size(), revision_size);
  return contents.substr(revision_size, next.size()) == next &&
      contents.substr(contents.size() - end.size()) == end &&
      IsRevision(source_revision) && IsRevision(target_revision) &&
      source_revision != target_revision;
}

}  // namespace sleepyhead
