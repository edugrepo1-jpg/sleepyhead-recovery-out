#!/usr/bin/env python3
"""Prepare the pinned Android 16 recovery source for one Sleepyhead target."""

import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
import ota_trust

CORE = "1cabc50919d2587ba986f679f946f52963130fc1"
DEVICE = "eb8805d3a76df92aa52b3b96bafcd1a07a06253f"
CLIENT = "aera_remote/client/pc"
MIRROR = "aera_remote/client/index.html"
DESIGN = "aeraui/components/design.hpp"
BOOT = "aeraui/scenes/boot_scene.cpp"
LOGO = "aeraui/components/aera_logo.cpp"
CATALOG = "https://sleepyheadproject.pages.dev/recovery/"
LABELS = {
    "Keep AERA installed": ("Keep Sleepyhead Recovery", "Manter a recuperação Sleepyhead"),
    "Restore the running AERA recovery to both slots after ZIP installs": (
        "Preserve the current recovery during ZIP installation.",
        "Preserva a recuperação atual ao instalar arquivos ZIP."),
    "Only install packages signed by a trusted recovery key": (
        "Check signatures on other ZIPs. Sleepyhead OTA always requires a valid signature.",
        "Verifica a assinatura de outros ZIPs. A OTA do Sleepyhead sempre exige assinatura válida."),
    "Verify existing MD5/SHA-256 files before restoring": (
        "Require a valid checksum for every archive before restoring.",
        "Exige um checksum válido de cada arquivo antes de restaurar."),
}

DARK = {
    "Canvas": "090d16", "Topbar": "0e1422", "Panel": "161d2c", "PanelStrong": "1e273a",
    "PanelPressed": "26334d", "Inset": "0e131e", "Line": "2b364d", "LineBright": "4b638a",
    "Text": "f8fafc", "Muted": "cbd5e1", "MutedStrong": "e2e8f0", "Dim": "94a3b8",
    "MainTop": "19162f", "MainBottom": "101727", "MainCanvas": "101727",
    "MainPanel": "191f31", "MainSheet": "222b41", "MainLine": "343d59",
    "OnAccent": "ffffff", "AccentPressed": "2563eb", "AccentSoft": "172554", "MainSelected": "1e3a8a",
    "Red": "f87171", "Green": "34d399", "Cyan": "38bdf8", "Amber": "fbbf24", "Violet": "a5b4fc",
}
LIGHT = {
    "Canvas": "f4f7fc", "Topbar": "f4f7fc", "Panel": "ffffff", "PanelStrong": "eef4fc",
    "PanelPressed": "e1ecfa", "Inset": "ebf2fc", "Line": "cbd9ec", "LineBright": "8fb2e0",
    "Text": "101726", "Muted": "43536b", "MutedStrong": "1e293b", "Dim": "687a94",
    "MainTop": "f9f6ff", "MainBottom": "e7effa", "MainCanvas": "f4f7fc",
    "MainPanel": "ffffff", "MainSheet": "ffffff", "MainLine": "d5dff0", "OnAccent": "ffffff",
    "Red": "b91c35", "Green": "0d7550", "Cyan": "075e8e", "Amber": "994a0c", "Violet": "5140ae",
}
OLED = {
    "Panel": "0e1118", "PanelStrong": "151a23", "PanelPressed": "202838", "Inset": "080a0f",
    "Line": "2d3544", "LineBright": "506481", "MainPanel": "0e1118",
    "MainSheet": "151a23", "MainLine": "2d3544",
}


def replace_once(source, before, after):
    if source.count(before) != 1:
        raise ValueError(f"Unexpected source anchor: {before[:100]!r}")
    return source.replace(before, after, 1)


def rewrite(path, transform):
    contents = path.read_text(encoding="utf-8")
    path.write_text(transform(contents), encoding="utf-8")


def pin(path, expected):
    revision = subprocess.check_output(["git", "-C", path, "rev-parse", "HEAD"], text=True).strip()
    if revision != expected:
        raise ValueError(f"Unexpected revision for {path}: {revision}")
    status = subprocess.check_output(["git", "-C", path, "status", "--porcelain"], text=True)
    if status:
        raise ValueError(f"Use a clean source checkout: {path}")


def palette(source):
    status_colors = ("Red", "Green", "Cyan", "Amber", "Violet")
    for name in status_colors:
        source = replace_once(source, f"constexpr auto k{name} = ", f"inline lv_color_t k{name} = ")
    source = replace_once(source, "  kLightMode = light;",
                          "  kLightMode = light;\n" + "\n".join(
                              f"  k{name} = Color(light ? 0x{LIGHT[name]} : 0x{DARK[name]});"
                              for name in status_colors))
    light_start = source.index("inline void ApplySurfaceMode")
    dark_start = source.index("  } else {", light_start)
    oled_start = source.index("inline void ApplyAppearanceMode", dark_start)
    end = source.index("inline void ApplySurfaceStyle", oled_start)

    def colors(text, values):
        for name, value in values.items():
            text = re.sub(rf"(k{name}\s*= Color\(0x)[0-9a-f]{{6}}", rf"\g<1>{value}", text)
        return text

    prelude = colors(source[:light_start], DARK | LIGHT)
    prelude = replace_once(prelude, "kDefaultAccentRgb = 0x16c8ff", "kDefaultAccentRgb = 0x1677ff")
    source = (prelude + colors(source[light_start:dark_start], LIGHT)
              + colors(source[dark_start:oled_start], DARK)
              + colors(source[oled_start:end], OLED) + source[end:])
    source = replace_once(source, "  kAccentRgb = rgb;\n  kAccent = Color(rgb);",
                          "  kAccentRgb = rgb;\n"
                          "  if (!IsLightMode() && rgb == kDefaultAccentRgb)\n"
                          "    rgb = kAppearanceMode == 2 ? 0x4da3ff : 0x3b82f6;\n"
                          "  kAccent = Color(rgb);\n"
                          "  kOnAccent = Color(lv_color_luminance(kAccent) >= 150 ? 0x07162b : 0xffffff);")
    source = replace_once(source, "lv_obj_set_style_bg_color(slider, kText, LV_PART_KNOB);",
                          "lv_obj_set_style_bg_color(slider, kOnAccent, LV_PART_KNOB);")
    start = source.index("struct MatteTexture {")
    finish = source.index("inline void Panel(", start)
    return source[:start] + '''inline void MainBackground(lv_obj_t *screen) {
  Screen(screen);
  lv_obj_set_style_bg_image_src(screen, nullptr, 0);
  lv_obj_set_style_bg_grad_dir(screen, LV_GRAD_DIR_NONE, 0);
  if (wallpaper::Attach(screen)) return;
  lv_obj_set_style_bg_color(screen, kMainTop, 0);
  lv_obj_set_style_bg_grad_color(screen, kMainBottom, 0);
  lv_obj_set_style_bg_main_stop(screen, 0, 0);
  lv_obj_set_style_bg_grad_stop(screen, 255, 0);
  if (kAppearanceMode != 2) lv_obj_set_style_bg_grad_dir(screen, LV_GRAD_DIR_VER, 0);
}

''' + (
        source[finish:]
        .replace('int32_t radius = 28', 'int32_t radius = 44')
        .replace('lv_obj_set_style_bg_opa(object, kLightMode ? LV_OPA_80 : LV_OPA_70, 0);',
                 'lv_obj_set_style_bg_opa(object, kLightMode ? 217 : 191, 0);')
        .replace('      lv_obj_set_style_border_opa(object, LV_OPA_50, 0);',
                 '''      lv_obj_set_style_border_color(object, kLightMode ? Color(0xffffff) : kLineBright, 0);
      lv_obj_set_style_border_opa(object, kLightMode ? LV_OPA_90 : LV_OPA_40, 0);
      lv_obj_set_style_shadow_color(object, kLightMode ? Color(0x757db0) : Color(0x000000), 0);
      lv_obj_set_style_shadow_width(object, 18, 0);
      lv_obj_set_style_shadow_offset_y(object, 6, 0);
      lv_obj_set_style_shadow_opa(object, kLightMode ? LV_OPA_10 : LV_OPA_20, 0);''')
        .replace('lv_obj_set_style_blur_radius(object, 16, 0);',
                 'lv_obj_set_style_blur_radius(object, 22, 0);')
        .replace('lv_obj_set_style_radius(object, 24, 0);',
                 'lv_obj_set_style_radius(object, LV_RADIUS_CIRCLE, 0);')
        .replace('lv_obj_set_style_transform_scale(object, 253, LV_STATE_PRESSED);',
                 'lv_obj_set_style_transform_scale(object, 248, LV_STATE_PRESSED);')
        .replace('lv_anim_set_duration(&move, 280);',
                 'lv_anim_set_duration(&move, 300);')
        .replace('lv_anim_set_path_cb(&move, lv_anim_path_ease_out);',
                 'lv_anim_set_path_cb(&move, lv_anim_path_overshoot);')
    )


def web_brand(source):
    source = replace_once(source, "<title>AERA PC Connection</title>", "<title>Project Sleepyhead · Recovery</title>")
    source = replace_once(source, '<span class="wordmark">AERA</span>',
                          '<span class="wordmark">Project Sleepyhead</span>')
    source = source.replace("'AERA Recovery'", "'Project Sleepyhead Recovery'")
    source = source.replace('>AERA Recovery<', '>Project Sleepyhead Recovery<')
    source = source.replace('title="AERA recovery terminal"', 'title="Sleepyhead recovery terminal"')
    base = (HERE / "workspace.css").read_text(encoding="utf-8")
    return replace_once(source, "</head>", "<style>\n" + base + "</style>\n</head>")


def mirror_brand(source):
    source = replace_once(source, "<title>AERA Remote</title>", "<title>Sleepyhead · Espelhamento</title>")
    source = replace_once(source, '<span class="a">A</span><span class="title">AERA REMOTE</span>',
                          '<span class="a" aria-hidden="true">☾</span><span class="title">Project Sleepyhead</span>')
    source = source.replace('alt="Live AERA display"', 'alt="Sleepyhead recovery screen"')
    source = source.replace("Pair with AERA", "Pair with Sleepyhead")
    source = source.replace("#0b0e12", "#090d16").replace("#23d4e7", "#3b82f6")
    source = source.replace("#1b2630", "#26334d").replace("#171c22", "#161d2c")
    return source


def browser_runtime(source):
    source = replace_once(
        source, '    plugins::Plugin plugin; std::string error;\n    if (!plugins::ResolvePayload("browser",',
        '    if (access("/dev/kgsl-3d0", F_OK) != 0) {\n'
        '      state.error = "O motor do navegador ainda precisa de suporte à GPU Mali neste aparelho.";\n'
        '      return;\n'
        '    }\n'
        '    plugins::Plugin plugin; std::string error;\n    if (!plugins::ResolvePayload("browser",')
    return source.replace("Install AERA Browser from Plugin Manager first.",
                          "Install the browser from Plugin Manager first.")


def legacy_zip_gate(source):
    source = replace_once(source, '#include "twinstall/verifier.h"',
                          '#include "twinstall/verifier.h"\n#include "sleepyhead-ota-package.hpp"')
    archive_open = r'''    ZipArchiveHandle Zip = package->GetZipArchiveHandle();
    if (!Zip) {
      set_miui_install_status(OTA_CORRUPT, true);
      gui_err("zip_corrupt=Zip file is corrupt!");
      return INSTALL_CORRUPT;
    }
'''
    source = replace_once(source, archive_open, "")
    before = "\tif (zip_verify) {\n\t\tgui_msg(\"verify_zip_sig=Verifying zip signature...\");"
    after = archive_open + r'''    ZipEntry64 descriptor;
    const bool has_descriptor = FindEntry(Zip, sleepyhead::kDescriptor, &descriptor) == 0;
    const bool sleepyhead_ota = has_descriptor || sleepyhead::IsManagedPath(path);
    if (sleepyhead_ota || zip_verify) {
        gui_msg("verify_zip_sig=Verifying zip signature...");'''
    source = replace_once(source, before, after)
    source = replace_once(source, '\t\tstatic constexpr const char* CERTIFICATE_ZIP_FILE = "/system/etc/security/otacerts.zip";',
                          '\t\tconst char* CERTIFICATE_ZIP_FILE = sleepyhead_ota ? sleepyhead::kTrustArchive'
                          ' : "/system/etc/security/otacerts.zip";')
    source = replace_once(source, "\t\tif (loaded_keys.empty()) {",
                          "\t\tif (loaded_keys.empty() || (sleepyhead_ota && loaded_keys.size() != 1)) {")
    package_detection = "\tconst bool aera_recovery_package = IsAeraRecoveryPackage(Zip);"
    source = replace_once(source, package_detection,
                          '''    if (sleepyhead_ota && (!has_descriptor || !sleepyhead::CheckOtaTarget(Zip, descriptor))) {
      set_miui_install_status(OTA_CORRUPT, true);
      gui_err("Sleepyhead OTA requires the exact Galaxy model and a valid build descriptor.");
      return INSTALL_CORRUPT;
    }
    if (sleepyhead_ota) DataManager::SetValue(AERA_ZIP_INSTALLER_CODE, 0);
''' + package_detection)
    source = replace_once(source, 'run_rom_scripts = ((DataManager::GetIntValue(AERA_ZIP_INSTALLER_CODE)',
                          'run_rom_scripts = !sleepyhead_ota && ((DataManager::GetIntValue(AERA_ZIP_INSTALLER_CODE)')
    source = replace_once(source, 'run_rom_scripts = true;', 'run_rom_scripts = !sleepyhead_ota;')
    source = replace_once(source, 'if (DataManager::GetIntValue(AERA_ZIP_INSTALLER_CODE) != 0) // just flashed a ROM',
                          'if (!sleepyhead_ota && ret_val == INSTALL_SUCCESS &&\n'
                          '       DataManager::GetIntValue(AERA_ZIP_INSTALLER_CODE) != 0)')
    source = replace_once(source, 'if (run_rom_scripts && TWFunc::Path_Exists(AERA_POST_ROM_FLASH_SCRIPT))',
                          'if (ret_val == INSTALL_SUCCESS && run_rom_scripts && TWFunc::Path_Exists(AERA_POST_ROM_FLASH_SCRIPT))')
    source = replace_once(source,
                          "static int Prepare_Update_Binary(const char *path, ZipArchiveHandle Zip) {",
                          "static int Prepare_Update_Binary(const char *path, ZipArchiveHandle Zip, bool project_ota) {")
    source = replace_once(source, "int Fox_Ret = Fox_Prepare_Update_Binary(path, Zip);",
                          "int Fox_Ret = project_ota ? INSTALL_SUCCESS : Fox_Prepare_Update_Binary(path, Zip);")
    source = replace_once(source, "ret_val = Prepare_Update_Binary(path, Zip);",
                          "ret_val = Prepare_Update_Binary(path, Zip, sleepyhead_ota);")
    return replace_once(source, "if (Fox_Skip_OTA()) // yes", "if (sleepyhead_ota || Fox_Skip_OTA())")


def installer_safety(source):
    begin = source.index("static int Install_Theme(")
    end = source.index("static int Prepare_Update_Binary(", begin)
    source = source[:begin] + '''static int Install_Theme(const char*, ZipArchiveHandle) {
  gui_err("Legacy XML themes are unsupported by Sleepyhead Recovery.");
  return INSTALL_ERROR;
}

''' + source[end:]
    source = replace_once(source, 'int ret_val, pipe_fd[2], status, zip_verify;',
                          'int ret_val, pipe_fd[2], status = 0, zip_verify = 1;')
    source = replace_once(source, "\tpipe(pipe_fd);", '''\tif (pipe(pipe_fd) != 0) {
\t\tLOGERR("Could not open the updater pipe: %s\\n", strerror(errno));
\t\treturn INSTALL_ERROR;
\t}''')
    source = replace_once(source, "\tpid_t pid = fork();\n\tif (pid == 0) {",
                          '''\tchild_data = fdopen(pipe_fd[0], "r");
\tif (child_data == nullptr) {
\t\tclose(pipe_fd[0]);
\t\tclose(pipe_fd[1]);
\t\treturn INSTALL_ERROR;
\t}
\tpid_t pid = fork();
\tif (pid < 0) {
\t\tfclose(child_data);
\t\tclose(pipe_fd[1]);
\t\treturn INSTALL_ERROR;
\t}
\tif (pid == 0) {''')
    source = replace_once(source, '\tchild_data = fdopen(pipe_fd[0], "r");\n\twhile',
                          "\twhile")
    source = replace_once(source, 'float fraction_float = strtof(fraction_char, NULL);\n\t\t\tint seconds_float',
                          'if (fraction_char == nullptr || seconds_char == nullptr) continue;\n'
                          '\t\t\tfloat fraction_float = strtof(fraction_char, NULL);\n\t\t\tint seconds_float')
    source = replace_once(source, 'float fraction_float = strtof(fraction_char, NULL);\n\t\t\tDataManager::_SetProgress',
                          'if (fraction_char == nullptr) continue;\n'
                          '\t\t\tfloat fraction_float = strtof(fraction_char, NULL);\n\t\t\tDataManager::_SetProgress')
    return replace_once(source, "  \tif (WEXITSTATUS (status) == TW_ERROR_WRONG_DEVICE)",
                        "\tif (WIFEXITED(status) && WEXITSTATUS(status) == TW_ERROR_WRONG_DEVICE)")


def verified_package(source):
    source = replace_once(source, '#include "twinstall/verifier.h"',
                          '#include "twinstall/verifier.h"\n#include "sleepyhead-ota-package.hpp"')
    source = replace_once(source, "static int really_install_package(",
                          "static bool VerifyPackage(Package* package, bool require_descriptor);\n\n"
                          "static int really_install_package(")
    source = replace_once(source, "if (!verify_package(package.get())) {",
                          "if (!VerifyPackage(package.get(), sleepyhead::IsManagedPath(path))) {")
    source = replace_once(source, "bool verify_package(Package* package) {",
                          "static bool VerifyPackage(Package* package, bool require_descriptor) {")
    source = replace_once(source, '  static constexpr const char* CERTIFICATE_ZIP_FILE = "/system/etc/security/otacerts.zip";',
                          '  ZipEntry64 descriptor;\n'
                          '  const auto archive = package->GetZipArchiveHandle();\n'
                          '  const bool has_descriptor = archive && FindEntry(archive, sleepyhead::kDescriptor, &descriptor) == 0;\n'
                          '  const bool managed = require_descriptor || has_descriptor;\n'
                          '  const char* CERTIFICATE_ZIP_FILE = managed ? sleepyhead::kTrustArchive : '
                          '"/system/etc/security/otacerts.zip";')
    source = replace_once(source, '  if (loaded_keys.empty()) {',
                          '  if (loaded_keys.empty() || (managed && loaded_keys.size() != 1)) {')
    source = replace_once(source, "  //   return false;\n  }\n  return true;",
                        '    return false;\n'
                        '  }\n'
                        '  if (managed && (!has_descriptor || !sleepyhead::CheckOtaTarget(archive, descriptor))) {\n'
                        '    LOG(ERROR) << "Sleepyhead OTA model or build descriptor does not match";\n'
                        '    return false;\n'
                        '  }\n'
                        '  return true;')
    return source + (
        "\nbool verify_package(Package* package) {\n"
        "  return VerifyPackage(package, false);\n"
        "}\n")


def ota_startup_args(source):
    source = replace_once(source, '#include "startupArgs.hpp"',
                          '#include "startupArgs.hpp"\n#include "sleepyhead-ota-handoff.hpp"')
    return replace_once(source, '\tint index;\n', '''	// Managed OTAs are handled by the native installer, before the interactive menu.
	bool managed = false;
	for (const auto& argument : args) {
		const std::string_view value(argument);
		if (value.substr(0, sleepyhead::kUpdateArgument.size()) != sleepyhead::kUpdateArgument) continue;
		const auto path = value.substr(sleepyhead::kUpdateArgument.size());
		if (path.substr(0, sleepyhead::kStagedOtaDirectory.size()) != sleepyhead::kStagedOtaDirectory) continue;
		if (managed || !sleepyhead::IsStagedOtaPath(path)) {
			managed_ota_path.clear();
			LOGERR("Sleepyhead OTA refused an invalid or duplicate startup argument\\n");
			return;
		}
		managed_ota_path = path;
		managed = true;
	}
	if (managed) {
		LOGINFO("Sleepyhead OTA received a managed startup package\\n");
		return;
	}
	int index;
''')


def ota_startup_recovery(source):
    source = replace_once(source, '#include "startupArgs.hpp"',
                          '#include "startupArgs.hpp"\n#include "sleepyhead-ota-handoff.hpp"'
                          '\n#include "twinstall.h"\n#include "twinstall/install.h"')
    source = replace_once(source, 'bool skip_decryption, bool soft_switch) {',
                          'bool skip_decryption, bool soft_switch, const std::string& managed_ota_path) {')
    source = replace_once(source, '\tDecrypt_Page(skip_decryption, datamedia);',
                          '\tDecrypt_Page(skip_decryption || !managed_ota_path.empty(), datamedia);')
    source = replace_once(source, '\t// Run any outstanding OpenRecoveryScript\n', '''	if (!managed_ota_path.empty()) {
		struct stat package_info{};
		char* canonical = realpath(managed_ota_path.c_str(), nullptr);
		const bool valid = sleepyhead::IsStagedOtaPath(managed_ota_path) && canonical != nullptr &&
		    managed_ota_path == canonical && lstat(canonical, &package_info) == 0 &&
		    S_ISREG(package_info.st_mode) && package_info.st_uid == 1000 &&
		    (package_info.st_mode & 0777) == 0600;
		free(canonical);
		if (!valid) {
			LOGERR("Sleepyhead OTA staged package is unavailable or has unexpected ownership\\n");
		} else {
			int wipe_cache = 0;
			LOGINFO("Sleepyhead OTA starting signed installation at boot\\n");
			const int status = TWinstall_zip(managed_ota_path.c_str(), &wipe_cache);
			LOGINFO("Sleepyhead OTA installation result: %d\\n", status);
			TWFunc::Update_Log_File();
			if (status == INSTALL_SUCCESS) TWFunc::tw_reboot(rb_system);
		}
	}

	// Run any outstanding OpenRecoveryScript
''')
    source = replace_once(source, '\tif ((DataManager::GetIntValue(TW_IS_ENCRYPTED) == 0 || skip_decryption',
                          '\tif (managed_ota_path.empty() && (DataManager::GetIntValue(TW_IS_ENCRYPTED) == 0 || skip_decryption')
    return replace_once(source, '\t\t\tstartup.Get_Aera_Soft_Switch());',
                        '\t\t\tstartup.Get_Aera_Soft_Switch(), startup.managed_ota_path);')


def inherited_scene(original, filename):
    return original.split("#include", 1)[0] + (HERE / filename).read_text(encoding="utf-8")


def home_scene(source):
    source = replace_once(source, '#include "desktop_icon.hpp"',
                          '#include "desktop_icon.hpp"\n#include "sleepyhead-art.hpp"\n'
                          '#include "root/root_manager.hpp"')
    source = replace_once(source, '}  // namespace\n\nvoid BuildHomeAppearancePreview',
                          (HERE / "home-hero.inc").read_text(encoding="utf-8")
                          + '\n}  // namespace\n\nvoid BuildHomeAppearancePreview')
    source = replace_once(source,
                          '  Header(screen, "Home", "Your recovery apps, files and extensions.", callback, context);',
                          '''  const bool portrait_hero = !Landscape(screen) && lv_obj_get_height(screen) >= 2800;
  if (portrait_hero) {
    MainBackground(screen);
    AttachStatusBar(screen, callback, context, StatusBarAction::kNone, true);
    SleepyheadHero(screen, PageWidth(screen));
  } else {
    Header(screen, "Home", "Your recovery apps, files and extensions.", callback, context);
  }''')
    start = source.index('  const int page_width = PageWidth(screen);\n  const int app_card_width')
    end = source.index('  auto *extensions = Label(screen, "INSTALLED PLUGINS"', start)
    fallback = "\n".join("  " + line if line else line for line in source[start:end].splitlines()[1:])
    source = source[:start] + '''  const int page_width = PageWidth(screen);
  if (portrait_hero) {
    SleepyheadControls(screen, page_width, callback, context);
  } else {
''' + fallback + '\n  }\n  const int plugins_top = portrait_hero ? 1856 : 1378;\n' + source[end:]
    for before, after in (
        ("extensions, 80, 1320", "extensions, 80, plugins_top - 58"),
        ("64, 1378, page_width", "64, plugins_top, page_width"),
        ("empty, 64, 1378", "empty, 64, plugins_top"),
    ):
        source = replace_once(source, before, after)
    source = replace_once(source, '  const int grid_height = grid_columns == 5 ? 1320 : 1050;',
                          '''  const int dock_top = lv_obj_get_height(screen) - NavigationHeight(screen);
  const int available_height = dock_top - plugins_top - 64;
  const int grid_height = std::clamp(available_height, 1, grid_columns == 5 ? 1320 : 1050);''')
    source = source.replace('"Build AERA your way"', '"No plugins installed"')
    source = source.replace(
        '"Install the browser now. Audio and GPU extensions can follow without growing recovery.img."',
        '"Browse the Plugin Manager to add features to the recovery."')
    return source.replace('"Run recovery commands in the built-in AERA shell."',
                          '"Run recovery commands in the built-in shell."')


def preferences(source):
    source = source.replace("0x16c8ff", "0x1677ff").replace('"16c8ff"', '"1677ff"')
    source = replace_once(source, "if (stored.empty()) return SurfaceStyle::kSolid;",
                          "if (stored.empty()) return SurfaceStyle::kFrosted;")
    source = replace_once(source, '  return theme == "light" ? AppearanceMode::kLight',
                          '  return theme.empty() || theme == "light" ? AppearanceMode::kLight')
    source = replace_once(source, '  preferences.theme = "graphite";\n  preferences.surface_style = 0;',
                          '  preferences.theme = "light";\n  preferences.surface_style = 1;')
    return replace_once(source, '    preferences.theme = "graphite";',
                        '    preferences.theme = "light";')


def root_slots(source):
    source = replace_once(source, '  std::string slot = "a";',
                          '  const bool has_slots = !RecoverySlot().empty();\n  std::string slot;')
    source = replace_once(source, '  const std::string slot = state->slot.empty() ? device.slot : state->slot;',
                          '  const std::string slot = !state->has_slots ? "" :\n'
                          '      state->slot.empty() ? device.slot : state->slot;')
    source = re.sub(r'(?m)^(\s*)root::PatchInfo patch = root::InspectSlot\(slot\);$',
                    r'\1root::PatchInfo patch;\n\1if (state->has_slots) patch = root::InspectSlot(slot);',
                    source)
    source = replace_once(source, 'const std::string slot = device.slot;',
                          'const std::string slot = state->has_slots ? device.slot : "";')
    source = replace_once(source, '  detail += i18n::Format(" • active slot _%s", state->device.slot.c_str());',
                          '  if (state->has_slots)\n'
                          '    detail += i18n::Format(" • active slot _%s", state->device.slot.c_str());')
    source = replace_once(source, '  auto *slot_title = Label(state->list, "TARGET SLOT",',
                          '  auto *slot_title = Label(state->list,\n'
                          '      state->has_slots ? "TARGET SLOT" : "This device has no A/B boot slots.",')
    source = replace_once(source, '    StyleRootButton(state->slot_buttons[i]);',
                          '    StyleRootButton(state->slot_buttons[i]);\n'
                          '    if (!state->has_slots) lv_obj_add_flag(state->slot_buttons[i], LV_OBJ_FLAG_HIDDEN);')
    source = replace_once(source, '          state->slot = slot;\n          state->patch = root::InspectSlot(slot);',
                          '          if (!state->has_slots) return;\n'
                          '          state->slot = slot;\n          state->patch = root::InspectSlot(slot);')
    source = replace_once(source, '  const bool supported = state->device.ksud_available',
                          '  const bool supported = state->has_slots && state->device.ksud_available')
    source = replace_once(source, '  i18n::BindLabel(state->patch_status, patch_status.c_str());',
                          '  i18n::BindLabel(state->patch_status, state->has_slots ? patch_status.c_str()\n'
                          '                  : "Root image patching is unavailable on this device.");')
    source = replace_once(source, '  if (!state->device.kmi_supported || !state->device.init_boot_available ||',
                          '  if (!state->has_slots || !state->device.kmi_supported || !state->device.init_boot_available ||')
    source = replace_once(source, 'void ConfirmRollback(RootUi *state) {',
                          'void ConfirmRollback(RootUi *state) {\n  if (!state->has_slots) return;')
    source = replace_once(source, '  if ((!state->patch.patched && !state->patch.aera_verified) || !state->device.storage_ready)',
                          '  if (!state->has_slots || (!state->patch.patched && !state->patch.aera_verified) ||\n'
                          '      !state->device.storage_ready)')
    source = replace_once(source, '  const auto release = root::CachedRelease(state->provider);\n'
                          '  if (release.available && release.kmi == state->device.kmi)',
                          '  const auto release = root::CachedRelease(state->provider);\n'
                          '  if (state->has_slots && release.available && release.kmi == state->device.kmi)')
    source = replace_once(source, '  StyleRootButton(state->refresh_release_button);',
                          '  StyleRootButton(state->refresh_release_button);\n'
                          '  if (!state->has_slots)\n'
                          '    lv_obj_add_flag(state->refresh_release_button, LV_OBJ_FLAG_HIDDEN);')
    for control in ("patch_button", "rollback_button"):
        original = f"  StyleRootButton(state->{control});"
        source = replace_once(source, original, original +
                              f"\n  if (!state->has_slots) lv_obj_add_flag(state->{control}, LV_OBJ_FLAG_HIDDEN);")
    return source


def recovery_update_scene(source):
    source = source.replace("AERA recovery releases", "Project Sleepyhead releases").replace(
        "AERA is up to date", "Recovery is up to date")
    return replace_once(source, '''    case update::Phase::kUpToDate:
      status = snapshot.CanDownload()''',
                        '''    case update::Phase::kUpToDate:
      if (snapshot.release.build_time == 0) {
        status = "No recovery release published for this channel";
        break;
      }
      status = snapshot.CanDownload()''')


def backend_safety(source):
    source = replace_once(source, '''    if (restore_fastboot) {
      property_set("sys.usb.config", "none");
      usleep(300000);
    }''', '''    if (restore_fastboot) {
      constexpr auto timeout = std::chrono::seconds(10);
      if (!android::base::SetProperty("sys.usb.config", "none") ||
          !android::base::WaitForProperty("sys.usb.state", "none", timeout) ||
          !android::base::WaitForProperty("init.svc.fastbootd", "stopped", timeout)) {
        android::base::SetProperty("sys.usb.config", "fastboot");
        gui_err("Could not stop fastbootd. Data was not formatted.");
        return 1;
      }
    }''')
    source = replace_once(source, '    if (restore_fastboot) property_set("sys.usb.config", "fastboot");',
                          '''    if (restore_fastboot &&
        (!android::base::SetProperty("sys.usb.config", "fastboot") ||
         !android::base::WaitForProperty("sys.usb.state", "fastboot", std::chrono::seconds(10)))) {
      gui_err("Could not restart fastboot USB. Check the formatting status before retrying.");
      return 1;
    }''')
    source = replace_once(source, '      if (backup_name.empty()) {',
                          '      if (backup_name.empty() || backup_name == "0") {')
    source = replace_once(source, '    if (native.name.empty() || !lstat(folder.c_str(), &exists))',
                          '    if (native.name.empty() || native.name == "0" || !lstat(folder.c_str(), &exists))')
    source = replace_once(source, "  return status;\n}\n\nbool RecoveryPrepareSideload()",
                          "  status.can_cancel = AdbSideloadCanCancel();\n"
                          "  return status;\n}\n\nbool RecoveryPrepareSideload()")
    return replace_once(source, '''  if (!gSideloadActive.load(std::memory_order_acquire)) return false;
  gSideloadCancelRequested.store(true, std::memory_order_release);
  return CancelAdbSideload();''', '''  if (!gSideloadActive.load(std::memory_order_acquire) || !CancelAdbSideload()) return false;
  gSideloadCancelRequested.store(true, std::memory_order_release);
  return true;''')


def preserve_sideload_signal_policy(source):
    # Recovery ignores SIGPIPE because an ADB client disconnects when USB
    # changes modes. A completed sideload must preserve that process policy.
    source = replace_once(source, "  signal(SIGPIPE, SIG_IGN);\n", "")
    return replace_once(source, "  signal(SIGPIPE, SIG_DFL);\n", "")


def lock_brand(source):
    source = replace_once(source, '#include "scene.hpp"', '#include "scene.hpp"\n#include "sleepyhead-art.hpp"')
    source = replace_once(source, """  if(!s->theme.wallpaper.empty()||s->theme.blur||wallpaper::Active()) {
    lv_obj_clean(bg);
    lv_obj_set_style_bg_color(bg,kMainCanvas,0);lv_obj_set_style_bg_opa(bg,LV_OPA_COVER,0);
    wallpaper::AttachLock(bg,s->theme.wallpaper,s->theme.blur,s->theme.wallpaper_layout);
  }""", """  const bool sleepyhead_background = !ambient && s->theme.wallpaper.empty();
  if (!ambient) {
    const std::string image = sleepyhead_background
        ? std::string(sleepyhead_art::kSplash) : s->theme.wallpaper;
    if (wallpaper::AttachLock(bg, image, s->theme.blur, s->theme.wallpaper_layout)) {
      lv_obj_set_style_bg_color(bg, kMainCanvas, 0);
      lv_obj_set_style_bg_opa(bg, LV_OPA_COVER, 0);
    }
  }""")
    source = replace_once(source, """  if(ambient)lv_obj_set_style_opa(content,LV_OPA_40,0);
  auto *group=lv_obj_create(content);""", """  if(ambient)lv_obj_set_style_opa(content,LV_OPA_40,0);
  if (!ambient) {
    auto *brand = Text(s, content, "Project Sleepyhead", 40, lv_color_white());
    const int brand_bottom = s->credential_required
        ? (s->landscape ? 247 : 375) : (s->landscape ? 24 : 108);
    lv_obj_align(brand, LV_ALIGN_BOTTOM_MID, 0, -Px(s, brand_bottom));
    lv_obj_set_style_text_letter_space(brand, Px(s, 2), 0);
    lv_obj_remove_flag(brand, LV_OBJ_FLAG_CLICKABLE);
  }
  auto *group=lv_obj_create(content);""")
    source = replace_once(source,
                          "  if(s->knob) lv_obj_set_x(s->knob,s->offset);",
                          """  if (s->knob) lv_obj_set_x(s->knob, Px(s, 10) + s->offset);
  if (s->hint && s->travel > 0) {
    lv_obj_set_style_text_opa(s->hint, LV_OPA_COVER - LV_OPA_80 * s->offset / s->travel, 0);
  }""")
    source = replace_once(source, "void SwipeFeedback(LockState *s,int distance,bool animate=false) {", """void AnimateLockKnob(void *state, int32_t offset) {
  SetOffset(static_cast<LockState *>(state), offset);
}

void SettleLockKnob(LockState *state, int target) {
  if (!state->knob || state->offset == target) return;
  if (!state->theme.animation) {
    SetOffset(state, target);
    return;
  }
  lv_anim_t animation;
  lv_anim_init(&animation);
  lv_anim_set_var(&animation, state);
  lv_anim_set_exec_cb(&animation, AnimateLockKnob);
  lv_anim_set_values(&animation, state->offset, target);
  lv_anim_set_duration(&animation, 120);
  lv_anim_set_path_cb(&animation, lv_anim_path_ease_out);
  lv_anim_start(&animation);
}

void SwipeFeedback(LockState *s,int distance,bool animate=false) {""")
    source = replace_once(source, """  if(swipe) {
    lv_anim_t a;lv_anim_init(&a);lv_anim_set_var(&a,s->root);""", """  auto *display = lv_obj_get_display(s->root);
  const bool software = lv_display_get_render_mode(display) == LV_DISPLAY_RENDER_MODE_DIRECT &&
                        lv_display_get_color_format(display) == LV_COLOR_FORMAT_ARGB8888;
  unsigned int duration = 1;
  if (swipe && s->theme.animation && !software) {
    duration = 250;
    lv_anim_t a;lv_anim_init(&a);lv_anim_set_var(&a,s->root);""")
    source = replace_once(source, """  } else if(s->theme.animation==1) lv_obj_fade_out(s->root,200,0);
  auto *timer""", """  } else if (s->theme.animation == 1 && !software) {
    duration = 220;
    lv_obj_fade_out(s->root, 200, 0);
  } else if (s->theme.animation && s->knob) {
    duration = 125;
    SettleLockKnob(s, s->travel);
  }
  auto *timer""")
    source = replace_once(source, "},swipe?250:s->theme.animation?220:1,s);", "},duration,s);")
    source = replace_once(source, """  if(code==LV_EVENT_PRESSED) {
    s->origin=p.x;""", """  if(code==LV_EVENT_PRESSED) {
    lv_anim_delete(s, AnimateLockKnob);
    SetOffset(s, 0);
    s->origin=p.x;""")
    source = replace_once(source, "      SetOffset(s,0);HoldFeedback(s,-1);",
                          "      SettleLockKnob(s, 0);HoldFeedback(s,-1);")
    source = replace_once(source, "    if(s->timer)lv_timer_delete(s->timer);",
                          "    lv_anim_delete(s, AnimateLockKnob);\n    if(s->timer)lv_timer_delete(s->timer);")
    source = replace_once(source, """    const int sw=std::min(s->w-Px(s,180),Px(s,1000)),sh=Px(s,136);
    lv_obj_set_size(slider,sw,sh);lv_obj_align(slider,LV_ALIGN_BOTTOM_MID,0,-Px(s,s->landscape?90:210));
    lv_obj_set_style_radius(slider,sh/2,0);lv_obj_set_style_bg_color(slider,Color(0x202328),0);
    lv_obj_set_style_bg_opa(slider,s->theme.minimal?LV_OPA_TRANSP:LV_OPA_90,0);""", """    const int sw = std::min(s->w - Px(s, 180), Px(s, 960));
    const int sh = Px(s, 144);
    lv_obj_set_size(slider, sw, sh);
    lv_obj_align(slider, LV_ALIGN_BOTTOM_MID, 0, -Px(s, s->landscape ? 90 : 210));
    lv_obj_set_style_radius(slider, LV_RADIUS_CIRCLE, 0);
    lv_obj_set_style_bg_color(slider, Color(0x596179), 0);
    lv_obj_set_style_bg_grad_color(slider, Color(0x191c30), 0);
    lv_obj_set_style_bg_grad_dir(slider, LV_GRAD_DIR_VER, 0);
    lv_obj_set_style_bg_opa(slider, s->theme.minimal ? LV_OPA_TRANSP : LV_OPA_60, 0);
    if (!s->theme.minimal) {
      lv_obj_set_style_border_color(slider, lv_color_white(), 0);
      lv_obj_set_style_border_width(slider, Px(s, 2), 0);
      lv_obj_set_style_border_opa(slider, LV_OPA_40, 0);
      lv_obj_set_style_pad_all(slider, 0, 0);
      lv_obj_set_style_shadow_width(slider, Px(s, 18), 0);
      lv_obj_set_style_shadow_offset_y(slider, Px(s, 8), 0);
      lv_obj_set_style_shadow_opa(slider, LV_OPA_40, 0);
    }""")
    return replace_once(source, """      s->travel=sw-sh;
      s->knob=lv_obj_create(slider);Clear(s->knob);lv_obj_set_size(s->knob,sh,sh);
      lv_obj_set_style_radius(s->knob,sh/2,0);lv_obj_set_style_bg_color(s->knob,kAccent,0);
      lv_obj_set_style_bg_opa(s->knob,s->theme.minimal?LV_OPA_TRANSP:LV_OPA_COVER,0);
      auto *arrow=Label(s->knob,LV_SYMBOL_RIGHT,
          UiFont(preview ? &lv_font_montserrat_16 : &lv_font_montserrat_32),kOnAccent);""", """      const int inset = Px(s, 10);
      const int diameter = sh - 2 * inset;
      s->travel = sw - sh;
      s->knob = lv_obj_create(slider);
      Clear(s->knob);
      lv_obj_set_size(s->knob, diameter, diameter);
      lv_obj_set_pos(s->knob, inset, inset);
      lv_obj_set_style_radius(s->knob, LV_RADIUS_CIRCLE, 0);
      lv_obj_set_style_bg_color(s->knob, Color(0xE0E6FF), 0);
      lv_obj_set_style_bg_grad_color(s->knob, Color(0x929DB9), 0);
      lv_obj_set_style_bg_grad_dir(s->knob, LV_GRAD_DIR_VER, 0);
      lv_obj_set_style_bg_opa(s->knob, s->theme.minimal ? LV_OPA_TRANSP : LV_OPA_90, 0);
      if (!s->theme.minimal) {
        lv_obj_set_style_border_color(s->knob, lv_color_white(), 0);
        lv_obj_set_style_border_width(s->knob, Px(s, 2), 0);
        lv_obj_set_style_border_opa(s->knob, LV_OPA_70, 0);
      }
      auto *arrow = Label(s->knob, LV_SYMBOL_RIGHT,
          UiFont(preview ? &lv_font_montserrat_16 : &lv_font_montserrat_32),
          s->theme.minimal ? lv_color_white() : Color(0x24273A));""")


def adb_sideload(source):
    source = replace_once(source, '#include "twinstall/adb_install.h"',
                          '#include "twinstall/adb_install.h"\n#include "sleepyhead-sideload-phase.hpp"')
    source = replace_once(source, '#include "twinstall/wipe_data.h"', '#include "partitions.hpp"')
    source = replace_once(source, "std::atomic<bool> sideload_cancel_requested{false};",
                          "static sleepyhead::SideloadPhase sideload_phase;\n\n"
                          "bool AdbSideloadCanCancel() { return sideload_phase.CanCancel(); }")
    reset = "sideload_cancel_requested.store(false, std::memory_order_release);"
    source = replace_once(source, f"  {reset}\n  return true;",
                          "  sideload_phase.Reset();\n  return true;")
    source = source.replace(reset, "sideload_phase.Finish();")
    source = replace_once(source, "const SideloadProgressCallback& progress_callback) {\n\n  // Save the usb state",
                          "const SideloadProgressCallback& progress_callback) {\n"
                          "  sideload_phase.BeginSession();\n\n  // Save the usb state")
    source = replace_once(source, "sideload_cancel_requested.store(true, std::memory_order_release);",
                          "if (!sideload_phase.TryCancel()) return false;")
    source = replace_once(source, "sideload_cancel_requested.load(std::memory_order_acquire)",
                          "sideload_phase.Cancelled()")
    source = replace_once(source, "  return errno == ESRCH;", '''  if (errno != ESRCH) PLOG(ERROR) << "Could not stop minadbd";
  return true;''')
    source = replace_once(source, '    PLOG(ERROR) << "i: " << i;',
                          '''    if (sideload_phase.Cancelled()) {
      should_continue = false;
      break;
    }''')
    return replace_once(source, '''    int dummy = 0;
    *result = TWinstall_zip(FUSE_SIDELOAD_HOST_PATHNAME, &dummy);
    Fox_Post_Zip_Install(*result);''', '''    if (!sideload_phase.TryStartInstall()) {
      should_continue = false;
      break;
    }
    int wipe_cache = 0;
    *result = TWinstall_zip(FUSE_SIDELOAD_HOST_PATHNAME, &wipe_cache);
    Fox_Post_Zip_Install(*result);
    if (*result == INSTALL_SUCCESS && wipe_cache != 0 && !PartitionManager.Wipe_By_Path("/cache"))
      *result = INSTALL_ERROR;''')


def sideload_script(source):
    begin = source.index('gui_msg("start_sideload=Starting ADB sideload feature...");')
    start = source.index('} else if (TWinstall_zip(FUSE_SIDELOAD_HOST_PATHNAME, &wipe_cache) == 0)', begin)
    end = source.index("\n\t\t\t\tPartitionManager.Unlock_Block_Partitions();", start)
    source = source[:start] + "}" + source[end:]
    start = source.index("\t\t\t\tpid_t sideload_child_pid = GetMiniAdbdPid();", begin)
    end = source.index('\t\t\t\tproperty_set("ctl.start", "adbd");', start)
    source = source[:start] + source[end:]
    start = source.index('gui_msg("done=Done.");', begin)
    source = source[:start] + "if (ret_val == 0) " + source[start:]
    source = replace_once(source, '#include "fuse_sideload.h"\n', "")
    return replace_once(source, '''				int wipe_cache = 0;
				string result;
				// pid_t sideload_child_pid;

				gui_msg("start_sideload=''', '''				gui_msg("start_sideload=''')


def operation_ui(source):
    source = source.replace("Restarting AERA Recovery", "Restarting Sleepyhead Recovery")
    source = source.replace("AERA is applying the selected package", "Sleepyhead Recovery is applying the selected package")
    source = replace_once(source, 'friendly.title = "Writing AERA recovery";',
                          'friendly.title = "Writing recovery image";')
    source = replace_once(source, 'friendly.title = "Installation complete";',
                          'friendly.title = "Finalizing installation";')
    source = replace_once(source, 'friendly.title = "Installing AERA update";',
                          'friendly.title = "Installing package";')
    source = replace_once(source, "  if (sideload) {\n    const std::string history",
                          '''  if (sideload) {
    if (scene.cancel && !sideload_status.can_cancel && !sideload_status.cancel_requested)
      lv_obj_add_flag(scene.cancel, LV_OBJ_FLAG_HIDDEN);
    const std::string history''')
    source = replace_once(source, "    } else if (sideload_status.total_bytes == 0) {",
                          "    } else if (sideload_status.total_bytes == 0 && sideload_status.can_cancel) {")
    source = replace_once(source, '''      friendly.title = installer.empty()
          ? "Receiving package" : "Receiving and installing package";''',
                          '''      friendly.title = sideload_status.can_cancel
          ? "Receiving package" : "Checking or installing package";''')
    source = replace_once(source, '''      friendly.amount = DataSize(sideload_status.received_bytes) + " / " +
                        DataSize(sideload_status.total_bytes);
      friendly.files = std::to_string(progress) + "% received";''', '''      if (sideload_status.total_bytes != 0) {
        friendly.amount = DataSize(sideload_status.received_bytes) + " / " +
                          DataSize(sideload_status.total_bytes);
        friendly.files = std::to_string(progress) + "% received";
      }''')
    return source.replace("Normal ADB and the previous USB mode were restored.",
                          "Sideload ended. Check the USB connection before retrying.")


def about_brand(source):
    source = replace_once(source, 'FixedLabel(hero, "AERA", &lv_font_montserrat_48, kText)',
                          'FixedLabel(hero, "Sleepyhead", &lv_font_montserrat_48, kText)')
    source = replace_once(source, "transform_scale(word, landscape ? 330 : 310, 0);",
                          "transform_scale(word, landscape ? 290 : 256, 0);")
    source = replace_once(
        source, 'Header(screen, "About AERA", "Independent. Open. Built for recovery.",',
        'Header(screen, "About Sleepyhead", "Project team and recovery build information.",')
    source = source.replace('"THE PEOPLE BEHIND AERA"', '"SLEEPYHEAD TEAM"')
    source = replace_once(
        source, '    Contributor(content, 1032, 54, 2008, "J", "Jonas Salo · koaaN",\n'
        '                "Founder, lead developer & interface direction", 45);\n'
        '    Contributor(content, 1032, 306, 2008, "D", "Daniel Springer · Daniel210191",\n'
        '                "Core developer & recovery engineering", 70);',
        '    Contributor(content, 1032, 54, 990, "G", "GM Nevz", "Maintainer · r8s, z3s, c1s", 45);\n'
        '    Contributor(content, 2050, 54, 990, "M", "Miguel Barreto", "Maintainer · x1s", 55);\n'
        '    Contributor(content, 1032, 306, 990, "P", "PandaMause_123", "Maintainer · y2s", 70);\n'
        '    Contributor(content, 2050, 306, 990, "O", "ohatlas0", "Maintainer · c2s", 80);')
    source = replace_once(
        source, '    Contributor(content, 0, 838, page_width, "J", "Jonas Salo · koaaN",\n'
        '                "Founder, lead developer & interface direction", 48);\n'
        '    Contributor(content, 0, 1090, page_width, "D", "Daniel Springer · Daniel210191",\n'
        '                "Core developer & recovery engineering", 76);',
        '    Contributor(content, 0, 838, page_width, "G", "GM Nevz", "Maintainer · r8s, z3s, c1s", 48);\n'
        '    Contributor(content, 0, 1090, page_width, "M", "Miguel Barreto", "Maintainer · x1s", 56);\n'
        '    Contributor(content, 0, 1342, page_width, "P", "PandaMause_123", "Maintainer · y2s", 64);\n'
        '    Contributor(content, 0, 1594, page_width, "O", "ohatlas0", "Maintainer · c2s", 72);')
    source = replace_once(source, "lv_obj_set_pos(identity, 0, 1388);",
                          "lv_obj_set_pos(identity, 0, 1892);")
    source = replace_once(source, "lv_obj_set_pos(foundation, 0, 1972);",
                          "lv_obj_set_pos(foundation, 0, 2476);")
    return replace_once(
        source, '"AERA stands on years of open recovery work from Android Recovery, "',
        '"Sleepyhead builds on open-source work from Android Recovery, "')


def packaging_brand(source):
    source = replace_once(source, 'AERA_PRODUCT_PREFIX="${AERA_PRODUCT_PREFIX:-AERA}"',
                          'AERA_PRODUCT_PREFIX="${AERA_PRODUCT_PREFIX:-Sleepyhead}"')
    source = replace_once(source, "Building AERA Recovery Project", "Building Sleepyhead Recovery")
    source = replace_once(source, "Finished building AERA R1.0", "Finished building Sleepyhead Recovery R1.0")
    source = replace_once(source, """  # fox_10 and later - include busybox
  if [ "$AERA_USE_BUSYBOX_BINARY" = "1" ]; then
     $CP -p $AERA_VENDOR_PATH/prebuilt/$TARGET_ARCH/busybox $AERA_RAMDISK/$RAMDISK_SBIN/busybox
     chmod 0755 $AERA_RAMDISK/$RAMDISK_SBIN/busybox
  else
     rm -f $AERA_RAMDISK/$RAMDISK_SBIN/busybox
  fi""", """  # Signed plugin downloads use the recovery vendor's BusyBox wget.
  install -m 0755 "$AERA_VENDOR_PATH/prebuilt/$TARGET_ARCH/busybox" \
      "$AERA_RAMDISK/$RAMDISK_SYSTEM_BIN/busybox" || return 1""")
    return replace_once(source, 'cat $AERA_VENDOR_PATH/Files/AERABanner',
                        'echo "SLEEPYHEAD RECOVERY"')


def presentation_catalog(source):
    return replace_once(
        source, 'intern(key if locale == "en" else rows[key].get(locale, key) or key)',
        'intern(rows[key].get(locale) or rows[key].get("en") or key)')


def host_tests(source):
    source = replace_once(source, "target_link_libraries(lvgl PUBLIC Freetype::Freetype)",
                          "target_link_libraries(lvgl PUBLIC Freetype::Freetype PNG::PNG)")
    return replace_once(
        source, "find_package(OpenSSL REQUIRED)\ntarget_link_libraries(ui_check PRIVATE OpenSSL::Crypto)",
        "find_package(OpenSSL REQUIRED)\n"
        "target_link_libraries(file_manager_test PRIVATE OpenSSL::Crypto)\n"
        "target_link_libraries(ui_check PRIVATE OpenSSL::Crypto)")


def user_labels(source):
    for old, (english, _) in LABELS.items():
        source = source.replace(f'"{old}"', f'"{english}"')
    return source


def user_catalog(source):
    catalog = json.loads(source)
    translations = catalog["strings"]
    for english, (portuguese, simplified, traditional) in {
        "Could not read this WebP image.": (
            "Não foi possível abrir esta imagem WebP.", "无法读取这张 WebP 图像。", "無法讀取這張 WebP 圖片。"),
        "Animated WebP images are not supported.": (
            "Imagens WebP animadas não são compatíveis.", "不支持 WebP 动画图像。", "不支援 WebP 動態圖片。"),
        "PNG, JPEG and WebP supported": (
            "Compatível com PNG, JPEG e WebP", "支持 PNG、JPEG 和 WebP", "支援 PNG、JPEG 和 WebP"),
        "Not a supported PNG, JPEG or WebP image.": (
            "O arquivo não é uma imagem PNG, JPEG ou WebP compatível.",
            "此文件不是受支持的 PNG、JPEG 或 WebP 图像。", "此檔案不是支援的 PNG、JPEG 或 WebP 圖片。"),
        "No PNG, JPEG or WebP images were found in DCIM, Pictures, Download, or AERA screenshots.": (
            "Nenhuma imagem PNG, JPEG ou WebP encontrada em DCIM, Pictures, Download ou capturas do AERA.",
            "在 DCIM、Pictures、Download 或 AERA 截图中没有找到 PNG、JPEG 或 WebP 图像。",
            "在 DCIM、Pictures、Download 或 AERA 螢幕截圖中未找到 PNG、JPEG 或 WebP 圖片。"),
        "Verify checksum": ("Verificar checksum", "验证校验和", "驗證總和檢查碼"),
        "Verifying checksum": ("Verificando checksum", "正在验证校验和", "正在驗證總和檢查碼"),
        "Checksums match": ("Os checksums conferem", "校验和一致", "總和檢查碼相符"),
        "Installation blocked: this package has a lower ARB index than the installed firmware. Flashing it can brick this device. Abort this installation.": (
            "Instalação bloqueada. O índice antirretorno do pacote é menor que o do firmware instalado. A gravação pode inutilizar o aparelho. Cancele a instalação.",
            "安装已阻止。此软件包的防回滚指数低于已安装的固件。刷写可能损坏设备。请取消安装。",
            "安裝已封鎖。此套件的防回滾指數低於已安裝的韌體。寫入可能使裝置無法開機。請取消安裝。"),
        "Warning: this update raises the anti-rollback index of the installed firmware. It may permanently prevent returning to older firmware. Confirm below before swiping to install.": (
            "Atenção. A atualização eleva o índice antirretorno do firmware instalado e pode impedir permanentemente a volta a versões anteriores. Confirme abaixo antes de deslizar para instalar.",
            "警告：此更新会提高已安装固件的防回滚指数，可能永久阻止回到旧固件。请在滑动安装前确认。",
            "警告：這項更新會提高已安裝韌體的防回滾指數，可能永久阻止回到舊版韌體。請先確認，再滑動安裝。"),
    }.items():
        translations[english] = {"pt_BR": portuguese, "zh_CN": simplified, "zh_TW": traditional}
    for old, (english, portuguese) in LABELS.items():
        entries = translations.pop(old)
        if old == "Keep AERA installed":
            entries = {code: label.replace("AERA", "Sleepyhead") for code, label in entries.items()}
        else:
            entries = {}
        translations[english] = entries | {"en": english, "pt_BR": portuguese}
    portuguese_actions = {
        "Root Manager": "Root e módulos",
        "PC connection": "Conexão com o PC",
        "Plugin Manager": "Gerenciador de plugins",
        "Open Plugin Manager": "Abrir gerenciador de plugins",
        "Wipe": "Limpar",
        "Wipe partitions": "Apagar partições",
        "Format Data": "Formatar dados",
        "Choose individual partitions to erase.": "Escolha quais partições apagar.",
        "Erase internal storage and reset encryption.": "Apaga o armazenamento interno e redefine a criptografia.",
        "Review selected flash": "Revisar gravação",
        "Flash selected partitions": "Gravar partições selecionadas",
        "Direct flash selected partitions": "Gravar diretamente nas partições",
        "Swipe to flash selected": "Deslize para gravar",
        "Swipe to install": "Deslize para instalar",
        "Swipe to extract": "Deslize para extrair",
        "Swipe to format USB": "Deslize para formatar o USB",
        "Screen-off timeout": "Tempo para apagar a tela",
        "Gesture navigation": "Navegação por gestos",
        "Swipe up for Home; swipe up and hold for Recents": "Deslize para cima para ir ao início. Segure para ver os recentes.",
        "Haptics": "Vibração",
        "Dalvik / ART cache": "Cache Dalvik / ART",
        "Data": "Dados",
        "Internal storage": "Armazenamento interno",
        "Metadata": "Metadados",
        "USB storage": "Armazenamento USB",
        "Snapshot COW cleanup": "Limpeza de snapshots OTA",
        "Compression enabled.": "Compressão ativada.",
        "Compression disabled.": "Compressão desativada.",
        "Checksums will be saved with the backup.": "Os checksums serão salvos com o backup.",
        "Backup checksums are disabled.": "A geração de checksums do backup está desativada.",
        "Restore checksum verification is disabled.": "A verificação de checksums na restauração está desativada.",
    }
    for english, portuguese in portuguese_actions.items():
        translations.setdefault(english, {"en": english})["pt_BR"] = portuguese
    sideload_messages = {
        "Writing recovery image": ("Gravando imagem da recovery", "正在写入恢复镜像", "正在寫入復原映像"),
        "Finalizing installation": ("Finalizando instalação", "正在完成安装", "正在完成安裝"),
        "Installing package": ("Instalando pacote", "正在安装软件包", "正在安裝套件"),
        "Checking or installing package": (
            "Verificando ou instalando o pacote", "正在检查或安装软件包", "正在檢查或安裝套件"),
        "Sideload ended. Check the USB connection before retrying.": (
            "O sideload terminou. Confira a conexão USB antes de tentar de novo.",
            "旁加载已结束。重试前请检查 USB 连接。", "側載已結束。重試前請檢查 USB 連線。"),
        "ADB sideload was cancelled. Check the USB connection before retrying.": (
            "O sideload via ADB foi cancelado. Confira a conexão USB antes de tentar de novo.",
            "ADB 旁加载已取消。重试前请检查 USB 连接。", "ADB 側載已取消。重試前請檢查 USB 連線。"),
    }
    additional_messages = json.loads((HERE / "localization.json").read_text(encoding="utf-8"))
    for english, localized in (sideload_messages | additional_messages).items():
        translations.setdefault(english, {"en": english}).update(zip(("pt_BR", "zh_CN", "zh_TW"), localized))
    for english, portuguese in {
        "Project team and recovery build information.": "Equipe do projeto e informações desta versão.",
        "SLEEPYHEAD TEAM": "EQUIPE SLEEPYHEAD",
        "Maintainer · r8s, z3s, c1s": "Mantenedor · r8s, z3s, c1s",
        "Maintainer · x1s": "Mantenedor · x1s",
        "Maintainer · y2s": "Mantenedor · y2s",
        "Maintainer · c2s": "Mantenedor · c2s",
        "THIS BUILD": "ESTA VERSÃO",
        "MAINTAINER": "MANTENEDOR",
        "VERSION": "VERSÃO",
        "DEVICE": "APARELHO",
        "OPEN-SOURCE FOUNDATION": "BASE DE CÓDIGO ABERTO",
        "Open-source foundations · Android Recovery · TWRP · OrangeFox · LVGL":
            "Base de código aberto · Android Recovery · TWRP · OrangeFox · LVGL",
        "Sleepyhead builds on open-source work from Android Recovery, TWRP, OrangeFox and LVGL contributors.":
            "O Sleepyhead usa código aberto do Android Recovery, TWRP, OrangeFox e LVGL.",
        "Made with care for the Android community.": "Feito para a comunidade Android.",
        "Extra large": "Extra grande",
        "Balanced Sleepyhead layout": "Interface equilibrada",
        "Large text with more room": "Texto maior com mais espaço",
        "Largest text and touch targets": "Texto e controles no tamanho máximo",
        "Could not save the interface size.": "Não foi possível salvar o tamanho da interface.",
        "Theme Engine": "Temas",
        "Sleepyhead Default": "Padrão Sleepyhead",
        "Recovery Update": "Atualização do recovery",
        "Project Sleepyhead releases": "Versões do Project Sleepyhead",
        "Connect to a network to check for a newer build.": "Conecte-se à rede para verificar se há uma versão nova.",
    }.items():
        translations.setdefault(english, {})["pt_BR"] = portuguese
    brand = re.compile(r"(?<![\w/])AERA(?![\w/])", re.IGNORECASE)
    for key, labels in translations.items():
        if brand.search(key):
            labels.setdefault("en", brand.sub("Sleepyhead", key))
        for code, label in labels.items():
            if isinstance(label, str):
                labels[code] = brand.sub("Sleepyhead", label)
    return json.dumps(catalog, ensure_ascii=False, indent=2) + "\n"


def settings_ui(source):
    source = user_labels(source.replace('"About AERA"', '"About Sleepyhead"'))
    source = replace_once(source, "lv_obj_set_style_bg_color(toggle, kText, LV_PART_KNOB);",
                          "lv_obj_set_style_bg_color(toggle, lv_color_white(), LV_PART_KNOB);")
    return replace_once(source, '''  if (request.job == Job::kBackup)
    text += i18n::Translate(state->compression ? "\\nCompression on. Digests included." :
                                "\\nCompression off. Digests included.");
  if (request.job == Job::kRestore) text += i18n::Translate("\\nDigest verification enabled.");''',
                        '''  if (request.job == Job::kBackup) {
    text += "\\n" + std::string(i18n::Translate(state->compression ? "Compression enabled." : "Compression disabled."));
    text += "\\n" + std::string(i18n::Translate(RecoveryPreference(Preference::kBackupChecksums)
        ? "Checksums will be saved with the backup." : "Backup checksums are disabled."));
  }
  if (request.job == Job::kRestore) {
    text += "\\n" + std::string(i18n::Translate(RecoveryPreference(Preference::kVerifyBackupChecksums)
        ? "Digest verification enabled." : "Restore checksum verification is disabled."));
  }''')


def catalog_checks(source):
    return replace_once(
        source,
        'std::string expected = std::strcmp(language.code, "en") == 0 ? tag :\n'
        '          strings[tag].get(language.code, tag).asString();\n'
        '      if (expected.empty()) expected = tag;',
        'std::string expected = strings[tag].get(language.code, "").asString();\n'
        '      if (expected.empty()) expected = strings[tag].get("en", tag).asString();\n'
        '      if (expected.empty()) expected = tag;')


def plugin_store_brand(source):
    source = replace_once(source, "Action LaunchAction(const plugins::Plugin &plugin) {", """std::string SleepyheadPluginText(std::string text) {
  const auto word = [](char c) {
    return std::isalnum(static_cast<unsigned char>(c)) || c == '_';
  };
  std::string lower = Lower(text);
  for (size_t pos = lower.find("aera"); pos != std::string::npos;
       pos = lower.find("aera", pos)) {
    const size_t end = pos + 4;
    if ((pos != 0 && word(lower[pos - 1])) ||
        (end < lower.size() && word(lower[end]))) {
      pos = end;
      continue;
    }
    const bool project = lower.compare(pos, 21, "aera recovery project") == 0 &&
                         (pos + 21 == lower.size() || !word(lower[pos + 21]));
    const size_t length = project ? 21 : 4;
    const std::string replacement = project ? "Project Sleepyhead" : "Sleepyhead";
    text.replace(pos, length, replacement);
    lower.replace(pos, length, Lower(replacement));
    pos += replacement.size();
  }
  return text;
}

Action LaunchAction(const plugins::Plugin &plugin) {""")
    source = replace_once(source, """  const auto catalog = plugins::Catalog();
  const auto installed = plugins::Installed();""", """  auto catalog = plugins::Catalog();
  auto installed = plugins::Installed();
  // Only the UI copies receive project branding. Signed bytes and plugin
  // identities remain untouched during lookup and installation.
  for (auto *entries : {&catalog, &installed}) {
    for (auto &plugin : *entries) {
      plugin.name = SleepyheadPluginText(std::move(plugin.name));
      plugin.description = SleepyheadPluginText(std::move(plugin.description));
      plugin.details = SleepyheadPluginText(std::move(plugin.details));
    }
  }""")
    return replace_once(source, """  i18n::BindLabel(scene.status, screenshot && success ? "Ready" :
      message && *message ? message : success ? "Plugin operation completed." : "Plugin operation failed.");""",
                        """  const char *status = screenshot && success ? "Ready" :
      message && *message ? message : success ? "Plugin operation completed." : "Plugin operation failed.";
  const auto branded = SleepyheadPluginText(i18n::Translate(status));
  i18n::BindLabel(scene.status, branded.c_str());""")


def plugin_store_checks(source):
    for name in ("font-inter", "appvault", "browser"):
        source = source.replace(f'"AERA {name}"', f'"Sleepyhead {name}"')
    return replace_once(source, "bool RecoveryPreference(Preference) { return automatic; }",
                        "bool RecoveryNetworkConnected() { return RecoveryWifiConnection().connected; }\n"
                        "bool RecoveryPreference(Preference) { return automatic; }")


def ui_checks(source):
    source = source.replace('assert(Find(about,"Jonas Salo · koaaN"));',
                            'assert(Find(about,"GM Nevz"));\n  assert(Find(about,"PandaMause_123"));')
    source = source.replace('assert(Find(about,"Daniel Springer · Daniel210191"));',
                            'assert(Find(about,"Miguel Barreto"));\n  assert(Find(about,"ohatlas0"));')
    source = source.replace('theme.owner="AERA Recovery";', 'theme.owner="Owner preview";')
    source = source.replace('FindLabel(lock,"AERA Recovery")', 'FindLabel(lock,"Owner preview")')
    source = replace_once(
        source, 'if (!strcmp(argv[1], "--lock-theme")) {',
        """if (!strcmp(argv[1], "--lock-theme")) {
    auto *sleepyhead_lock = BuildLockScene(screen, RecordAction, nullptr, true);
    Tick();
    assert(FindLabel(sleepyhead_lock, "Project Sleepyhead"));
    save("/tmp/sleepyhead-lock-theme-default.png");
    lv_obj_delete(sleepyhead_lock);""")
    source = replace_once(source, '''        lv_obj_send_event(size, LV_EVENT_CLICKED, nullptr); Tick();
        first = Find(home, "Plugin 0"); assert(first);
        const int expected_height = columns < 4 ? 666 : columns == 4 ? 516 : 510;
        assert(lv_obj_get_height(first) == expected_height);''',
                          '''        const int height_before_resize = lv_obj_get_height(first);
        lv_obj_send_event(size, LV_EVENT_CLICKED, nullptr); Tick();
        first = Find(home, "Plugin 0"); assert(first);
        const int expected_height = lv_obj_get_height(first);
        assert(expected_height > height_before_resize);''')
    source = replace_once(source, '      point(1368, 1480, true, 50);',
                          '      const int drag_y = centre(first).y;\n'
                          '      point(1368, drag_y, true, 50);')
    source = replace_once(source, '      point(280, 1490, true); point(280, 1490, false);',
                          '      point(280, drag_y, true); point(280, drag_y, false);')
    source = source.replace('"Unlock AERA"', '"Unlock Sleepyhead"')
    source = replace_once(user_labels(source), 'assert(keep_aera && !Find(independent, "Keep current ABL"));',
                          'assert((keep_aera != nullptr) == supported && !Find(independent, "Keep current ABL"));\n'
                          '      if (!keep_aera) { lv_obj_delete(independent); continue; }')
    source = replace_once(source, "  AssertVisibleCaret(web_input);",
                          "  assert(!lv_obj_has_state(web_input, LV_STATE_FOCUSED));")
    source = replace_once(source, "  assert(!lv_obj_has_flag(web_keyboard, LV_OBJ_FLAG_HIDDEN));\n  Tick(); save(",
                        "  assert(!lv_obj_has_flag(web_keyboard, LV_OBJ_FLAG_HIDDEN));\n"
                        "  AssertVisibleCaret(web_input);\n  Tick(); save(")
    source = replace_once(source, 'assert(wipe_review && lv_obj_has_state(wipe_review,LV_STATE_DISABLED));',
                          'assert(wipe_review && lv_obj_has_flag(wipe_review, LV_OBJ_FLAG_HIDDEN));')
    source = replace_once(source, 'assert(!lv_obj_has_state(wipe_review,LV_STATE_DISABLED));',
                          'assert(!lv_obj_has_flag(wipe_review, LV_OBJ_FLAG_HIDDEN));')
    source = replace_once(source, 'assert(restore_review && lv_obj_has_state(restore_review,LV_STATE_DISABLED));',
                          'assert(restore_review && lv_obj_has_flag(restore_review, LV_OBJ_FLAG_HIDDEN));')
    source = replace_once(source, 'assert(!lv_obj_has_state(restore_review,LV_STATE_DISABLED));',
                          'assert(!lv_obj_has_flag(restore_review, LV_OBJ_FLAG_HIDDEN));')
    source = replace_once(source, 'assert(Find(install_job,"Installing"));',
                          'assert(Find(install_job,"Writing recovery image"));')
    source = replace_once(source,
                          '  lv_screen_load(screen); lv_obj_delete(install_job);',
                          '''  installer_status = "Finished installing test package";
  RefreshOperationScene(installing); Tick();
  assert(Find(install_job, "Finalizing installation"));
  lv_screen_load(screen); lv_obj_delete(install_job);''')
    start = source.index("  assert(!lv_obj_get_style_bg_image_tiled(screen,LV_PART_MAIN));")
    end = source.index("  Tick();", start)
    return source[:start] + '''  assert(lv_obj_get_style_bg_image_src(screen, LV_PART_MAIN) == nullptr);
  assert(lv_obj_get_style_bg_grad_dir(screen, LV_PART_MAIN) == LV_GRAD_DIR_VER);
  assert(lv_color_eq(lv_obj_get_style_bg_color(screen, LV_PART_MAIN), design::kMainTop));
  assert(lv_color_eq(lv_obj_get_style_bg_grad_color(screen, LV_PART_MAIN), design::kMainBottom));
''' + source[end:]


def engine_brand(source):
    source = source.replace('result.title = "AERA Browser"', 'result.title = "Sleepyhead Browser"')
    source = source.replace('"Restart AERA"', '"Restart recovery"')
    source = source.replace('identity.title = "AERA Recovery"', 'identity.title = "Project Sleepyhead Recovery"')
    source = replace_once(source, '"ADB sideload was cancelled. Normal ADB has been restored."',
                          '"ADB sideload was cancelled. Check the USB connection before retrying."')
    return replace_once(source, 'if (font_id.empty() || !fonts::SelectUiFont(font_id, font_path)) {',
                        'if ((font_id.empty() || !fonts::SelectUiFont(font_id, font_path)) &&\n'
                        '        !fonts::SelectUiFont("sleepyhead-manrope", "/res/sleepyhead/Manrope-Medium.ttf")) {')



def r8s_ramdisk(android, core):
    # Keep Android's mkbootimg and partition limit. The r8s kernel and the
    # working OrangeFox image both support single-stream XZ with CRC32.
    makefile = android / "build/make/core/Makefile"
    shutil.copyfile(HERE / "strip-r8s-ramdisk-debug.py", core / "tools/strip-r8s-ramdisk-debug.py")
    def stage_ramdisk(source):
        source = replace_once(
            source, r"COMPRESSION_COMMAND := $(XZ) -f -c --check=crc32 --lzma2=dict=32MiB",
            r"COMPRESSION_COMMAND := $(XZ) -f -c --check=crc32 --threads=1 -8e")
        source = replace_once(
            source, "\t    $(recovery_fstab)\n\t# Making recovery image",
            "\t    $(recovery_fstab) bootable/recovery/tools/strip-r8s-ramdisk-debug.py\n\t# Making recovery image")
        return replace_once(
            source, "\t# Silence warnings in first_stage_console.",
            "\tpython3 bootable/recovery/tools/strip-r8s-ramdisk-debug.py "
            "$(TARGET_RECOVERY_ROOT_OUT) $(LLVM_PREBUILTS_PATH)/llvm-objcopy\n"
            "\t# Silence warnings in first_stage_console.")
    rewrite(makefile, stage_ramdisk)

    # Module management remains available. Offline GKI patch assets cannot
    # be used on this non-A/B target with a 4.19 kernel and no init_boot.
    packer = core / "tools/package_root_modules.py"
    def omit_patch_assets(source):
        source = replace_once(source, "    selected = set(kernels)",
                              "    metadata_only = kernels == ['none']\n"
                              "    selected = set() if metadata_only else set(kernels)")
        source = replace_once(source, "if not selected or asset['kmi'].rsplit('-', 1)[-1] in selected]",
                              "if not metadata_only and (not selected or asset['kmi'].rsplit('-', 1)[-1] in selected)]")
        return replace_once(source, "if selected else raw_catalog",
                            "if selected or metadata_only else raw_catalog")
    rewrite(packer, omit_patch_assets)
    # Keep the complete xterm subset used by ncurses in the native console
    # and by ttyd in the paired browser, plus common terminal types.
    shutil.copyfile(HERE / "stage-r8s-terminfo.py", core / "tools/stage-r8s-terminfo.py")
    def trim_recovery_resources(source):
        # The unstripped recovery in out/ still supplies symbols for diagnosis.
        source = replace_once(source, "LOCAL_MODULE := recovery\n",
                              "LOCAL_MODULE := recovery\nLOCAL_STRIP_MODULE := no_debuglink\n")
        return replace_once(
            source,
            r"cp -rf external/libncurses/lib/terminfo $(TARGET_RECOVERY_ROOT_OUT)/system/etc/;",
            r"python3 bootable/recovery/tools/stage-r8s-terminfo.py external/libncurses/lib/terminfo $(TARGET_RECOVERY_ROOT_OUT)/system/etc/terminfo || exit 1;")
    rewrite(core / "Android.mk", trim_recovery_resources)



def prepare(android, target):
    core = android / "bootable/recovery"
    device = android / "device/samsung/exynos990"
    pin(core, CORE)
    pin(device, DEVICE)
    ota_trust.certificate_der(ota_trust.certificate_path(target))
    restore_patch = HERE / "restore-safety.patch"
    subprocess.run(["git", "-C", core, "apply", "--check", restore_patch], check=True)
    transforms = {
        DESIGN: palette,
        "aeraui/scenes/launcher_scene.cpp": home_scene,
        "aeraui/scenes/root_manager_scene.cpp": root_slots,
        BOOT: lambda text: inherited_scene(text, "boot-scene.inc"),
        LOGO: lambda text: inherited_scene(text, "logo.inc"),
        "aeraui/scenes/about_scene.cpp": about_brand,
        "aeraui/scenes/decrypt_scene.cpp": lambda text: text.replace('"Unlock AERA"', '"Unlock Sleepyhead"'),
        "aeraui/scenes/nas_scene.cpp": lambda text: replace_once(
            text, "Choose how AERA signs in to your SFTP server",
            "Choose how Sleepyhead signs in to your SFTP server"),
        "aeraui/platform/aera_backend.cpp": lambda text: backend_safety(preferences(text)),
        "aeraui/include/aeraui/backend.hpp": lambda text: replace_once(
            text, "  uint64_t total_bytes = 0;\n};\nSideloadStatus RecoverySideloadStatus();",
            "  uint64_t total_bytes = 0;\n  bool can_cancel = true;\n};\nSideloadStatus RecoverySideloadStatus();"),
        "aeraui/core/engine.cpp": engine_brand,
        "aeraui/scenes/tool_scene.cpp": settings_ui,
        "aeraui/scenes/package_review.cpp": user_labels,
        "aeraui/localization/catalog/catalog.json": user_catalog,
        "aeraui/localization/catalog/generate_catalog.py": presentation_catalog,
        "aeraui/scenes/developer_scene.cpp": lambda text: text.replace("  About AERA", "  About Sleepyhead"),
        "aeraui/scenes/reboot_scene.cpp": lambda text: text.replace("Restart AERA Recovery Project",
                                                                   "Restart Sleepyhead Recovery"),
        "aeraui/scenes/operation_scene.cpp": operation_ui,
        "aeraui/tests/CMakeLists.txt": host_tests,
        "aeraui/tests/plugin_store_test.cpp": plugin_store_checks,
        "aeraui/tests/ui_check.cpp": ui_checks,
        "aeraui/tests/catalog_test.cpp": catalog_checks,
        "aeraui/tests/sideload_ui_test.cpp": lambda text: replace_once(
            text, "  g_status.cancel_requested = true;",
            '''  assert(scene.cancel && !lv_obj_has_flag(scene.cancel, LV_OBJ_FLAG_HIDDEN));
  g_status.can_cancel = false;
  RefreshOperationScene(scene);
  assert(lv_obj_has_flag(scene.cancel, LV_OBJ_FLAG_HIDDEN));

  g_status.can_cancel = true;
  lv_obj_remove_flag(scene.cancel, LV_OBJ_FLAG_HIDDEN);
  g_status.cancel_requested = true;'''),
        "aeraui/features/browser/runtime.cpp": browser_runtime,
        "aeraui/features/browser/worker.cpp": lambda text: text.replace("AERA Browser", "Sleepyhead Browser"),
        "aeraui/features/browser/aera_worker.cpp": lambda text: text.replace("AERA Browser", "Sleepyhead Browser"),
        CLIENT + "/index.html": web_brand,
        MIRROR: mirror_brand,
        "twrpinstall/twinstall.cpp": lambda text: installer_safety(legacy_zip_gate(text)),
        "twrpinstall/install.cpp": verified_package,
        "startupArgs.cpp": ota_startup_args,
        "startupArgs.hpp": lambda text: replace_once(text, "\tvoid parse(int *argc, char ***argv);",
                                                       "\tstd::string managed_ota_path;\n\tvoid parse(int *argc, char ***argv);"),
        "twrp.cpp": ota_startup_recovery,
        "twrpinstall/adb_install.cpp": lambda text: preserve_sideload_signal_policy(adb_sideload(text)),
        "install/adb_install.cpp": preserve_sideload_signal_policy,
        "aeraui/scenes/lock_scene.cpp": lock_brand,
        "aeraui/scenes/plugin_scene.cpp": plugin_store_brand,
        "twrpinstall/include/twinstall/adb_install.h": lambda text: replace_once(
            text, "bool CancelAdbSideload();", "bool CancelAdbSideload();\nbool AdbSideloadCanCancel();"),
        "openrecoveryscript.cpp": sideload_script,
        "aeraui/features/update/update_manager.cpp": lambda text: replace_once(
            replace_once(text, "https://aera-recovery.com/catalog.json", CATALOG + "catalog.json"),
            "https://aera-recovery.com/catalog-nightly.json", CATALOG + "catalog-nightly.json"),
        "aeraui/scenes/update_scene.cpp": recovery_update_scene,
    }
    sources = {core / name: transform((core / name).read_text(encoding="utf-8"))
               for name, transform in transforms.items()}
    config = device / target / "BoardConfig.mk"
    profiles = device / "AndroidProducts.mk"
    rewrite(profiles, lambda text: re.sub(r"(?<=-)(eng)(?=\s|$)", "bp2a-eng", text))
    with config.open("a", encoding="utf-8") as stream:
        stream.write("\nAERA_BUILD_TYPE := Alpha\n"
                     "AERA_BUILD_STATUS := Unofficial\nAERA_MAINTAINER := Project Sleepyhead\n"
                     "AERA_FORCE_PREBUILT_KERNEL := 1\nAERA_DEFAULT_LANGUAGE := pt_BR\n"
                     "AERA_EXTRA_LANGUAGES := true\n"
                     "AERA_ENABLE_ROOT_MANAGER := 1\nAERA_ENABLE_WLAN := 1\n"
                     "AERA_INCLUDE_CRYPTO := true\nAERA_INCLUDE_CRYPTO_FBE := true\n")
        if target == "r8s":
            stream.write("AERA_UI_ADAPTIVE_RESOLUTION := true\n"
                         "AERA_SCREEN_W := 1080\nAERA_SCREEN_H := 2400\n"
                         "AERA_STATUS_H := 165\n"
                         "BOARD_RAMDISK_USE_XZ := true\n"
                         "TARGET_RECOVERY_DEVICE_DIRS += device/samsung/exynos990\n"
                         "AERA_ROOT_MODULE_KERNELS := none\n")
    ramdisk = device / "recovery/root"
    destination = ramdisk / "res/sleepyhead"
    destination.mkdir(parents=True, exist_ok=True)
    ota_trust.write_file(ramdisk / ota_trust.RECOVERY_TRUST, ota_trust.archive_bytes(target))
    shutil.copyfile(HERE.parent / "theme/images/sleepyhead-splash.png", destination / "splash.png")
    shutil.copyfile(HERE.parent / "theme/Manrope-Medium.ttf", destination / "Manrope-Medium.ttf")
    shutil.copyfile(HERE.parent / "theme/manrope-license.txt", destination / "manrope-license.txt")
    shutil.copyfile(HERE / "sleepyhead-mark.inc", core / Path(LOGO).parent / "sleepyhead-mark.inc")
    shutil.copyfile(HERE / "sleepyhead-art.hpp", core / Path(DESIGN).parent / "sleepyhead-art.hpp")
    shutil.copyfile(HERE / "ota-descriptor.hpp", core / "twrpinstall/sleepyhead-ota-descriptor.hpp")
    shutil.copyfile(HERE / "ota-handoff.hpp", core / "sleepyhead-ota-handoff.hpp")
    shutil.copyfile(HERE / "sideload-phase.hpp", core / "twrpinstall/sleepyhead-sideload-phase.hpp")
    package_header = (HERE / "ota-package.hpp.in").read_text(encoding="utf-8")
    (core / "twrpinstall/sleepyhead-ota-package.hpp").write_text(
        replace_once(package_header, "@TARGET@", target), encoding="utf-8")
    for path, contents in sources.items():
        path.write_text(contents, encoding="utf-8")
    subprocess.run(["git", "-C", core, "apply", restore_patch], check=True)
    if target == "r8s":
        r8s_ramdisk(android, core)
        shutil.copyfile(HERE / "r8s-wlan.rc", ramdisk / "init.recovery.r8s-wlan.rc")
        wlan = ramdisk / "system/etc/aera"
        wlan.mkdir(parents=True, exist_ok=True)
        for name in ("r8s-wlan-prepare.sh", "r8s-wpa_supplicant.conf"):
            shutil.copyfile(HERE / name, wlan / name)
        subprocess.run(["git", "-C", core, "apply", HERE / "r8s-functional.patch"], check=True)
        subprocess.run(["git", "-C", core, "apply", HERE / "r8s-physical.patch"], check=True)
    rewrite(android / "vendor/recovery/AERA_A16.sh", packaging_brand)
    catalog = core / "aeraui/localization/catalog"
    subprocess.run([sys.executable, catalog / "generate_catalog.py", "--recovery", core,
                    "--output", catalog / "catalog_generated.cpp"], check=True, stdout=subprocess.DEVNULL)
    return {"target": target, "source": CORE, "deviceTree": DEVICE,
            "lunch": f"twrp_{target}-bp2a-eng", "hardwareQualified": False}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("android_source", type=Path)
    parser.add_argument("target", choices=ota_trust.TARGETS)
    args = parser.parse_args()
    try:
        print(json.dumps(prepare(args.android_source.resolve(), args.target), indent=2))
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Sleepyhead Recovery: {error}\n")
