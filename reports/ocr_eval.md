# Đo OCR + bóc trường (ảnh chữ tổng hợp)

File này do `python -m src.evaluate_ocr` tự sinh ra. Đừng sửa tay.

Bộ ảnh seed = 1 (test, chưa từng dùng để sửa code). 60 ảnh, thời gian trung bình 1.8 giây / ảnh (CPU).

## % trường bóc ra đúng

|              |    % |
|:-------------|-----:|
| amount       | 93.3 |
| amount_words | 86.7 |
| account      | 81.7 |
| code         | 86.7 |
| time         | 88.3 |
| all_correct  | 68.3 |
| false_alarm  |  0   |

`false_alarm` = % ảnh nhất quán nhưng bị báo "số tiền bằng số khác bằng chữ" vì OCR đọc sai.

## % ảnh đúng cả 5 trường, theo font

| font        |    % |
|:------------|-----:|
| arial.ttf   | 69.2 |
| segoeui.ttf | 70.6 |
| tahoma.ttf  | 72.7 |
| times.ttf   | 63.2 |

## % ảnh đúng cả 5 trường, theo cỡ chữ sau khi thu nhỏ

|                   |    % |
|:------------------|-----:|
| chữ nhỏ (< 16 px) | 40.9 |
| chữ vừa/lớn       | 84.2 |
