// Crop the same artwork used at boot around the glass numeral on the site.
void SleepyheadHero(lv_obj_t *screen, int page_width) {
  constexpr int height = 528;
  auto *hero = lv_obj_create(screen);
  Clear(hero);
  lv_obj_set_pos(hero, PageMargin, 192);
  lv_obj_set_size(hero, page_width, height);
  lv_obj_set_style_radius(hero, 64, 0);
  lv_obj_set_style_clip_corner(hero, true, 0);
  lv_obj_set_style_bg_color(hero, Color(0x25214d), 0);
  lv_obj_set_style_bg_opa(hero, LV_OPA_COVER, 0);
  lv_obj_set_style_border_width(hero, 2, 0);
  lv_obj_set_style_border_color(hero, Color(0xcbc6fa), 0);
  lv_obj_set_style_border_opa(hero, LV_OPA_40, 0);

  const WallpaperLayout crop{WallpaperMode::kCustom, 100, 500, 245};
  const bool has_art = wallpaper::AttachLock(hero, sleepyhead_art::kSplash, 0, crop);
  auto *title = Label(hero, "Sleepyhead Recovery", &lv_font_montserrat_48, Color(0xffffff));
  FitLabelToLines(title, page_width - 140, 1,
                  {&lv_font_montserrat_48, &lv_font_montserrat_40,
                   &lv_font_montserrat_36, &lv_font_montserrat_28});
  lv_obj_set_style_text_align(title, LV_TEXT_ALIGN_CENTER, 0);
  if (has_art) {
    lv_obj_align(title, LV_ALIGN_BOTTOM_MID, 0, -30);
  } else {
    lv_obj_center(title);
  }
  MakeDecorationPassThrough(hero);
}

struct Shortcut {
  const char *symbol;
  const char *title;
  const char *detail;
  Action action;
  lv_color_t color;
};

void SleepyheadShortcut(lv_obj_t *screen, int x, int y, int width, int height,
                       const Shortcut &item, ActionCallback callback, void *context) {
  auto *tile = lv_button_create(screen);
  Panel(tile, 52, item.action == Action::kFiles ? IconBackground() : kMainPanel);
  Interactive(tile, kMainSelected);
  lv_obj_set_pos(tile, x, y);
  lv_obj_set_size(tile, width, height);
  OnClick(tile, [=] { callback(item.action, context); });

  auto *plate = lv_obj_create(tile);
  Clear(plate);
  lv_obj_set_pos(plate, 34, 30);
  lv_obj_set_size(plate, 88, 88);
  lv_obj_set_style_radius(plate, 32, 0);
  lv_obj_set_style_bg_color(plate, item.color, 0);
  lv_obj_set_style_bg_opa(plate, LV_OPA_10, 0);
  if (item.action == Action::kTerminal) {
    if (RecoveryThemedHomeIcons()) {
      themed_art::Attach(plate, themed_art::Kind::Tools);
    } else {
      auto *mark = MaterialTerminalIcon(plate, item.color, 144);
      lv_obj_set_style_transform_scale(mark, 136, 0);
      lv_obj_center(mark);
    }
  } else {
    lv_obj_center(Label(plate, item.symbol, &lv_font_montserrat_36, item.color));
  }
  MakeDecorationPassThrough(plate);

  auto *title = Label(tile, item.title, &lv_font_montserrat_40, kText);
  lv_obj_set_pos(title, 34, item.detail ? height - 132 : height - 75);
  FitLabelToLines(title, width - 68, 1,
                  {&lv_font_montserrat_40, &lv_font_montserrat_36, &lv_font_montserrat_32});
  if (item.detail) {
    auto *detail = Label(tile, item.detail, &lv_font_montserrat_28, kMuted);
    lv_obj_set_pos(detail, 34, height - 72);
    FitLabelToLines(detail, width - 68, 1,
                    {&lv_font_montserrat_28, &lv_font_montserrat_24, &lv_font_montserrat_20});
  }
}

void SleepyheadControls(lv_obj_t *screen, int width, ActionCallback callback, void *context) {
  const Shortcut root_tile = root::Enabled()
      ? Shortcut{LV_SYMBOL_SETTINGS, "Root Manager", "KernelSU modules", Action::kRootManager, kViolet}
      : Shortcut{LV_SYMBOL_USB, "ADB Sideload", "Install packages over USB", Action::kSideload, kViolet};
  const std::array<Shortcut, 6> controls{{
    {LV_SYMBOL_DOWNLOAD, "Install", "ZIPs and images", Action::kBrowsePackages, kAccent},
    {LV_SYMBOL_TRASH, "Wipe", "Choose partitions to erase", Action::kWipe, kRed},
    {LV_SYMBOL_REFRESH, "Recovery updates", "Project Sleepyhead catalog", Action::kUpdates, kGreen},
    root_tile,
    {LV_SYMBOL_USB, "PC connection", "Transfer files and mirror", Action::kPcConnection, kCyan},
    {LV_SYMBOL_POWER, "Reboot", "Android, recovery and more", Action::kOpenReboot, kAmber},
  }};
  constexpr int gutter = 30;
  const int column_width = (width - gutter) / 2;
  for (size_t i = 0; i < controls.size(); ++i) {
    SleepyheadShortcut(screen, PageMargin + int(i % 2) * (column_width + gutter),
                       752 + int(i / 2) * 272, column_width, 248, controls[i], callback, context);
  }
  const std::array<Shortcut, 3> apps{{
    {LV_SYMBOL_DIRECTORY, "Files", nullptr, Action::kFiles, kAccent},
    {LV_SYMBOL_DOWNLOAD, "Plugin Manager", nullptr, Action::kPlugins, kViolet},
    {LV_SYMBOL_EDIT, "Terminal", nullptr, Action::kTerminal, kCyan},
  }};
  const int app_width = (width - gutter * 2) / 3;
  for (size_t i = 0; i < apps.size(); ++i) {
    SleepyheadShortcut(screen, PageMargin + int(i) * (app_width + gutter), 1572,
                       app_width, 188, apps[i], callback, context);
  }
}
