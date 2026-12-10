# MultiTool Ultimate (Maya 2022 – 2026)

Tool Maya gồm 6 tab: **Model**, **Material**, **Rename**, **Export**, **Anim**, **Skin**. Tool chạy được trên PySide2 (Maya 2022–2024) và PySide6 (Maya 2025–2026), và tự cập nhật từ GitHub.

## Cài đặt (chỉ 1 lệnh)

Mở **Script Editor → tab Python**, dán dòng dưới đây rồi chạy:

```python
import urllib.request as u;exec(u.urlopen("https://raw.githubusercontent.com/3DSixStudio/MultiTool/main/install.py").read().decode("utf-8"))
```

Nếu máy báo lỗi `CERTIFICATE_VERIFY_FAILED` (thường gặp trên Maya 2022 / Windows), dùng dòng này thay thế:

```python
import urllib.request as u,ssl;exec(u.urlopen("https://raw.githubusercontent.com/3DSixStudio/MultiTool/main/install.py",context=ssl._create_unverified_context()).read().decode("utf-8"))
```

Installer sẽ:
- chép tool vào `Documents/maya/scripts/multitool/` (thư mục chung cho mọi bản Maya),
- thêm nút MultiTool (icon riêng) vào shelf đang mở,
- mở tool.

Những lần sau chỉ cần bấm nút MultiTool trên shelf, hoặc chạy:

```python
import multitool; multitool.run()
```

## Tab Skin (SkinTool)

- **Texture:** TH1 / TH2, làm nét x2 bằng Upscayl, dán face từ thư mục.
- **Asset → Rig:** nhập OBJ từ Roblox, đặt phụ kiện lên rig Boy/Girl, pivot theo xương, export FBX riêng từng asset.
- Cài đặt lưu ở `Documents/maya/SkinTool_settings.json`, dùng chung với bản SkinTool riêng.
- Cần numpy. Maya 2025/2026 có sẵn; với Maya 2022, tool sẽ hỏi và tự cài.

## Skin Anim Export (tab Anim)

Thay Game Exporter: quản lý clip ngay trong tool, export hàng loạt cho từng group `Skin_*` (tự đổi texture Body theo skin). Clip và setting lưu trong scene (node `SkinAnimExporter_Data`), nhớ Save scene.

## Cập nhật

- Mỗi lần mở, tool tự kiểm tra GitHub ở nền. Nếu có bản mới, một thanh xanh hiện ra kèm nút **Update Now**.
- Bạn cũng có thể bấm **Check Update** ở góc trên.
- Update sẽ tải hết file về trước rồi mới ghi đè, sau đó tool tự mở lại. Không cần khởi động lại Maya.

## Phát hành bản mới (dành cho người làm app)

1. Sửa code trong `multitool/`.
2. Chạy `python tools/make_manifest.py 2.0.1 "Nội dung thay đổi"`. Lệnh này tạo lại `version.json`, bao gồm số version mới và danh sách file.
3. Commit và push lên nhánh `main`.

Máy của mọi người sẽ thấy bản mới trong khoảng 5 phút (do GitHub cache file raw).

## Cấu trúc

```
install.py            installer chạy bằng 1 lệnh
version.json          version + changelog + danh sách file (updater đọc file này)
multitool/
  __init__.py         run(), reload_and_run()
  config.py           repo / branch / version
  qt.py               tương thích PySide2 / PySide6
  icons.py            icon: icon có sẵn của Maya -> icon Qt -> icon tự vẽ (không dùng emoji)
  widgets.py          _btn, CollapsibleSection, style
  core.py             toàn bộ hàm fn_* (logic)
  picker.py           Material Picker (lấy / gán material, chọn face cùng material)
  align.py            Auto Align Axis (cần numpy, Maya 2022 tự hỏi cài)
  outfit_export.py    Outfit Export: đưa asset về local của xương (Head / Chest / Root), mỗi asset 1 FBX
  skin_anim_export.py Skin Anim Export (tab Anim): export clip hàng loạt theo từng skin
  skin_tool.py        SkinTool (tab Skin): Texture + Asset -> Rig
  skin_texture_core.py xử lý ảnh (numpy) cho SkinTool
  shelf.py            nút trên shelf + icon riêng (resources/multitool_shelf.png)
  prefs.py            nhớ tab / section đóng mở / kích thước cửa sổ
  ui.py               cửa sổ chính (6 tab: Model, Material, Rename, Export, Anim, Skin)
  updater.py          kiểm tra + tải bản mới
tools/make_manifest.py
```
