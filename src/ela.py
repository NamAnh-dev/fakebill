"""Soi dấu vết chỉnh sửa ảnh bằng ELA (Error Level Analysis).

Ý tưởng: ảnh JPEG mỗi lần lưu lại bị nén thêm một chút và "mất" một ít chi tiết. Lưu lại ảnh ở
chất lượng 90 rồi so với ảnh gốc:
    - Vùng chưa bị sửa đã bị nén nhiều lần, lưu thêm lần nữa gần như không đổi -> sai khác NHỎ.
    - Vùng mới dán / mới gõ đè (chưa bị nén lần nào) -> sai khác LỚN, sáng lên trên bản đồ ELA.

Giới hạn rất quan trọng (ghi rõ trong app):
    - Chỉ có ý nghĩa với ảnh JPEG. Ảnh chụp màn hình PNG chưa nén lần nào thì ELA không nói lên gì.
    - Ảnh gửi qua Zalo / Messenger bị nén lại nhiều lần, dấu vết có thể bị xoá mờ.
    - Chữ và viền sắc nét tự nhiên đã sáng hơn nền. ELA chỉ là gợi ý để NGƯỜI nhìn, không tự kết luận.
"""

import io

import numpy as np
from PIL import Image, ImageChops

RESAVE_QUALITY = 90
GRID = 8   # chia ảnh thành lưới 8 x 8 ô để tìm ô "sáng" bất thường


def error_level_map(image: Image.Image, quality: int = RESAVE_QUALITY) -> np.ndarray:
    """Bản đồ sai khác (mảng 2 chiều, 0..255) giữa ảnh và bản lưu lại ở chất lượng `quality`."""
    original = image.convert("RGB")
    buffer = io.BytesIO()
    original.save(buffer, format="JPEG", quality=quality)
    buffer.seek(0)
    resaved = Image.open(buffer)

    difference = np.asarray(ImageChops.difference(original, resaved), dtype=np.float32)
    return difference.max(axis=2)   # lấy kênh màu sai khác nhiều nhất


EMPTY_CELL = 0.3     # ô có sai khác trung bình dưới mức này coi là nền trơn (ví dụ nền trắng)
MIN_CONTENT_CELLS = 4


def suspicious_cells(error_map: np.ndarray, grid: int = GRID, ratio: float = 3.0) -> list[tuple[int, int]]:
    """Các ô CÓ NỘI DUNG có mức sai khác cao gấp `ratio` lần trung vị của các ô có nội dung khác.

    Vì sao bỏ ô nền trơn? Biên lai chủ yếu là nền trắng + chữ. Nền trắng có sai khác gần 0, nếu đem
    so với cả ảnh thì ô nào có chữ cũng bị coi là "bất thường" (lỗi đã gặp: ảnh chưa sửa bị báo 27 ô).
    Dùng trung vị (median) thay vì trung bình: vài ô bị sửa không kéo lệch mốc so sánh.
    Trả về danh sách (hàng, cột) của các ô đáng ngờ; quá ít ô có nội dung thì trả về rỗng.
    """
    height, width = error_map.shape
    cell_means = np.zeros((grid, grid))
    for row in range(grid):
        for col in range(grid):
            cell = error_map[row * height // grid:(row + 1) * height // grid,
                             col * width // grid:(col + 1) * width // grid]
            cell_means[row, col] = cell.mean() if cell.size else 0.0

    content = cell_means[cell_means > EMPTY_CELL]
    if content.size < MIN_CONTENT_CELLS:
        return []
    baseline = np.median(content)
    rows, cols = np.where((cell_means > EMPTY_CELL) & (cell_means / baseline >= ratio))
    return list(zip(rows.tolist(), cols.tolist(), strict=True))


def ela_heatmap(error_map: np.ndarray) -> Image.Image:
    """Ảnh bản đồ ELA đã tăng sáng để mắt người nhìn thấy (vùng sáng = sai khác nhiều)."""
    scale = 255.0 / max(error_map.max(), 1.0)
    return Image.fromarray(np.clip(error_map * scale, 0, 255).astype(np.uint8))
