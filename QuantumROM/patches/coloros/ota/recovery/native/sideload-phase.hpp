#pragma once

#include <atomic>

namespace sleepyhead {

class SideloadPhase {
 public:
  void Reset() { phase_.store(Phase::kWaiting); }
  void BeginSession() {
    auto expected = Phase::kFinished;
    phase_.compare_exchange_strong(expected, Phase::kWaiting);
  }
  void Finish() { phase_.store(Phase::kFinished); }
  bool Cancelled() const { return phase_.load() == Phase::kCancelled; }
  bool CanCancel() const { return phase_.load() == Phase::kWaiting; }

  bool TryCancel() {
    auto expected = Phase::kWaiting;
    return phase_.compare_exchange_strong(expected, Phase::kCancelled);
  }

  bool TryStartInstall() {
    auto expected = Phase::kWaiting;
    return phase_.compare_exchange_strong(expected, Phase::kInstalling);
  }

 private:
  enum class Phase { kWaiting, kCancelled, kInstalling, kFinished };
  std::atomic<Phase> phase_{Phase::kFinished};
};

}  // namespace sleepyhead
