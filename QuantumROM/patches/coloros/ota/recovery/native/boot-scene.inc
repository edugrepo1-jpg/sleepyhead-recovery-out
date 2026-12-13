#include "scene.hpp"

#include <lvgl.h>

#include "design.hpp"
#include "sleepyhead-art.hpp"
#include "wallpaper.hpp"

namespace aeraui {
namespace {

lv_obj_t *boot_screen = nullptr;

struct BootScene {
  lv_obj_t *image;
  lv_obj_t *title;
  ActionCallback callback;
  void *context;
  bool lightweight;
  bool exiting = false;
};

void Enter(void *pointer, int32_t progress) {
  auto &boot = *static_cast<BootScene *>(pointer);
  if (boot.image != nullptr && !boot.lightweight) {
    lv_obj_set_style_transform_scale(boot.image, 274 - progress / 14, 0);
    lv_obj_set_style_opa(boot.image, 96 + progress * 159 / 255, 0);
  }
  lv_obj_set_style_text_opa(boot.title, progress, 0);
  lv_obj_set_style_translate_y(boot.title, (255 - progress) / (boot.lightweight ? 16 : 9), 0);
}

void Exit(void *pointer, int32_t progress) {
  auto &boot = *static_cast<BootScene *>(pointer);
  lv_obj_set_style_text_opa(boot.title, progress, 0);
}

void Animate(BootScene *boot, lv_anim_exec_xcb_t frame, int from, int to,
             int duration, lv_anim_completed_cb_t complete = nullptr) {
  lv_anim_t animation;
  lv_anim_init(&animation);
  lv_anim_set_var(&animation, boot);
  lv_anim_set_values(&animation, from, to);
  lv_anim_set_duration(&animation, duration);
  lv_anim_set_exec_cb(&animation, frame);
  lv_anim_set_path_cb(&animation, lv_anim_path_ease_out);
  lv_anim_set_user_data(&animation, boot);
  lv_anim_set_completed_cb(&animation, complete);
  lv_anim_start(&animation);
}

}  // namespace

void BuildBootScene(lv_obj_t *screen, ActionCallback callback, void *context) {
  design::Screen(screen);
  lv_obj_set_style_bg_color(screen, design::Color(0x111018), 0);
  lv_obj_set_style_bg_opa(screen, LV_OPA_COVER, 0);
  lv_obj_update_layout(screen);
  lv_obj_t *image = nullptr;
  if (wallpaper::AttachLock(screen, sleepyhead_art::kSplash, 0, {})) {
    image = lv_obj_get_child(screen, 0);
    lv_obj_update_layout(image);
    lv_obj_set_style_transform_pivot_x(image, lv_obj_get_width(image) / 2, 0);
    lv_obj_set_style_transform_pivot_y(image, lv_obj_get_height(image) / 2, 0);
  }
  auto *title = lv_label_create(screen);
  lv_label_set_text(title, "Project Sleepyhead");
  lv_obj_set_style_text_color(title, design::Color(0xf5f2fa), 0);
  const int width = lv_obj_get_width(screen);
  lv_obj_set_style_text_font(title, design::UiFont(
      width >= 720 ? &lv_font_montserrat_48 : &lv_font_montserrat_28), 0);
  const int height = lv_obj_get_height(screen);
  // The baseline follows the original mobile showcase composition.
  if (image != nullptr && width <= height) {
    lv_obj_align(title, LV_ALIGN_TOP_MID, 0, lv_obj_get_y(image) +
                 lv_obj_get_height(image) * 395 / 1000);
  } else {
    lv_obj_align(title, LV_ALIGN_CENTER, 0, image == nullptr ? 0 : height / 8);
  }
  auto *display = lv_obj_get_display(screen);
  const bool lightweight = lv_display_get_render_mode(display) == LV_DISPLAY_RENDER_MODE_DIRECT &&
                           lv_display_get_color_format(display) == LV_COLOR_FORMAT_ARGB8888;
  auto *boot = new BootScene{image, title, callback, context, lightweight};
  boot_screen = screen;
  lv_obj_set_user_data(screen, boot);
  lv_obj_add_event_cb(screen, [](lv_event_t *event) {
    auto *state = static_cast<BootScene *>(lv_event_get_user_data(event));
    if (lv_event_get_target(event) == boot_screen) boot_screen = nullptr;
    lv_anim_delete(state, nullptr);
    delete state;
  }, LV_EVENT_DELETE, boot);
  Enter(boot, 0);
  Animate(boot, Enter, 0, 255, lightweight ? 230 : 780);
}

void CompleteBootScene(lv_obj_t *screen) {
  if (screen == nullptr || screen != boot_screen) return;
  auto *boot = static_cast<BootScene *>(lv_obj_get_user_data(screen));
  if (boot == nullptr || boot->exiting) return;
  boot->exiting = true;
  lv_anim_delete(boot, Enter);
  if (boot->lightweight) {
    if (boot->callback != nullptr) boot->callback(Action::kBootComplete, boot->context);
    return;
  }
  const auto opacity = lv_obj_get_style_text_opa(boot->title, LV_PART_MAIN);
  Animate(boot, Exit, opacity, 0, 200, [](lv_anim_t *animation) {
    auto *state = static_cast<BootScene *>(lv_anim_get_user_data(animation));
    if (state->callback != nullptr) state->callback(Action::kBootComplete, state->context);
  });
}

}  // namespace aeraui
