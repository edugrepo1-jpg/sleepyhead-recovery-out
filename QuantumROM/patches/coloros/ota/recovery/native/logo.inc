#include "aera_logo.hpp"

#include <array>

namespace aeraui::assets {
namespace {

#include "sleepyhead-mark.inc"

template <int Width, int Height, int Size, int Top>
std::array<uint8_t, Width * Height> Moon() {
  std::array<uint8_t, Width * Height> result{};
  for (int y = 0; y < Size; ++y) {
    for (int x = 0; x < Size; ++x) {
      result[(Top + y) * Width + (Width - Size) / 2 + x] =
          kSleepyheadMark[(y * 176 / Size) * 176 + x * 176 / Size];
    }
  }
  return result;
}

const auto kLock = Moon<900, 684, 360, 160>();
const std::array<uint8_t, 900 * 684> kLockInner{};
const auto kAbout = Moon<kAeraBrandWidth, kAeraBrandHeight, 310, 95>();
const std::array<uint8_t, kAeraBrandWidth * kAeraBrandHeight> kAboutAccent{};

lv_image_dsc_t Mask(const uint8_t *pixels, uint32_t width, uint32_t height) {
  lv_image_dsc_t image{};
  image.header.magic = LV_IMAGE_HEADER_MAGIC;
  image.header.cf = LV_COLOR_FORMAT_A8;
  image.header.w = width;
  image.header.h = height;
  image.header.stride = width;
  image.data = pixels;
  image.data_size = width * height;
  return image;
}

}  // namespace

const lv_image_dsc_t kAeraLogo = Mask(kLock.data(), 900, 684);
const lv_image_dsc_t kAeraLogoInnerDark = Mask(kLockInner.data(), 900, 684);
const lv_image_dsc_t kAeraLogoInnerLight = Mask(kLockInner.data(), 900, 684);
const lv_image_dsc_t kAeraBrandWhite = Mask(kAbout.data(), kAeraBrandWidth, kAeraBrandHeight);
const lv_image_dsc_t kAeraBrandAccent = Mask(kAboutAccent.data(), kAeraBrandWidth, kAeraBrandHeight);

}  // namespace aeraui::assets
